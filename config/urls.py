"""数据库实例管理系统 - 路由总表。"""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import RedirectView
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.api import healthz, readyz

urlpatterns = [
    path("admin/", admin.site.urls),
    # 根路径直接进任务管理页（未登录会被 job_manage 的 login_required 再转去登录页）
    path("", RedirectView.as_view(pattern_name="job-manage", permanent=False), name="home"),
    # 探针：不鉴权、不走 DRF
    path("healthz", healthz, name="healthz"),
    path("readyz", readyz, name="readyz"),
    # 定时任务管理页面（Session 登录）
    path("", include("apps.jobs.pages_urls")),
    # REST API
    path("api/", include("apps.core.urls")),
    path("api/", include("apps.inventory.urls")),
    path("api/", include("apps.stats.urls")),
    path("api/", include("apps.jobs.urls")),
    # 接口文档
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
