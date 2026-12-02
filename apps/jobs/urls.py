from rest_framework.routers import DefaultRouter

from .views import JobRunLogView, ScheduledJobView

router = DefaultRouter()
router.register("jobs", ScheduledJobView, basename="job")
router.register("job-logs", JobRunLogView, basename="job-log")

urlpatterns = router.urls
