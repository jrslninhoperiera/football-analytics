@echo off
rem Запуск сайта для себя и друзей в локальной сети (одна Wi-Fi / один роутер).
rem Окно с сервером оставь открытым. Адрес для друзей смотри в окне сервера.
cd /d "%~dp0..\.."
echo Запускаю сервер. Адрес для друзей будет указан в окне сервера.
start "Football Analytics server" cmd /k python -m app.cli serve --host 0.0.0.0 --port 8765
timeout /t 3 /nobreak >nul
start "" http://127.0.0.1:8765
