from django.db import models


class ScheduledJob(models.Model):
    """定时任务定义：任务实现注册在 apps.jobs.tasks.TASK_REGISTRY 里。

    页面保存后立即 sync 到调度器（热更新），不用重启进程。
    """

    name = models.CharField("任务名称", max_length=64, unique=True)
    task = models.CharField("任务标识", max_length=64, help_text="对应 TASK_REGISTRY 的 key")
    cron = models.CharField("cron 表达式", max_length=64, help_text="5 段式：分 时 日 月 周")
    enabled = models.BooleanField("是否启用", default=True)
    description = models.CharField("说明", max_length=255, blank=True, default="")
    last_run_at = models.DateTimeField("上次执行", null=True, blank=True)
    next_run_at = models.DateTimeField("下次执行", null=True, blank=True)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "定时任务"
        verbose_name_plural = "定时任务"
        ordering = ["id"]

    def save(self, *args, **kwargs):
        # 保存时就算好下次执行时间，避免只能在「调度器刚好在跑」时才有值
        from apps.core.cron import compute_next_run

        self.next_run_at = compute_next_run(self.cron) if (self.cron and self.enabled) else None
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.name}({self.cron})"


class JobRunLog(models.Model):
    class Status(models.TextChoices):
        SUCCESS = "success", "成功"
        FAILED = "failed", "失败"
        RUNNING = "running", "执行中"

    class Trigger(models.TextChoices):
        CRON = "cron", "定时触发"
        MANUAL = "manual", "手动触发"

    job = models.ForeignKey(
        ScheduledJob,
        verbose_name="任务",
        related_name="logs",
        on_delete=models.CASCADE,
    )
    task = models.CharField("任务标识", max_length=64, blank=True, default="")
    status = models.CharField(
        "状态", max_length=16, choices=Status.choices, default=Status.RUNNING
    )
    trigger = models.CharField(
        "触发方式", max_length=16, choices=Trigger.choices, default=Trigger.CRON
    )
    started_at = models.DateTimeField("开始时间", auto_now_add=True, db_index=True)
    finished_at = models.DateTimeField("结束时间", null=True, blank=True)
    duration_ms = models.FloatField("耗时(ms)", null=True, blank=True)
    output = models.TextField("输出", blank=True, default="")
    traceback = models.TextField("异常堆栈", blank=True, default="")

    class Meta:
        verbose_name = "任务执行日志"
        verbose_name_plural = "任务执行日志"
        ordering = ["-started_at"]

    def __str__(self):
        return f"{self.job.name} {self.started_at:%Y-%m-%d %H:%M:%S} {self.status}"
