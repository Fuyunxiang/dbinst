"""带心跳的 DatabaseScheduler。

django-celery-beat 默认的数据库调度器不会暴露自己的存活状态，Web 侧
无法区分「beat 没启动」和「beat 启动了但当前没任务」。这里重写 tick()，
每轮写一次心跳文件（复用原来的 heartbeat 模块，页面展示逻辑不用改）。
"""

import logging
import os

from django_celery_beat.schedulers import DatabaseScheduler

from . import heartbeat

logger = logging.getLogger(__name__)


class OpsmsDatabaseScheduler(DatabaseScheduler):
    def tick(self, *args, **kwargs):
        try:
            heartbeat.touch({"scheduler": "celery-beat", "pid": os.getpid()})
        except Exception:  # noqa: BLE001 - 心跳失败不能影响调度
            logger.warning("写入 beat 心跳失败", exc_info=True)
        return super().tick(*args, **kwargs)
