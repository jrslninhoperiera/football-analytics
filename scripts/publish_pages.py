"""Публикация собранного сайта в ветку gh-pages (GitHub Pages без Actions).

Зачем: GitHub Pages умеет отдавать статику прямо из ветки, поэтому для обновлений
не нужен workflow и scope `workflow` у токена.

Использование:
    python scripts/publish_pages.py                 # собрать сайт и запушить gh-pages
    python scripts/publish_pages.py --no-build      # только запушить уже собранное
    python scripts/publish_pages.py --dry-run       # показать, что будет сделано

Токен берётся из:
    1) переменной окружения GH_TOKEN (или GITHUB_TOKEN);
    2) файла .gh_token.tmp в корне проекта (gitignored).
Репозиторий по умолчанию: jrslninhoperiera/football-analytics (можно переопределить --repo).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")
TOKEN_FILES = [os.path.join(ROOT, ".gh_token.tmp"), os.path.join(ROOT, ".gh_token")]


def find_git() -> str | None:
    local = os.path.join(ROOT, "tools", "git", "cmd", "git.exe")
    if os.path.exists(local):
        return local
    return shutil.which("git")


def find_token() -> str | None:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if token:
        return token.strip()
    for path in TOKEN_FILES:
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                return f.read().strip()
    return None


def run(cmd: list[str], cwd: str, env: dict | None = None) -> None:
    subprocess.run(cmd, cwd=cwd, check=True, env=env)


def main() -> None:
    parser = argparse.ArgumentParser(description="Публикация dist/ в ветку gh-pages")
    parser.add_argument("--repo", default=os.environ.get("GH_REPO", "jrslninhoperiera/football-analytics"))
    parser.add_argument("--no-build", action="store_true", help="не пересобирать сайт")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    git = find_git()
    if not git:
        sys.exit("git не найден. Установи Git или положи портативный в tools/git.")
    token = find_token()
    if not token:
        sys.exit("Не найден GH_TOKEN (env) и файл .gh_token.tmp.\n"
                 "Создай токен: https://github.com/settings/tokens (scope repo) и положи в .gh_token.tmp")

    if not args.no_build:
        print("Собираю сайт...")
        subprocess.run([sys.executable, "-m", "app.cli", "build-site"], cwd=ROOT, check=True)
    if not os.path.isdir(DIST):
        sys.exit("Нет папки dist/ — сначала собери сайт: python -m app.cli build-site")

    if args.dry_run:
        print(f"[dry-run] репозиторий: {args.repo}, ветка: gh-pages, файлы: {sorted(os.listdir(DIST))}")
        return

    tmp = os.path.join(ROOT, "build", "publish_tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp, exist_ok=True)
    try:
        for name in os.listdir(DIST):
            src = os.path.join(DIST, name)
            dst = os.path.join(tmp, name)
            if os.path.isdir(src):
                shutil.copytree(src, dst)
            else:
                shutil.copyfile(src, dst)
        with open(os.path.join(tmp, ".nojekyll"), "w", encoding="utf-8") as f:
            f.write("")

        run([git, "init", "-b", "gh-pages"], cwd=tmp)
        run([git, "config", "user.name", "football-analytics"], cwd=tmp)
        run([git, "config", "user.email", "actions@users.noreply.github.com"], cwd=tmp)
        run([git, "add", "-A"], cwd=tmp)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        run([git, "commit", "-m", f"deploy: {stamp}"], cwd=tmp)
        run([git, "remote", "add", "origin",
             f"https://x-access-token:{token}@github.com/{args.repo}.git"], cwd=tmp)
        run([git, "push", "-f", "origin", "gh-pages"], cwd=tmp)
        print(f"Опубликовано в ветку gh-pages: https://github.com/{args.repo}")
        print(f"Сайт: https://{args.repo.split('/')[0]}.github.io/{args.repo.split('/')[1]}/")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
