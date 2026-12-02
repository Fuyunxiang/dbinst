from rest_framework import serializers

from apps.core import crypto

from . import services
from .models import Cluster, Department, Instance, PasswordRotation


class DepartmentSerializer(serializers.ModelSerializer):
    cluster_count = serializers.IntegerField(read_only=True, default=0)
    instance_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Department
        fields = (
            "id",
            "name",
            "code",
            "manager",
            "contact",
            "description",
            "cluster_count",
            "instance_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")


class ClusterSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True)
    department_code = serializers.CharField(source="department.code", read_only=True)
    db_type_display = serializers.CharField(source="get_db_type_display", read_only=True)
    environment_display = serializers.CharField(
        source="get_environment_display", read_only=True
    )
    instance_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Cluster
        fields = (
            "id",
            "name",
            "code",
            "department",
            "department_name",
            "department_code",
            "db_type",
            "db_type_display",
            "environment",
            "environment_display",
            "region",
            "description",
            "instance_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("created_at", "updated_at")


class InstanceSerializer(serializers.ModelSerializer):
    # 只写：明文密码不进响应
    password = serializers.CharField(
        write_only=True,
        required=False,
        allow_blank=True,
        min_length=8,
        max_length=128,
        help_text="明文密码，仅用于写入；不传则自动生成一个随机密码",
    )
    password_masked = serializers.SerializerMethodField(help_text="脱敏后的当前密码")
    # 仅创建响应里返回一次，用于把自动生成的初始密码交给调用方
    initial_password = serializers.SerializerMethodField()

    cluster_name = serializers.CharField(source="cluster.name", read_only=True)
    cluster_code = serializers.CharField(source="cluster.code", read_only=True)
    department_name = serializers.CharField(source="cluster.department.name", read_only=True)
    department_code = serializers.CharField(source="cluster.department.code", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    role_display = serializers.CharField(source="get_role_display", read_only=True)

    class Meta:
        model = Instance
        fields = (
            "id",
            "name",
            "cluster",
            "cluster_name",
            "cluster_code",
            "department_name",
            "department_code",
            "role",
            "role_display",
            "host",
            "port",
            "username",
            "password",
            "password_masked",
            "initial_password",
            "password_updated_at",
            "status",
            "status_display",
            "version",
            "last_probe_at",
            "last_probe_ok",
            "last_probe_latency_ms",
            "description",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "password_masked",
            "password_updated_at",
            "status",
            "last_probe_at",
            "last_probe_ok",
            "last_probe_latency_ms",
            "created_at",
            "updated_at",
        )

    def get_password_masked(self, obj):
        if not obj.password_enc:
            return ""
        try:
            return crypto.mask(crypto.decrypt(obj.password_enc))
        except crypto.DecryptError:
            return "（无法解密）"

    def get_initial_password(self, obj):
        # 只在 create() 里赋值，取一次就清空，避免后续序列化重复泄漏
        value = getattr(self, "_initial_password", None)
        if value:
            self._initial_password = None
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", "")
        instance = Instance.objects.create(**validated_data)
        if password:
            services.set_password(instance, password)
        else:
            _, raw = services.rotate_password(
                instance, trigger=PasswordRotation.Trigger.INIT
            )
            self._initial_password = raw
        return instance

    def update(self, instance, validated_data):
        password = validated_data.pop("password", "")
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if password:
            services.set_password(instance, password, trigger=PasswordRotation.Trigger.MANUAL)
        return instance

    def validate_port(self, value):
        if not (1 <= value <= 65535):
            raise serializers.ValidationError("端口必须在 1-65535 之间")
        return value


class PasswordRotationSerializer(serializers.ModelSerializer):
    instance_name = serializers.CharField(source="instance.name", read_only=True)
    trigger_display = serializers.CharField(source="get_trigger_display", read_only=True)

    class Meta:
        model = PasswordRotation
        fields = (
            "id",
            "instance",
            "instance_name",
            "masked",
            "trigger",
            "trigger_display",
            "success",
            "message",
            "created_at",
        )
        read_only_fields = fields


class ProbeRequestSerializer(serializers.Serializer):
    """任意地址探测的请求体。"""

    host = serializers.CharField(max_length=128, help_text="主机名或 IP")
    port = serializers.IntegerField(min_value=1, max_value=65535)


class ProbeResultSerializer(serializers.Serializer):
    """探测结果（文档用）。"""

    instance_id = serializers.IntegerField(required=False)
    instance_name = serializers.CharField(required=False)
    host = serializers.CharField()
    port = serializers.IntegerField()
    ok = serializers.BooleanField()
    latency_ms = serializers.FloatField(required=False, allow_null=True)
    error = serializers.CharField(required=False, allow_blank=True)


class RevealPasswordSerializer(serializers.Serializer):
    password = serializers.CharField()
    password_updated_at = serializers.DateTimeField(allow_null=True)
