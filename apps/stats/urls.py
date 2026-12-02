from rest_framework.routers import DefaultRouter

from .views import DailyStatView

router = DefaultRouter()
router.register("daily-stats", DailyStatView, basename="daily-stat")

urlpatterns = router.urls
