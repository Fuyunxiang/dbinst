from django.urls import path
from rest_framework.routers import DefaultRouter

from .api import LoginView, MeView, RequestLogStatsView, RequestLogView

router = DefaultRouter()
router.register("request-logs", RequestLogView, basename="request-log")

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/me/", MeView.as_view(), name="me"),
    # 注意：自定义路径要放在 router 之前，否则会被 detail 路由当成 pk
    path("request-logs/stats/", RequestLogStatsView.as_view(), name="request-log-stats"),
] + router.urls
