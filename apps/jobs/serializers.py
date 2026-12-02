from rest_framework import serializers

from apps.core.exceptions import validate_cron

from .models import JobRunLog, ScheduledJob
from .tasks import TASK_REGISTRY


class ScheduledJobSerializer(serializers.ModelSerializer):
    task_label = serializers.SerializerMethodField()
    task_description = serializers.SerializerMethodField()

    class Meta:
        model = ScheduledJob
        fields = (
            "id",
            "name",
            "task",
            "task_label",
            "task_description",
            "cron",
            "enabled",
            "description",
            "last_run_at",
            "next_run_at",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("last_run_at", "next_run_at", "created_at", "updated_at")

    def get_task_label(self, obj):
        entry = TASK_REGISTRY.get(obj.task)
        return entry["label"] if entry else obj.task

    def get_task_description(self, obj):
        entry = TASK_REGISTRY.get(obj.task)
        return entry["description"] if entry else ""

    def validate_task(self, value):
        if value not in TASK_REGISTRY:
            raise serializers.ValidationError(
                f"未知任务类型，可选：{', '.join(TASK_REGISTRY)}"
            )
        return value

    def validate_cron(self, value):
        return validate_cron(value)


class JobRunLogSerializer(serializers.ModelSerializer):
    job_name = serializers.CharField(source="job.name", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    trigger_display = serializers.CharField(source="get_trigger_display", read_only=True)

    class Meta:
        model = JobRunLog
        fields = (
            "id",
            "job",
            "job_name",
            "task",
            "status",
            "status_display",
            "trigger",
            "trigger_display",
            "started_at",
            "finished_at",
            "duration_ms",
            "output",
            "traceback",
        )
        read_only_fields = fields


class TaskTypeSerializer(serializers.Serializer):
    task = serializers.CharField()
    label = serializers.CharField()
    default_cron = serializers.CharField()
    description = serializers.CharField()
