"""定时任务实现 + 注册表。

新增任务只需要两步：
1. 写一个无参函数，返回一句执行摘要（字符串）；
2. 在 TASK_REGISTRY 里登记 key -> {func, label, cron, description}。

页面新增任务时从注册表里选类型，cron 可以在页面随时改。
"""

import json
import logging
import time
import traceback

from celery import shared_task
from django.db import close_old_connections
from django.utils import timezone

from apps.core.cron import compute_next_run
from apps.inventory.models import Instance, PasswordRotation
from apps.inventory.services import probe_instance, rotate_password
from apps.stats.services import collect_daily_stats

from .models import JobRunLog, ScheduledJob

logger = logging.getLogger(__name__)


def task_rotate_instance_passwords() -> str:
    """每 12 小时轮换所有实例的账号密码（加密存储 + 审计）。"""
    total = success = failed = 0
    failures = []
    for instance in Instance.objects.select_related("cluster").iterator():
        total += 1
        rotation, _raw = rotate_password(
            instance, trigger=PasswordRotation.Trigger.SCHEDULED
        )
        if rotation.success:
            success += 1
        else:
            failed += 1
            failures.append(f"{instance.name}: {rotation.message[:60]}")

    text = f"轮换实例 {total} 个：成功 {success}，失败 {failed}"
    if failures:
        text += "\n失败明细：\n" + "\n".join(failures[:20])
    return text


def task_collect_daily_stats() -> str:
    """每天 00:00 按部门 × 集群统计实例数量并落库（默认统计昨天）。"""
    summary = collect_daily_stats()
    return json.dumps(summary, ensure_ascii=False)


def task_probe_all_instances() -> str:
    """批量探测所有实例的端口连通性，更新在线状态。"""
    total = online = 0
    for instance in Instance.objects.select_related("cluster").iterator():
        total += 1
        result = probe_instance(instance)
        if result["ok"]:
            online += 1
    return f"探测实例 {total} 个：在线 {online}，离线 {total - online}"


#: 任务注册表：页面下拉、cron 默认值都从这里来
TASK_REGISTRY = {
    "rotate_instance_passwords": {
        "func": task_rotate_instance_passwords,
        "label": "实例密码轮换",
        "default_cron": "0 */12 * * *",  # 每 12 小时（00:00 / 12:00）
        "description": "为所有实例生成新的随机密码，加密存储并记录轮换审计",
    },
    "collect_daily_stats": {
        "func": task_collect_daily_stats,
        "label": "每日实例统计",
        "default_cron": "0 0 * * *",  # 每天 00:00
        "description": "按部门和集群维度统计实例数量，写入每日统计表",
    },
    "probe_all_instances": {
        "func": task_probe_all_instances,
        "label": "批量端口探测",
        "default_cron": "*/5 * * * *",
        "description": "批量探测实例 TCP 端口，刷新在线/离线状态",
    },
}

DEFAULT_JOBS = [
    {
        "name": "实例密码轮换（12 小时）",
        "task": "rotate_instance_passwords",
        "cron": TASK_REGISTRY["rotate_instance_passwords"]["default_cron"],
        "description": "每 12 小时把所有实例的密码随机轮换一次，密文入库",
    },
    {
        "name": "每日实例统计（00:00）",
        "task": "collect_daily_stats",
        "cron": TASK_REGISTRY["collect_daily_stats"]["default_cron"],
        "description": "每天 00:00 统计前一天的实例数量（部门 × 集群）",
    },
    {
        "name": "批量端口探测（5 分钟）",
        "task": "probe_all_instances",
        "cron": TASK_REGISTRY["probe_all_instances"]["default_cron"],
        "description": "每 5 分钟探测一次所有实例的端口连通性",
        "enabled": False,
    },
]


def execute_job(job: ScheduledJob, trigger: str = JobRunLog.Trigger.CRON) -> JobRunLog:
    """执行一次任务并落执行日志；任何异常都不外抛，避免拖垮 worker。"""
    close_old_connections()

    log = JobRunLog.objects.create(
        job=job, task=job.task, trigger=trigger, status=JobRunLog.Status.RUNNING
    )
    started = time.perf_counter()
    entry = TASK_REGISTRY.get(job.task)

    try:
        if not entry:
            raise ValueError(f"任务标识未注册：{job.task}")
        output = entry["func"]()
        log.status = JobRunLog.Status.SUCCESS
        log.output = str(output or "")[:20000]
    except Exception as exc:  # noqa: BLE001
        log.status = JobRunLog.Status.FAILED
        log.output = f"{type(exc).__name__}: {exc}"
        log.traceback = traceback.format_exc()[:20000]
        logger.exception("定时任务 %s 执行失败", job.name)
    finally:
        log.finished_at = timezone.now()
        log.duration_ms = round((time.perf_counter() - started) * 1000, 2)
        log.save(update_fields=["status", "output", "traceback", "finished_at", "duration_ms"])
        ScheduledJob.objects.filter(pk=job.pk).update(
            last_run_at=log.finished_at,
            next_run_at=compute_next_run(job.cron) if job.enabled else None,
        )

    return log


@shared_task(name="jobs.run_scheduled_job")
def run_scheduled_job(job_id: int, trigger: str = JobRunLog.Trigger.CRON) -> str:
    """worker 侧入口：由 celery beat 投递（trigger=cron），也可手动 delay（trigger=manual）。

    任务定义可能在投递后被停用或删除，执行前重新读库确认，避免跑已下线任务。
    """
    close_old_connections()

    job = ScheduledJob.objects.filter(pk=job_id, enabled=True).first()
    if job is None:
        logger.warning("任务 %s 不存在或已停用，跳过本次执行", job_id)
        return "skipped"

    log = execute_job(job, trigger=trigger)
    logger.info("任务 [%s] 执行完成：%s（%sms）", job.name, log.get_status_display(), log.duration_ms)
    return log.status


def enqueue_job(job: ScheduledJob, trigger: str = JobRunLog.Trigger.MANUAL):
    """异步投递到 RabbitMQ，返回 AsyncResult（不等待执行）。"""
    return run_scheduled_job.delay(job.pk, trigger)
