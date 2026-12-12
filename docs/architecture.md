# Архитектура Football Analytics

## Общая схема потоков данных

```
ESPN API ──▶ app/sync.py ──▶ data/leagues/<slug>/matches.csv
                                      │
                                      ▼
                                 app/data.py
                           ┌──────────┴──────────┐
                           ▼                     ▼
                      app/elo.py             app/dc.py
                           └──────────┬──────────┘
                                      ▼
                                app/model.py ──▶ build/leagues/<slug>/model.json
                                      │
bets.csv ──▶ app/bets.py ─────────────┼─────────────▶ app/stats.py
                                      ▼
                                app/report.py
                   (app/templates/dashboard.html + app/static/*)
                                      │
                        ┌─────────────┴─────────────┐
                        ▼                           ▼
                 dist/*.html                  app/server.py
         (scripts/publish_pages.py        (HTTP + POST /api/bet
               → gh-pages)                 с защитой X-Auth-Token)
```

## Модули `app/`

| Модуль | Ответственность |
|---|---|
| `app/leagues.py` | Реестр лиг (`data/leagues.json`), пути к CSV/моделям/HTML, алиасы и канонизация имён команд (`data/aliases.json`). |
| `app/data.py` | Загрузка CSV матчей, приведение типов, веса стадий турнира (`STAGE_WEIGHTS`), резолв имён команд. |
| `app/elo.py` | Хронологический рейтинг Elo с домашним преимуществом (+45), весом стадии `K` и межсезонной регрессией к 1500. |
| `app/dc.py` | Модель Dixon–Coles (атака/защита, затухание по времени `xi`, L2-регуляризация `reg`, векторизованный подбор `rho`). Оптимизация: L-BFGS-B (`scipy`, опционально) или Adam на `numpy` с остановкой по сходимости. |
| `app/model.py` | Матрица счетов `0..10`, рынки (1X2, двойной шанс, тоталы, BTTS, топ счетов), смесь DC + Elo (`DEFAULT_ELO_WEIGHT = 0.75`), честная сезонная кросс-валидация (`cross_validate`). |
| `app/stats.py` | Профили команд, форма, сплиты дом/гости, тренды, H2H, турнирные таблицы. |
| `app/bets.py` | Журнал ставок (`bets.csv`), парсинг рынков/алиасов, авто- и ручной расчёт, ROI, калибровка и сравнение с моделью. |
| `app/sync.py` | Синхронизация из ESPN API с retry/backoff (3 попытки), лимитом запросов, дедупликацией и пост-валидацией (`validate_matches`). |
| `app/report.py` | Сборка JSON-payload (`build_payload`) и генерация самодостаточного HTML-дашборда из `app/templates/dashboard.html`, `app/static/dashboard.css` и `app/static/dashboard.js`. |
| `app/server.py` | Локальный многопоточный HTTP-сервер (`ThreadingHTTPServer`): раздача страниц лиг и `POST /api/bet` с опциональной защитой `X-Auth-Token` (`--token` / `BET_TOKEN`) и лимитом тела 64 КБ. |
| `app/cli.py` | Единый CLI (`python -m app.cli ...`) для всех команд. |

## Ключевые файлы вне `app/`

- `data/leagues.json`, `data/aliases.json`, `data/leagues/<slug>/matches.csv` — исходные данные.
- `bets.csv` — пользовательский журнал ставок.
- `scripts/publish_pages.py` — публикация `dist/` в ветку `gh-pages` (токен только из `GH_TOKEN`/`GITHUB_TOKEN` через credential helper).
- `scripts/auto_update.py` — периодическая синхронизация, пересборка и опциональная публикация.
- `scripts/verify_dashboard.py`, `scripts/dom_test.js`, `scripts/check_js.js` — сверка JS-математики с Python и проверка DOM.
- `tests/test_suite.py` (pytest) и `tests/test_app.py` (smoke-скрипт, 97 проверок).
