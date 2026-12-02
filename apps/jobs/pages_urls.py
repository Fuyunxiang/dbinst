from django.urls import path

from .pages import job_manage

urlpatterns = [
    path("jobs/", job_manage, name="job-manage"),
]
