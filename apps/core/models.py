from django.conf import settings
from django.db import models


class RequestLog(models.Model):
    """每个 HTTP 请求的耗时快照，由 RequestTimingMiddleware 写入。

    只存必要字段：请求量大的时候这张表会最先膨胀，所以不存 body / header。
    """

    method = models.CharField("方法", max_length=10)
    path = models.CharField("路径", max_length=255)
    query = models.CharField("查询串", max_length=500, blank=True, default="")
    status_code = models.PositiveSmallIntegerField("状态码", db_index=True)
    duration_ms = models.FloatField("耗时(ms)", db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="用户",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    # 用户名的快照：账号被删后仍能追溯是谁调的
    username = models.CharField("用户名", max_length=150, blank=True, default="")
    ip = models.GenericIPAddressField("来源 IP", null=True, blank=True)
    created_at = models.DateTimeField("发生时间", auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "请求日志"
        verbose_name_plural = "请求日志"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["-created_at", "status_code"], name="reqlog_time_status_idx"),
            models.Index(fields=["path"], name="reqlog_path_idx"),
        ]

    def __str__(self):
        return f"{self.method} {self.path} {self.status_code} {self.duration_ms:.1f}ms"
