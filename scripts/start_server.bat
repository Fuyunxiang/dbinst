@echo off
chcp 65001 >nul
cd /d %~dp0..
echo 启动 Django 开发服务器 http://127.0.0.1:8000/
echo 接口文档 http://127.0.0.1:8000/api/docs/
.venv\Scripts\python.exe manage.py runserver 127.0.0.1:8000
pause
