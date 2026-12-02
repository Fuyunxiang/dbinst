"""Django 启动时完成两件事：

1. 用 PyMySQL 顶替 MySQLdb（Windows 下免编译 mysqlclient）；
2. 暴露 Celery 应用实例，保证 @shared_task 能绑定到同一个 app。
"""

import pymysql

pymysql.install_as_MySQLdb()

from .celery import app as celery_app  # noqa: E402

__all__ = ("celery_app",)
