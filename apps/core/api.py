"""登录、当前用户、请求耗时监控的接口。"""

from datetime import timedelta

from django.db import connection
from django.db.models import Avg, Count, Max
from django.http import JsonResponse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from .models import RequestLog
from .views import BaseView


# ---------------------------------------------------------------- 探针
@never_cache
def healthz(request):
    """存活探针：只确认进程能响应，不查数据库。"""
    return JsonResponse({"status": "ok", "service": "db-instance-manager"})


@never_cache
def readyz(request):
    """就绪探针：数据库连不上就 503。"""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"status": "error", "database": str(exc)[:200]}, status=503)
    return JsonResponse({"status": "ok", "database": "up"})


# ---------------------------------------------------------------- 认证
class LoginSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        data = super().validate(attrs)
        user = self.user
        data["user"] = {
            "id": user.pk,
            "username": user.get_username(),
            "is_staff": user.is_staff,
            "is_superuser": user.is_superuser,
        }
        return data


@extend_schema(tags=["auth"], summary="登录换取 JWT")
class LoginView(TokenObtainPairView):
    serializer_class = LoginSerializer


class MeSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.CharField()
    is_staff = serializers.BooleanField()
    is_superuser = serializers.BooleanField()


@extend_schema(tags=["auth"], summary="当前登录用户")
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user
        return Response(
            {
                "id": user.pk,
                "username": user.get_username(),
                "email": user.email,
                "is_staff": user.is_staff,
                "is_superuser": user.is_superuser,
            }
        )


# ---------------------------------------------------------------- 请求耗时
class RequestLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequestLog
        fields = (
            "id",
            "method",
            "path",
            "query",
            "status_code",
            "duration_ms",
            "username",
            "ip",
            "created_at",
        )


@extend_schema(tags=["monitor"], summary="请求日志列表（支持筛选/排序）")
class RequestLogView(BaseView):
    """只读：请求日志由中间件写入，不开放增删改。"""

    read_only = True
    serializer_class = RequestLogSerializer
    queryset = RequestLog.objects.all()
    filterset_fields = {
        "method": ["exact"],
        "status_code": ["exact", "gte", "lt"],
        "path": ["exact", "icontains"],
        "username": ["icontains"],
        "duration_ms": ["gte", "lte"],
    }
    search_fields = ("path", "username")
    ordering_fields = ("created_at", "duration_ms", "status_code")
    ordering = ("-created_at",)


@extend_schema(
    tags=["monitor"],
    summary="请求耗时统计（平均 / P95 / 最大 / 慢接口）",
    parameters=[
        OpenApiParameter("hours", int, description="统计最近多少小时，默认 24"),
        OpenApiParameter("top", int, description="返回最慢的 N 条请求，默认 10"),
    ],
)
class RequestLogStatsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        try:
            hours = max(int(request.query_params.get("hours", 24)), 1)
        except (TypeError, ValueError):
            hours = 24
        try:
            top = min(max(int(request.query_params.get("top", 10)), 1), 100)
        except (TypeError, ValueError):
            top = 10

        since = timezone.now() - timedelta(hours=hours)
        qs = RequestLog.objects.filter(created_at__gte=since)

        total = qs.count()
        agg = qs.aggregate(avg=Avg("duration_ms"), max=Max("duration_ms"))
        # SQLite 没有 percentile_cont，取耗时序列在内存里算分位（最多 20000 条，够用）
        durations = list(qs.order_by("duration_ms").values_list("duration_ms", flat=True)[:20000])
        p95 = durations[min(int(len(durations) * 0.95), len(durations) - 1)] if durations else 0

        by_status = list(
            qs.values("status_code").annotate(count=Count("id")).order_by("-count")[:10]
        )
        by_path = list(
            qs.values("path")
            .annotate(count=Count("id"), avg_ms=Avg("duration_ms"), max_ms=Max("duration_ms"))
            .order_by("-max_ms")[:top]
        )

        return Response(
            {
                "window_hours": hours,
                "total_requests": total,
                "avg_ms": round(agg["avg"] or 0, 2),
                "p95_ms": round(float(p95 or 0), 2),
                "max_ms": round(agg["max"] or 0, 2),
                "status_breakdown": by_status,
                "slowest_paths": by_path,
                "slowest_requests": RequestLogSerializer(
                    qs.order_by("-duration_ms")[:top], many=True
                ).data,
            }
        )
