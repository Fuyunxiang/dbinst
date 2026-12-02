from django.db.models import Count
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import IsAdmin
from apps.core.views import BaseView

from . import services
from .models import Cluster, Department, Instance, PasswordRotation
from .serializers import (
    ClusterSerializer,
    DepartmentSerializer,
    InstanceSerializer,
    PasswordRotationSerializer,
    ProbeRequestSerializer,
    ProbeResultSerializer,
    RevealPasswordSerializer,
)


# ---------------------------------------------------------------- 部门
@extend_schema(tags=["departments"])
class DepartmentView(BaseView):
    serializer_class = DepartmentSerializer
    queryset = Department.objects.annotate(
        cluster_count=Count("clusters", distinct=True),
        instance_count=Count("clusters__instances", distinct=True),
    )
    filterset_fields = {"code": ["exact", "icontains"], "name": ["icontains"]}
    search_fields = ("name", "code", "manager")
    ordering_fields = ("code", "name", "created_at")
    ordering = ("code",)

    @extend_schema(tags=["departments"], summary="部门下拉选项")
    @action(detail=False, methods=["get"])
    def options(self, request):
        return self.options_response()

    def perform_destroy(self, instance):
        # 部门下还有集群时不允许删（Cluster.department 是 PROTECT，这里给个更友好的提示）
        if instance.clusters.exists():
            from rest_framework.exceptions import ValidationError

            raise ValidationError("该部门下还有集群，请先删除或迁移集群")
        super().perform_destroy(instance)


# ---------------------------------------------------------------- 集群
@extend_schema(tags=["clusters"])
class ClusterView(BaseView):
    serializer_class = ClusterSerializer
    queryset = Cluster.objects.select_related("department").annotate(
        instance_count=Count("instances")
    )
    filterset_fields = {
        "department": ["exact"],
        "db_type": ["exact"],
        "environment": ["exact"],
        "code": ["exact", "icontains"],
        "name": ["icontains"],
    }
    search_fields = ("name", "code", "region")
    ordering_fields = ("code", "name", "created_at", "instance_count")
    ordering = ("code",)

    @extend_schema(tags=["clusters"], summary="集群下拉选项（可按部门过滤）")
    @action(detail=False, methods=["get"])
    def options(self, request):
        qs = self.get_queryset()
        department = request.query_params.get("department")
        if department:
            qs = qs.filter(department_id=department)
        return self.options_response(qs)


