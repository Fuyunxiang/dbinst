@echo off
rem 启动 Celery worker（Windows 必须用 solo 池，prefork 在 Windows 上不可用）
cd /d "%~dp0.."
.venv\Scripts\celery.exe -A config worker -l info -P solo
