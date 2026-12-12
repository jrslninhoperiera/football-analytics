# Деплой Football Analytics

Подробная инструкция по всем вариантам деплоя перенесена в **[docs/deploy-options.md](../docs/deploy-options.md)**.

- **Основной путь:** публикация `dist/` в ветку `gh-pages` через `python scripts/publish_pages.py` (см. [SECURITY.md](../SECURITY.md) про настройку `GH_TOKEN`).
- **Живой сайт:** https://jrslninhoperiera.github.io/football-analytics/
- **Конфиги в этой папке:**
  - `deploy/docker/` — `Dockerfile`, `docker-compose.yml`, `Caddyfile`, `.dockerignore`
  - `deploy/static/` — `netlify.toml`, `vercel.json`, `_headers`, `.github/workflows/pages.yml`
  - `deploy/systemd/` — юниты сервиса и таймера для Linux VPS
  - `deploy/windows/` — `.bat`-скрипты для локальной сети и Планировщика задач
