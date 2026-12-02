from django.contrib import admin

from .models import Cluster, Department, Instance, PasswordRotation


@admin.register(Department)
class DepartmentAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "manager", "contact", "created_at")
    search_fields = ("code", "name", "manager")
    ordering = ("code",)


@admin.register(Cluster)
class ClusterAdmin(admin.ModelAdmin):
    list_display = ("code", "name", "department", "db_type", "environment", "region")
    list_filter = ("db_type", "environment", "department")
    search_fields = ("code", "name")
    list_select_related = ("department",)


@admin.register(Instance)
class InstanceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "cluster",
        "role",
        "host",
        "port",
        "status",
        "last_probe_ok",
        "last_probe_latency_ms",
        "password_updated_at",
    )
    list_filter = ("status", "role", "cluster__db_type", "cluster__environment")
    search_fields = ("name", "host", "cluster__code", "username")
    list_select_related = ("cluster",)
    # 密码密文不在后台直接展示，避免误拷贝
    exclude = ("password_enc",)
    readonly_fields = ("password_updated_at", "last_probe_at", "last_probe_ok", "last_probe_latency_ms")


@admin.register(PasswordRotation)
class PasswordRotationAdmin(admin.ModelAdmin):
    list_display = ("instance", "masked", "trigger", "success", "created_at")
    list_filter = ("trigger", "success")
    search_fields = ("instance__name",)
    list_select_related = ("instance",)
    readonly_fields = [f.name for f in PasswordRotation._meta.fields]

    def has_add_permission(self, request):
        return False
