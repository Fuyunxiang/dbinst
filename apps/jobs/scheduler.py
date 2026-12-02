"""Celery Beat 调度同步。

职责边界：
- 本模块只负责「把数据库里的 ScheduledJob 映射成 django-celery-beat 的 PeriodicTask」；
- 真正的触发由 celery beat 完成，执行由 celery worker 消费 RabbitMQ 队列完成；
- Web 进程不参与调度，因此可以随意多副本部署。

页面保存 / 启停 / 删除任务后调用 sync_jobs()，配合 PeriodicTasks.changed()，
beat 会在下一个 tick（默认几秒内）重新加载计划，不需要重启任何进程。
"""

import json
import logging

from django.conf import settings
from django.utils import timezone
from django_celery_beat.models import CrontabSchedule, PeriodicTask, PeriodicTasks

from apps.core.cron import compute_next_run

from . import heartbeat
from .models import JobRunLog, ScheduledJob

logger = logging.getLogger(__name__)

#: PeriodicTask 命名前缀，用于区分其他业务（例如以后手工加的 beat 任务）
TASK_PREFIX = "dbinst-job-"
#: worker 侧注册的任务名，与 apps.jobs.tasks.run_scheduled_job 的 name 一致
RUN_TASK_NAME = "jobs.run_scheduled_job"


def periodic_task_name(job_id: int) -> str:
    return f"{TASK_PREFIX}{job_id}"


def _crontab_for(cron: str) -> CrontabSchedule:
    """5 段式 cron -> CrontabSchedule（celery 的星期 0 表示周日，7 归一成 0）。"""
    minute, hour, day_of_month, month_of_year, day_of_week = cron.split()
    if day_of_week == "7":
        day_of_week = "0"
    schedule, _ = CrontabSchedule.objects.get_or_create(
        minute=minute,
        hour=hour,
        day_of_month=day_of_month,
        month_of_year=month_of_year,
        day_of_week=day_of_week,
        timezone=settings.TIME_ZONE,
    )
    return schedule


def sync_jobs() -> int:
    """把启用的任务写入 beat 计划，停用的置灰，删除的清理。返回生效任务数。"""
    alive_names = []
    registered = 0

    for job in ScheduledJob.objects.all():
        name = periodic_task_name(job.pk)
        alive_names.append(name)

        if not job.enabled:
            PeriodicTask.objects.filter(name=name).update(enabled=False)
            ScheduledJob.objects.filter(pk=job.pk).update(next_run_at=None)
            continue

        try:
            schedule = _crontab_for(job.cron)
        except Exception as exc:  # noqa: BLE001
            logger.error("任务 %s 的 cron 非法（%s）：%s", job.name, job.cron, exc)
            continue

        PeriodicTask.objects.update_or_create(
            name=name,
            defaults={
                "task": RUN_TASK_NAME,
                "crontab": schedule,
                "args": json.dumps([job.pk]),
                "kwargs": json.dumps({"trigger": JobRunLog.Trigger.CRON}),
                "enabled": True,
                "description": f"{job.name} {job.cron}"[:200],
            },
        )
        ScheduledJob.objects.filter(pk=job.pk).update(
            next_run_at=compute_next_run(job.cron)
        )
        registered += 1

    # 任务已被删除：连带清掉 beat 计划，避免继续往队列里投
    PeriodicTask.objects.filter(name__startswith=TASK_PREFIX).exclude(
        name__in=alive_names
    ).delete()
    # 通知 beat 立刻重新加载（否则要等它自己的 sync_every）
    PeriodicTasks.update_changed()
    return registered


def next_run_of(job: ScheduledJob):
    return compute_next_run(job.cron, base=timezone.now())


def is_running() -> bool:
    return heartbeat.read()["running"]


def status_snapshot() -> dict:
    """给页面用：beat 心跳 + broker 地址（隐去密码）+ 生效任务数。"""
    broker = settings.CELERY_BROKER_URL
    if "@" in broker:
        scheme, rest = broker.split("://", 1)
        broker = f"{scheme}://***@{rest.split('@', 1)[1]}"
    return {
        **heartbeat.read(),
        "broker": broker,
        "registered_jobs": ScheduledJob.objects.filter(enabled=True).count(),
    }
