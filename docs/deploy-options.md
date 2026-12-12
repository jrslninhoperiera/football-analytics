# Варианты деплоя и автообновления

## Основной путь: GitHub Pages (ветка `gh-pages`)

Живой сайт: https://jrslninhoperiera.github.io/football-analytics/  
Репозиторий: https://github.com/jrslninhoperiera/football-analytics (ветка `main` — код, ветка `gh-pages` — собранная статика `dist/`).

Публикация локально:
```powershell
$env:GH_TOKEN = "github_pat_..."
python scripts\publish_pages.py
```

Обновление данных из ESPN + пересборка + публикация одной командой:
```powershell
python scripts\auto_update.py --once --days 3 --publish
```

> Токен читается **только** из `GH_TOKEN`/`GITHUB_TOKEN` и передаётся в `git` через credential helper в переменных окружения (не попадает в URL, `.git/config` и логи). Подробнее: [SECURITY.md](../SECURITY.md).  
> Если системного `git` нет в `PATH`, задай путь через переменную `GIT_BIN`.

---

## Сравнение вариантов

| Вариант | Ссылка | Форма ставок (`POST /api/bet`) | Автообновление | Цена |
|---|---|---|---|---|
| **GitHub Pages (`publish_pages.py`)** | `https://user.github.io/repo/` | нет (снимок на момент сборки) | через `auto_update.py --publish` или Планировщик | 0 |
| **Локальная сеть (LAN)** | `http://192.168.x.x:8765` | да (с `--token` / `BET_TOKEN`) | `deploy/windows/update_loop.bat` | 0 |
| **Netlify Drop / Vercel** | `https://xxx.netlify.app` | нет | вручную или через CI | 0 |
| **VPS + Docker (или systemd)** | `http://IP:8765` / `https://домен` | да (с `BET_TOKEN`) | контейнер `updater` / `systemd` timer | ~$5–10/мес |

---

## Альтернативные варианты (конфиги в `deploy/`)

### A. Локальная сеть (Windows)
1. Задай токен защиты (рекомендуется): `set BET_TOKEN=секрет`.
2. Запусти `deploy/windows/start_lan.bat` (или `python -m app.cli serve --host 0.0.0.0 --port 8765 --token секрет`).
3. Для автообновления: `deploy/windows/update_loop.bat` (или Планировщик задач Windows с `deploy/windows/update_once.bat`).

### B. Статика (Netlify / Vercel)
1. `python -m app.cli build-site` → папка `dist/`.
2. Перетащи `dist/` в https://app.netlify.com/drop или используй `deploy/static/netlify.toml`, `deploy/static/vercel.json`, `deploy/static/_headers`.

### C. VPS + Docker / systemd
- **Docker:** `docker compose -f deploy/docker/docker-compose.yml up -d --build` (для HTTPS через Caddy: `--profile https` с `DOMAIN` в `deploy/docker/.env`). Задай `BET_TOKEN` в окружении контейнера `web`.
- **systemd:** юниты в `deploy/systemd/` (`football-analytics.service`, `football-update.service`, `football-update.timer`).

### D. GitHub Actions для Pages (уже настроено)
Живой сайт обновляется автоматически: `.github/workflows/auto-update.yml` каждые 3 часа выполняет
`sync --all --days 3` → `build-site` → коммит данных в `main` → публикацию `dist/` в ветку `gh-pages`.
GitHub Pages отдаёт статику из ветки `gh-pages` (Settings → Pages → Source: Deploy from a branch).

Альтернатива — деплой через Actions-артефакт: шаблон лежит в `deploy/static/.github/workflows/pages.yml`;
для неё нужно переключить Settings → Pages → Source на **GitHub Actions**.

Проверить прогоны: https://github.com/jrslninhoperiera/football-analytics/actions

---

## Добавление новой лиги

1. Добавь запись в `data/leagues.json` (уже предустановлены `ucl`, `epl`, `laliga`, `seriea`, `bundesliga`, `ligue1`).
2. Докачай матчи:
   ```bat
   python -m app.cli sync --league seriea --from 2025-08-01 --to 2026-06-01
   ```
3. Пересобери сайт:
   ```bat
   python -m app.cli build-site
   ```
4. При расхождении названий команд добавь алиас в `data/aliases.json`.
