@echo off
rem Один прогон обновления (для Планировщика задач Windows).
cd /d "%~dp0..\.."
python scripts\auto_update.py --once --days 3
