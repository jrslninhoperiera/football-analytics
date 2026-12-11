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


def publish() -> None:
    script = os.path.join(ROOT, "scripts", "publish_pages.py")
    try:
        import subprocess
        subprocess.run([sys.executable, script, "--no-build"], cwd=ROOT, check=True)
        log("сайт опубликован в ветку gh-pages")
    except Exception as exc:  # noqa: BLE001
        log(f"publish error: {exc}")


def run_once(days: int, do_publish: bool = False) -> None:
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
        if do_publish:
            publish()
    except SystemExit as exc:
        log(f"build-site: {exc}")
    except Exception as exc:  # noqa: BLE001
        log(f"build-site error: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Автообновление данных и пересборка сайта")
    parser.add_argument("--interval", type=int, default=1800, help="секунд между обновлениями")
    parser.add_argument("--days", type=int, default=3, help="глубина проверки, дней")
    parser.add_argument("--once", action="store_true", help="один прогон и выход")
    parser.add_argument("--publish", action="store_true", help="публиковать в GitHub Pages (gh-pages)")
    args = parser.parse_args()

    leagues = ", ".join(lg["slug"] for lg in leagues_mod.list_leagues())
    log(f"Автообновление запущено (лиги: {leagues}, интервал {args.interval} c, глубина {args.days} дн.)")
    while True:
        run_once(args.days, do_publish=args.publish)
        if args.once:
            return
        log(f"следующее обновление через {args.interval // 60} мин")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()
