from django.conf import settings
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.views import BaseView

from . import scheduler
from .models import JobRunLog, ScheduledJob
from .serializers import JobRunLogSerializer, ScheduledJobSerializer, TaskTypeSerializer
from .tasks import TASK_REGISTRY, enqueue_job, execute_job

try:  # Celery 未安装时页面仍可打开
    from config.celery import app as celery_app
except Exception:  # noqa: BLE001
    celery_app = None


def _ping_workers() -> list[str]:
    """通过 RabbitMQ 的 pidbox 探活 worker；没有 worker 时返回空列表。"""
    if celery_app is None:
        return []
    try:
        replies = celery_app.control.ping(timeout=settings.CELERY_WORKER_PING_TIMEOUT)
    except Exception:  # noqa: BLE001 - broker 挂掉不应该让接口 500
        return []
    return sorted({name for reply in replies for name in reply})


@extend_schema(tags=["jobs"])
class ScheduledJobView(BaseView):
    serializer_class = ScheduledJobSerializer
    queryset = ScheduledJob.objects.all()
    filterset_fields = {"enabled": ["exact"], "task": ["exact"]}
    search_fields = ("name", "task", "description")
    ordering_fields = ("name", "next_run_at", "last_run_at", "created_at")
    ordering = ("id",)

    # 数据库是唯一事实来源：保存后同步到 celery beat 的 PeriodicTask
    def perform_create(self, serializer):
        super().perform_create(serializer)
        scheduler.sync_jobs()

    def perform_update(self, serializer):
        super().perform_update(serializer)
        scheduler.sync_jobs()

    def perform_destroy(self, instance):
        super().perform_destroy(instance)
        scheduler.sync_jobs()

    # -------------------------------------------------------- 动作
    @extend_schema(
        tags=["jobs"],
        summary="立即执行一次（不影响 cron）",
        description=(
            "默认同步执行并直接返回执行日志；带 `?async=1` 时投递到 RabbitMQ，"
            "由 worker 异步执行，接口立即返回 task_id（202）。"
        ),
        parameters=[
            OpenApiParameter(
                "async", bool, description="为 true 时异步执行（需要 worker 在线）"
            )
        ],
        request=None,
        responses={200: JobRunLogSerializer},
    )
    @action(detail=True, methods=["post"])
    def run(self, request, pk=None):
        job = self.get_object()
        want_async = str(request.query_params.get("async", "")).lower() in (
            "1",
            "true",
            "yes",
        )
        if want_async:
            result = enqueue_job(job, JobRunLog.Trigger.MANUAL)
            return Response(
                {
                    "queued": True,
                    "task_id": result.id,
                    "job": job.pk,
                    "job_name": job.name,
                    "message": "已投递到 RabbitMQ，稍后可在任务日志中查看结果",
                },
                status=status.HTTP_202_ACCEPTED,
            )
        log = execute_job(job, trigger=JobRunLog.Trigger.MANUAL)
        return Response(JobRunLogSerializer(log).data)

    @extend_schema(
        tags=["jobs"],
        summary="启用 / 停用",
        request=None,
        responses={200: ScheduledJobSerializer},
    )
    @action(detail=True, methods=["post"])
    def toggle(self, request, pk=None):
        job = self.get_object()
        job.enabled = not job.enabled
        job.save()
        scheduler.sync_jobs()
        return Response(ScheduledJobSerializer(job).data)

    @extend_schema(
        tags=["jobs"],
        summary="该任务的执行日志",
        parameters=[OpenApiParameter("limit", int, description="返回条数，默认 20")],
    )
    @action(detail=True, methods=["get"])
    def logs(self, request, pk=None):
        job = self.get_object()
        try:
            limit = min(max(int(request.query_params.get("limit", 20)), 1), 200)
        except (TypeError, ValueError):
            limit = 20
        qs = job.logs.all()[:limit]
        return Response(JobRunLogSerializer(qs, many=True).data)

    @extend_schema(tags=["jobs"], summary="可选的任务类型（页面下拉用）")
    @action(detail=False, methods=["get"], url_path="task-types")
    def task_types(self, request):
        data = [
            {
                "task": key,
                "label": entry["label"],
                "default_cron": entry["default_cron"],
                "description": entry["description"],
            }
            for key, entry in TASK_REGISTRY.items()
        ]
        return Response(TaskTypeSerializer(data, many=True).data)

    @extend_schema(tags=["jobs"], summary="调度器与 worker 运行状态")
    @action(detail=False, methods=["get"], url_path="scheduler-status")
    def scheduler_status(self, request):
        snapshot = scheduler.status_snapshot()
        workers = _ping_workers()
        beat_running = snapshot["running"]

        if beat_running and workers:
            hint = f"celery beat 与 {len(workers)} 个 worker 均在线"
        elif beat_running:
            hint = "beat 在运行，但没有可用 worker，任务会积压在 RabbitMQ；请启动 celery worker"
        elif workers:
            hint = "worker 在线，但 beat 未运行，周期任务不会被触发；请启动 celery beat"
        else:
            hint = (
                "未检测到 beat / worker。请分别启动："
                "celery -A config beat -l info 与 "
                "celery -A config worker -l info -P solo"
            )

        return Response(
            {
                **snapshot,
                "running": beat_running and bool(workers),
                "beat_running": beat_running,
                "workers": workers,
                "worker_count": len(workers),
                "hint": hint,
            }
        )

    @extend_schema(tags=["jobs"], summary="手动把数据库任务同步到 celery beat")
    @action(detail=False, methods=["post"])
    def sync(self, request):
        return Response({"registered": scheduler.sync_jobs()})


@extend_schema(tags=["jobs"])
class JobRunLogView(BaseView):
    read_only = True
    serializer_class = JobRunLogSerializer
    queryset = JobRunLog.objects.select_related("job")
    filterset_fields = {
        "job": ["exact"],
        "status": ["exact"],
        "trigger": ["exact"],
        "task": ["exact"],
    }
    search_fields = ("job__name", "output")
    ordering_fields = ("started_at", "duration_ms")
    ordering = ("-started_at",)
