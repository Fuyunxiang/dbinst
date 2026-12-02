"""把数据库里的定时任务同步到 celery beat 的周期任务表。

平时不需要手动执行：页面新增 / 修改 / 启停 / 删除任务时，接口内部已经同步。
只有批量改库（例如直接写 SQL）或排查问题时才用得上：

    python manage.py sync_beat
"""

from django.core.management.base import BaseCommand

from apps.jobs import scheduler
from apps.jobs.models import ScheduledJob


class Command(BaseCommand):
    help = "同步 ScheduledJob 到 celery beat（django-celery-beat 的 PeriodicTask）"

    def handle(self, *args, **options):
        registered = scheduler.sync_jobs()
        self.stdout.write(
            self.style.SUCCESS(f"已同步 {registered} 个启用任务到 celery beat")
        )
        for job in ScheduledJob.objects.all():
            flag = "启用" if job.enabled else "停用"
            self.stdout.write(
                f"  - [{flag}] {job.name}  cron={job.cron}  下次执行={job.next_run_at or '—'}"
            )
