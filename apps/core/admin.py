from django.contrib import admin

from .models import RequestLog


@admin.register(RequestLog)
class RequestLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "method", "path", "status_code", "duration_ms", "username", "ip")
    list_filter = ("method", "status_code")
    search_fields = ("path", "username")
    ordering = ("-created_at",)
    readonly_fields = [f.name for f in RequestLog._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
