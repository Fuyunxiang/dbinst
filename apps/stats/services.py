"""每日实例统计：按「部门 × 集群」维度聚合实例数量。"""

import logging
from datetime import timedelta

from django.db.models import Count, Q
from django.utils import timezone

from apps.inventory.models import Cluster

from .models import DailyInstanceStat

logger = logging.getLogger(__name__)


def resolve_stat_date(stat_date=None):
    """不传日期时统计「昨天」——00:00 跑的时候，昨天刚好过完，语义最清晰。"""
    if stat_date:
        return stat_date
    return timezone.localdate() - timedelta(days=1)


def collect_daily_stats(stat_date=None) -> dict:
    """统计指定日期各「部门 × 集群」的实例数量并写入数据库。

    以集群为基准做左连接，没有任何实例的集群也会落一条 0 记录，
    保证统计口径完整（否则报表里会缺行，看不出是 0 还是漏了）。
    重复执行同一天是幂等的（唯一键 + upsert）。
    """
    stat_date = resolve_stat_date(stat_date)

    clusters = list(
        Cluster.objects.select_related("department").values(
            "id", "department_id", "code", "name", "department__code"
        )
    )

    # 一次聚合拿到所有集群的状态分布，避免 N+1
    rows = (
        Cluster.objects.values("id")
        .annotate(
            total=Count("instances"),
            online=Count("instances", filter=Q(instances__status="online")),
            offline=Count("instances", filter=Q(instances__status="offline")),
            unknown=Count("instances", filter=Q(instances__status="unknown")),
        )
    )
    by_cluster = {row["id"]: row for row in rows}

    objects = []
    for cluster in clusters:
        agg = by_cluster.get(cluster["id"], {})
        # 用 update_or_create 而不是 bulk_create(update_conflicts=True)：
        # 后者只有 SQLite / PostgreSQL 支持，MySQL 会抛 NotSupportedError。
        # 统计行数 = 集群数（几十到几百），逐条 upsert 完全可以接受。
        stat, _ = DailyInstanceStat.objects.update_or_create(
            stat_date=stat_date,
            department_id=cluster["department_id"],
            cluster_id=cluster["id"],
            defaults={
                "total": agg.get("total", 0),
                "online": agg.get("online", 0),
                "offline": agg.get("offline", 0),
                "unknown": agg.get("unknown", 0),
            },
        )
        objects.append(stat)

    summary = {
        "stat_date": stat_date.isoformat(),
        "clusters": len(objects),
        "total_instances": sum(o.total for o in objects),
        "online": sum(o.online for o in objects),
        "offline": sum(o.offline for o in objects),
        "unknown": sum(o.unknown for o in objects),
    }
    logger.info(
        "每日统计完成 date=%s 集群=%s 实例=%s",
        summary["stat_date"],
        summary["clusters"],
        summary["total_instances"],
    )
    return summary
