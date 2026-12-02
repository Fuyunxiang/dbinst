from rest_framework import serializers

from .models import DailyInstanceStat


class DailyStatSerializer(serializers.ModelSerializer):
    department_code = serializers.CharField(source="department.code", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    cluster_code = serializers.CharField(source="cluster.code", read_only=True)
    cluster_name = serializers.CharField(source="cluster.name", read_only=True)
    db_type = serializers.CharField(source="cluster.db_type", read_only=True)
    environment = serializers.CharField(source="cluster.environment", read_only=True)

    class Meta:
        model = DailyInstanceStat
        fields = (
            "id",
            "stat_date",
            "department",
            "department_code",
            "department_name",
            "cluster",
            "cluster_code",
            "cluster_name",
            "db_type",
            "environment",
            "total",
            "online",
            "offline",
            "unknown",
            "created_at",
            "updated_at",
        )
        read_only_fields = fields
