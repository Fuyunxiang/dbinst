from django.db import models

from apps.inventory.models import Cluster, Department


class DailyInstanceStat(models.Model):
    """每天 00:00 按「部门 × 集群」维度落库的实例数量快照。

    (stat_date, department, cluster) 唯一，重算时直接 upsert，不会产生重复行。
    """

    stat_date = models.DateField("统计日期", db_index=True)
    department = models.ForeignKey(
        Department,
        verbose_name="部门",
        related_name="daily_stats",
        on_delete=models.CASCADE,
    )
    cluster = models.ForeignKey(
        Cluster,
        verbose_name="集群",
        related_name="daily_stats",
        on_delete=models.CASCADE,
    )
    total = models.PositiveIntegerField("实例总数", default=0)
    online = models.PositiveIntegerField("在线", default=0)
    offline = models.PositiveIntegerField("离线", default=0)
    unknown = models.PositiveIntegerField("状态未知", default=0)
    created_at = models.DateTimeField("创建时间", auto_now_add=True)
    updated_at = models.DateTimeField("更新时间", auto_now=True)

    class Meta:
        verbose_name = "每日实例统计"
        verbose_name_plural = "每日实例统计"
        ordering = ["-stat_date", "department__code", "cluster__code"]
        constraints = [
            models.UniqueConstraint(
                fields=["stat_date", "department", "cluster"],
                name="uniq_daily_stat_date_dept_cluster",
            )
        ]

    def __str__(self):
        return f"{self.stat_date} {self.department.code}/{self.cluster.code}: {self.total}"
