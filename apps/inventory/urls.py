from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import (
    ClusterView,
    DepartmentView,
    InstanceView,
    PasswordRotationView,
    ProbeAPIView,
)

router = DefaultRouter()
router.register("departments", DepartmentView, basename="department")
router.register("clusters", ClusterView, basename="cluster")
router.register("instances", InstanceView, basename="instance")
router.register("password-rotations", PasswordRotationView, basename="password-rotation")

urlpatterns = [
    # 任意地址探测，放在 router 之前
    path("probe/", ProbeAPIView.as_view(), name="probe"),
] + router.urls