# ---------------------------------------------------------------- 实例
@extend_schema(tags=["instances"])
class InstanceView(BaseView):
    serializer_class = InstanceSerializer
    queryset = Instance.objects.select_related("cluster", "cluster__department")
    filterset_fields = {
        "cluster": ["exact"],
        "cluster__department": ["exact"],
        "cluster__db_type": ["exact"],
        "cluster__environment": ["exact"],
        "role": ["exact"],
        "status": ["exact"],
        "host": ["exact", "icontains"],
        "name": ["icontains"],
    }
    search_fields = ("name", "host", "cluster__name", "cluster__code", "username")
    ordering_fields = ("name", "host", "port", "created_at", "last_probe_at")
    ordering = ("cluster__code", "name")

    @extend_schema(tags=["instances"], summary="实例下拉选项")
    @action(detail=False, methods=["get"])
    def options(self, request):
        qs = self.get_queryset()
        cluster = request.query_params.get("cluster")
        if cluster:
            qs = qs.filter(cluster_id=cluster)
        return Response(
            list(qs.values("id", "name", "host", "port", "cluster_id"))
        )

    # -------------------------------------------------------- 探测
    @extend_schema(
        tags=["instances"],
        summary="探测单个实例 TCP 端口是否可达",
        description=(
            "对实例的 host:port 发起 TCP 三次握手，只测连通性、不发送任何协议数据，"
            "因此 MySQL / PostgreSQL / Redis / MongoDB 都适用。\n\n"
            "探测结果会同时写回实例的 status、last_probe_at、last_probe_latency_ms。"
        ),
        request=None,
        responses={200: ProbeResultSerializer},
    )
    @action(detail=True, methods=["get", "post"])
    def probe(self, request, pk=None):
        instance = self.get_object()
        result = services.probe_instance(instance)
        return Response(result)

    @extend_schema(
        tags=["instances"],
        summary="批量探测（可按集群/部门/状态过滤）",
        request=None,
        responses={200: ProbeResultSerializer(many=True)},
    )
    @action(detail=False, methods=["post"])
    def probe_all(self, request):
        qs = self.get_queryset()
        cluster = request.query_params.get("cluster")
        department = request.query_params.get("department")
        only_unknown = request.query_params.get("only_unknown")
        if cluster:
            qs = qs.filter(cluster_id=cluster)
        if department:
            qs = qs.filter(cluster__department_id=department)
        if only_unknown in ("1", "true", "yes"):
            qs = qs.filter(status=Instance.Status.UNKNOWN)

        limit = min(int(request.query_params.get("limit", 200) or 200), 500)
        results = [services.probe_instance(inst) for inst in qs[:limit]]
        online = sum(1 for r in results if r["ok"])
        return Response(
            {
                "total": len(results),
                "online": online,
                "offline": len(results) - online,
                "results": results,
            }
        )

    # -------------------------------------------------------- 密码
    @extend_schema(
        tags=["instances"],
        summary="查看实例明文密码（仅管理员）",
        description="解密并返回当前密码。调用方必须是 staff 账号，明文只在本次响应中出现。",
        request=None,
        responses={200: RevealPasswordSerializer},
    )
    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def reveal_password(self, request, pk=None):
        instance = self.get_object()
        from apps.core import crypto

        try:
            raw = services.reveal_password(instance)
        except crypto.DecryptError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(
            {"password": raw, "password_updated_at": instance.password_updated_at}
        )

    @extend_schema(
        tags=["instances"],
        summary="手动轮换实例密码",
        description=(
            "立即生成一个新的随机密码，加密后覆盖实例密码，并写入轮换审计。"
            "响应只返回脱敏值，需要明文请再调用 reveal-password。"
        ),
        request=None,
        responses={200: PasswordRotationSerializer},
    )
    @action(detail=True, methods=["post"])
    def rotate_password(self, request, pk=None):
        instance = self.get_object()
        rotation, _raw = services.rotate_password(
            instance, trigger=PasswordRotation.Trigger.MANUAL
        )
        return Response(PasswordRotationSerializer(rotation).data)

    @extend_schema(tags=["instances"], summary="该实例的密码轮换历史")
    @action(detail=True, methods=["get"])
    def rotations(self, request, pk=None):
        instance = self.get_object()
        qs = instance.password_rotations.all()[:50]
        return Response(PasswordRotationSerializer(qs, many=True).data)


# ---------------------------------------------------------------- 轮换记录
@extend_schema(tags=["instances"])
class PasswordRotationView(BaseView):
    read_only = True
    serializer_class = PasswordRotationSerializer
    queryset = PasswordRotation.objects.select_related("instance")
    filterset_fields = {
        "instance": ["exact"],
        "trigger": ["exact"],
        "success": ["exact"],
        "instance__cluster": ["exact"],
    }
    ordering_fields = ("created_at",)
    ordering = ("-created_at",)


# ---------------------------------------------------------------- 任意地址探测
@extend_schema(
    tags=["instances"],
    summary="探测任意 host:port 的 TCP 连通性",
    description="不依赖实例记录，临时检查某个地址端口是否可达，可用于填表时的连通性预检。",
    request=ProbeRequestSerializer,
    responses={200: ProbeResultSerializer},
    parameters=[
        OpenApiParameter("timeout", float, description="超时秒数，默认取服务端配置（3s）")
    ],
)
class ProbeAPIView(APIView):
    def post(self, request):
        serializer = ProbeRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            timeout = float(request.query_params.get("timeout", 0) or 0) or None
        except (TypeError, ValueError):
            timeout = None
        result = services.probe_tcp(data["host"], data["port"], timeout=timeout)
        return Response({**data, **result})


__all__ = [
    "DepartmentView",
    "ClusterView",
    "InstanceView",
    "PasswordRotationView",
    "ProbeAPIView",
]
