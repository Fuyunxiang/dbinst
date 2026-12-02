@echo off
rem 本地开发：各开一个窗口启动 worker 与 beat（生产环境分开部署，各一份）
cd /d "%~dp0.."
start "dbinst-worker" cmd /k ".venv\Scripts\celery.exe -A config worker -l info -P solo"
start "dbinst-beat"   cmd /k ".venv\Scripts\celery.exe -A config beat -l info"
echo Celery worker / beat started in separate windows.
