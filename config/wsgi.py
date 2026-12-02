"""WSGI 入口（gunicorn / uWSGI 使用）。

gunicorn 示例：
    gunicorn config.wsgi:application -w 3 -b 0.0.0.0:8000
"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_wsgi_application()
