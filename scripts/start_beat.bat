@echo off
rem 启动 Celery beat（数据库调度器，周期任务来自 django-celery-beat 表）
cd /d "%~dp0.."
.venv\Scripts\celery.exe -A config beat -l info
