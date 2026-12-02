from datetime import datetime, timedelta

from django.db.models import Sum
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.views import BaseView

from .models import DailyInstanceStat
from .serializers import DailyStatSerializer
from .services import collect_daily_stats


def _parse_date(value):
    if not value:
        return None
    if isinstance(value, datetime):
        return value.date()
    try:
        return datetime.strptime(str(value), "%Y-%m-%d").date()
    except ValueError as exc:
        raise ValidationError("日期格式应为 YYYY-MM-DD") from exc


@extend_schema(tags=["stats"])
class DailyStatView(BaseView):
    read_only = True
    serializer_class = DailyStatSerializer
    queryset = DailyInstanceStat.objects.select_related("department", "cluster")
    filterset_fields = {
        "stat_date": ["exact", "gte", "lte"],
        "department": ["exact"],
        "cluster": ["exact"],
        "cluster__db_type": ["exact"],
        "cluster__environment": ["exact"],
    }
    ordering_fields = ("stat_date", "total", "department__code", "cluster__code")
    ordering = ("-stat_date", "department__code", "cluster__code")

    @extend_schema(
        tags=["stats"],
        summary="手动重算某天的统计（默认昨天）",
        description=(
            "定时任务每天 00:00 自动跑一次；这里可以补算历史日期或重跑当天。"
            "重复执行同一日期是幂等的（唯一键 upsert）。"
        ),
        request=None,
        parameters=[OpenApiParameter("stat_date", str, description="YYYY-MM-DD，默认昨天")],
    )
    @action(detail=False, methods=["post"])
    def recalc(self, request):
        raw = request.data.get("stat_date") or request.query_params.get("stat_date")
        stat_date = _parse_date(raw)
        return Response(collect_daily_stats(stat_date))

    @extend_schema(
        tags=["stats"],
        summary="按日期汇总的实例数量趋势",
        parameters=[OpenApiParameter("days", int, description="最近多少天，默认 7")],
    )
    @action(detail=False, methods=["get"])
    def series(self, request):
        try:
            days = min(max(int(request.query_params.get("days", 7)), 1), 90)
        except (TypeError, ValueError):
            days = 7
        since = timezone.localdate() - timedelta(days=days - 1)
        rows = (
            DailyInstanceStat.objects.filter(stat_date__gte=since)
            .values("stat_date")
            .annotate(
                total=Sum("total"),
                online=Sum("online"),
                offline=Sum("offline"),
                unknown=Sum("unknown"),
            )
            .order_by("stat_date")
        )
        return Response(
            [
                {
                    "stat_date": row["stat_date"].isoformat(),
                    "total": row["total"] or 0,
                    "online": row["online"] or 0,
                    "offline": row["offline"] or 0,
                    "unknown": row["unknown"] or 0,
                }
                for row in rows
            ]
        )
