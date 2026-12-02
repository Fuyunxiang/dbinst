from django.contrib import admin

from .models import JobRunLog, ScheduledJob


@admin.register(ScheduledJob)
class ScheduledJobAdmin(admin.ModelAdmin):
    list_display = ("name", "task", "cron", "enabled", "last_run_at", "next_run_at")
    list_filter = ("enabled", "task")
    search_fields = ("name", "task")


@admin.register(JobRunLog)
class JobRunLogAdmin(admin.ModelAdmin):
    list_display = ("job", "status", "trigger", "started_at", "duration_ms")
    list_filter = ("status", "trigger", "job")
    search_fields = ("job__name", "output")
    ordering = ("-started_at",)
    readonly_fields = [f.name for f in JobRunLog._meta.fields]

    def has_add_permission(self, request):
        return False
