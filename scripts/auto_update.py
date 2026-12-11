"""Автообновление: раз в N секунд докачивает матчи из ESPN и пересобирает сайт.

Запуск (постоянно):
    python scripts/auto_update.py --interval 1800 --days 3

Один прогон (для cron / Планировщика задач Windows):
    python scripts/auto_update.py --once --days 3

Лог пишется в logs/auto_update.log и в консоль.
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from app import cli  # noqa: E402
from app import leagues as leagues_mod  # noqa: E402

LOG_PATH = os.path.join(ROOT, "logs", "auto_update.log")


def log(msg: str) -> None:
    line = f"[{datetime.now():%Y-%m-%d %H:%M:%S}] {msg}"
    print(line, flush=True)
    os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
    with open(LOG_PATH, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run_once(days: int) -> None:
    log(f"--- обновление: матчи за последние {days} дн. ---")
    try:
        cli.main(["sync", "--all", "--days", str(days)])
    except SystemExit as exc:
        log(f"sync: {exc}")
    except Exception as exc:  # noqa: BLE001
        log(f"sync error: {exc}")
    try:
        cli.main(["build-site"])
        log("сайт пересобран: dist/")
    except SystemExit as exc:
        log(f"build-site: {exc}")
    except Exception as exc:  # noqa: BLE001
        log(f"build-site error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Автообновление данных и пересборка сайта")
    parser.add_argument("--interval", type=int, default=1800, help="секунд между обновлениями")
    parser.add_argument("--days", type=int, default=3, help="глубина проверки, дней")
    parser.add_argument("--once", action="store_true", help="один прогон и выход")
    args = parser.parse_args()

    leagues = ", ".join(lg["slug"] for lg in leagues_mod.list_leagues())
    log(f"Автообновление запущено (лиги: {leagues}, интервал {args.interval} c, глубина {args.days} дн.)")
    while True:
        run_once(args.days)
        if args.once:
            return
        log(f"следующее обновление через {args.interval // 60} мин")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
