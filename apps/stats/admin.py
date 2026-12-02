from django.contrib import admin

from .models import DailyInstanceStat


@admin.register(DailyInstanceStat)
class DailyInstanceStatAdmin(admin.ModelAdmin):
    list_display = ("stat_date", "department", "cluster", "total", "online", "offline", "unknown")
    list_filter = ("stat_date", "department", "cluster__db_type")
    search_fields = ("department__code", "cluster__code")
    list_select_related = ("department", "cluster")
    ordering = ("-stat_date",)
