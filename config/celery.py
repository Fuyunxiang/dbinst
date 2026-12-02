"""Celery 应用入口。

启动 worker（Windows 下必须用 solo 池）：
    celery -A config worker -l info -P solo
启动 beat（周期任务调度，调度器类由 settings.CELERY_BEAT_SCHEDULER 指定，
不要在命令里加 -S django，否则会覆盖成默认的 DatabaseScheduler，丢掉心跳）：
    celery -A config beat -l info
"""

import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("dbinst")

# 所有 CELERY_* 配置项都从 Django settings 读取
app.config_from_object("django.conf:settings", namespace="CELERY")

# 自动发现各 app 下的 tasks.py
app.autodiscover_tasks()
