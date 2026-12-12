"""Публикация собранного сайта в ветку gh-pages (GitHub Pages без Actions).

Зачем: GitHub Pages умеет отдавать статику прямо из ветки, поэтому для обновлений
не нужен workflow и scope `workflow` у токена.

Использование:
    python scripts/publish_pages.py                 # собрать сайт и запушить gh-pages
    python scripts/publish_pages.py --no-build      # только запушить уже собранное
    python scripts/publish_pages.py --dry-run       # показать, что будет сделано

Токен берётся ТОЛЬКО из переменной окружения GH_TOKEN (или GITHUB_TOKEN).
Путь к git можно переопределить через переменную окружения GIT_BIN.
Репозиторий по умолчанию: jrslninhoperiera/football-analytics (--repo).
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, "dist")


def find_git() -> str | None:
    env_git = os.environ.get("GIT_BIN")
    if env_git and os.path.exists(env_git):
        return env_git
    return shutil.which("git")


def find_token() -> str | None:
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    return token.strip() if token and token.strip() else None


def _git_auth_env(token: str) -> dict[str, str]:
    """Передаёт токен в git через credential helper в env — без URL, .git/config и argv."""
    env = os.environ.copy()
    env["GH_TOKEN"] = token
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_CONFIG_COUNT"] = "2"
    env["GIT_CONFIG_KEY_0"] = "credential.helper"
    env["GIT_CONFIG_VALUE_0"] = ""
    env["GIT_CONFIG_KEY_1"] = "credential.helper"
    env["GIT_CONFIG_VALUE_1"] = '!f() { echo username=x-access-token; echo "password=$GH_TOKEN"; }; f'
    return env


def run(cmd: list[str], cwd: str, env: dict[str, str] | None = None) -> None:
    subprocess.run(cmd, cwd=cwd, check=True, env=env)


def main() -> None:
    parser = argparse.ArgumentParser(description="Публикация dist/ в ветку gh-pages")
    parser.add_argument("--repo", default=os.environ.get("GH_REPO", "jrslninhoperiera/football-analytics"))
    parser.add_argument("--no-build", action="store_true", help="не пересобирать сайт")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    git = find_git()
    if not git:
        sys.exit("git не найден. Установи Git (https://git-scm.com) или задай переменную GIT_BIN.")
    token = find_token()
    if not token and not args.dry_run:
        sys.exit(
            "Не задана переменная окружения GH_TOKEN (или GITHUB_TOKEN).\n"
            "См. SECURITY.md: как выпустить токен и задать GH_TOKEN."
        )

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
    remote_url = f"https://github.com/{args.repo}.git"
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
        run([git, "remote", "add", "origin", remote_url], cwd=tmp)
        run([git, "push", "-f", "origin", "gh-pages"], cwd=tmp, env=_git_auth_env(token))
        print(f"Опубликовано в ветку gh-pages: https://github.com/{args.repo}")
        print(f"Сайт: https://{args.repo.split('/')[0]}.github.io/{args.repo.split('/')[1]}/")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
