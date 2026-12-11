@echo off
rem Автообновление: докачивает матчи и пересобирает сайт каждые 30 минут.
rem Оставь это окно открытым (или поставь в Планировщик задач: update_once.bat).
cd /d "%~dp0..\.."
python scripts\auto_update.py --interval 1800 --days 3
