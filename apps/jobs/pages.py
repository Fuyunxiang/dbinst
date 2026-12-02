"""定时任务管理页面（Django 模板 + 原生 JS，无前端构建步骤）。"""

from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from .models import ScheduledJob
from .tasks import TASK_REGISTRY


@login_required
@ensure_csrf_cookie
def job_manage(request):
    """页面只负责渲染骨架，数据全部走 /api/jobs/ 系列接口。"""
    return render(
        request,
        "jobs/manage.html",
        {
            "job_count": ScheduledJob.objects.count(),
            "task_count": len(TASK_REGISTRY),
        },
    )
