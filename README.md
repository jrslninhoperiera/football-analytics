# FAnalytics — статистика, вероятности и оценка твоего уровня

**Живой сайт:** https://jrslninhoperiera.github.io/football-analytics/ — GitHub Pages, ветка `gh-pages`. Данные обновляются автоматически каждые 3 часа (`.github/workflows/auto-update.yml`: sync → build-site → публикация). Вручную: `python scripts/publish_pages.py`.

Личный инструмент для тебя и друзей: **подробная статистика** матчей + **немного вероятности** (ориентир) + **журнал ставок с оценкой твоего уровня анализа**. Поддерживает несколько лиг, автообновление из открытого API ESPN и готов к деплою.

---

## Публикация на GitHub Pages

Репозиторий: https://github.com/jrslninhoperiera/football-analytics (ветка `main` — код, ветка `gh-pages` — собранный сайт).

```bat
python scripts\publish_pages.py                          :: собрать сайт и опубликовать
python scripts\auto_update.py --once --days 3 --publish  :: обновить данные и опубликовать
```

Токен берётся **только** из переменной окружения `GH_TOKEN` (или `GITHUB_TOKEN`). Как выпустить токен и безопасно настроить публикацию — см. **[SECURITY.md](SECURITY.md)**.

## Быстрый старт (2 минуты)

```bat
:: 1) собрать модели и страницы всех лиг → dist/
python -m app.cli build-site

:: 2) открыть локально
start dist\index.html
```

Варианты деплоя и автообновление — см. **[docs/deploy-options.md](docs/deploy-options.md)** (основной путь — GitHub Pages, также есть локальная сеть, Netlify, VPS+Docker). Архитектура модулей — **[docs/architecture.md](docs/architecture.md)**.

---

## Что внутри

### Дашборд (6 вкладок)
- **Обзор** — сводка, последние матчи, рейтинг Elo, таблица.
- **Матчи** — все матчи с фильтрами; клик → карточка со статистикой и прогнозом.
- **Команды** — Elo, атака/защита, форма, тренды, дом/гости, сезоны, H2H.
- **Прогноз** — любые две команды: 1X2, ожидаемые голы, тоталы, обе забьют, вероятные счета.
- **Мои ставки** — журнал, hit-rate, ROI, калибровка, сравнение с моделью.
- **Методология** — как считаем + честные метрики качества.

Сверху — **переключатель лиг** (ЛЧ, АПЛ, Ла Лига и т.д.).

### Лиги
Реестр: `data/leagues.json`. Предустановлены: ЛЧ, АПЛ, Ла Лига, Серия А, Бундеслига, Лига 1.
Матчи лиги: `data/leagues/<slug>/matches.csv`, модель: `build/leagues/<slug>/model.json`, страница: `dist/<slug>.html`.

```bat
python -m app.cli leagues                                             :: что есть в проекте
python -m app.cli sync --league epl --days 7                          :: докачать матчи АПЛ
python -m app.cli sync --league epl --from 2025-08-01 --to 2026-06-01 :: история
python -m app.cli sync --all --days 3 --build                         :: все лиги + пересборка
```

### Автообновление
```bat
python scripts/auto_update.py --interval 1800 --days 3                :: каждые 30 мин
python scripts/auto_update.py --once --days 3                         :: один прогон (cron/Планировщик)
python scripts/auto_update.py --once --days 3 --publish               :: прогон + публикация в gh-pages
```
Скрипт докачивает матчи из ESPN, пересобирает модели и страницы в `dist/`, пишет лог в `logs/auto_update.log`.

---

## CLI

| Команда | Что делает |
|---|---|
| `python -m app.cli build-site` | собрать все лиги в `dist/` |
| `python -m app.cli build --league ucl` | обучить модель лиги (с кросс-валидацией) |
| `python -m app.cli sync --league X --days N [--build]` | докачать матчи из ESPN |
| `python -m app.cli serve --host 0.0.0.0 --port 8765 --token SECRET` | сервер: страницы всех лиг + форма ставок |
| `python -m app.cli predict "Real Madrid" "Bayern Munich"` | прогноз на матч |
| `python -m app.cli stats "Arsenal"` | профиль команды |
| `python -m app.cli compare A B` / `h2h A B` | сравнение / личные встречи |
| `python -m app.cli matches --team X --limit 10` | список матчей |
| `python -m app.cli table --season 2025/26` | таблицы сезона |
| `python -m app.cli ratings --top 20` | рейтинги Elo + атака/защита |
| `python -m app.cli bet add ...` / `bet list` / `level` | журнал ставок и оценка уровня |
| `python -m app.cli match ... --rebuild` | добавить матч вручную |

Все команды понимают `--league <slug>` (по умолчанию — лига из `data/leagues.json` → `default`).

> **Безопасность:** при запуске `serve` на `0.0.0.0` (локальная сеть или VPS) задавай `--token` или переменную окружения `BET_TOKEN`, иначе добавлять ставки через `POST /api/bet` сможет любой пользователь с доступом к порту. Подробнее: [SECURITY.md](SECURITY.md).

---

## Журнал ставок

```bat
python -m app.cli bet add --league ucl --date 2026-12-09 --home "Arsenal" --away "Real Madrid" ^
  --market 1X2 --selection A --odds 2.10 --stake 500 --prob 0.45
python -m app.cli level
```

Рынки: `1X2` (H/D/A), `OU15/OU25/OU35` (over/under), `BTTS` (yes/no), `CS` (2:1).
Если указана `--prob`, система считает **калибровку** твоих вероятностей и сравнивает с моделью (Brier/LogLoss) — это и есть оценка твоего уровня.

---

## Модель

1. **Elo** — рейтинг обновляется после каждого матча (`R' = R + K·(S − E)`), K зависит от стадии, домашнее преимущество +45, между сезонами — регрессия к среднему.
2. **Dixon–Coles** — атака/защита, домашнее преимущество, затухание по времени, L2-регуляризация, поправка на низкие счета.
3. **Вероятности** — смесь Dixon–Coles (75%) и Elo (25%); вес выбирается кросс-валидацией.
4. **Счета** — матрица вероятностей всех счетов → 1X2, тоталы, обе забьют, двойной шанс, точный счёт.

Честная проверка (ЛЧ, обучение на прошлых сезонах, оценка на следующем, n=986):

| Модель | LogLoss | RPS | Точность |
|---|---|---|---|
| **Смесь DC+Elo** | **0.955** | **0.207** | **56.3%** |
| Только DC | 0.961 | 0.209 | 56.0% |
| Случайно (1/3) | 1.099 | 0.247 | 47.9% |

---

## Структура

```
data/
  leagues.json              реестр лиг
  aliases.json              сопоставление названий команд (ESPN → база)
  leagues/
    ucl/matches.csv         матчи лиги (26 колонок)
    ucl/seasons/*.csv       история по сезонам (ЛЧ)
app/
  data.py                   загрузка данных
  leagues.py                реестр лиг и пути
  elo.py                    Elo
  dc.py                     Dixon–Coles
  model.py                  матрица счетов, рынки, смесь, метрики
  stats.py                  профили, форма, тренды, таблицы, H2H
  bets.py                   журнал ставок и оценка уровня
  report.py                 сборка payload и генератор HTML
  templates/dashboard.html  HTML-шаблон дашборда
  static/dashboard.{css,js} стили и клиентская логика дашборда
  sync.py                   синхронизация из ESPN (retry + валидация)
  server.py                 сервер (все лиги + форма ставок с X-Auth-Token)
  cli.py                    командный интерфейс
scripts/
  auto_update.py            автообновление по расписанию
  publish_pages.py          публикация dist/ в ветку gh-pages
  verify_dashboard.py       сверка JS-математики с Python и DOM-идентификаторов
  dom_test.js / check_js.js проверки дашборда в Node.js
docs/
  architecture.md           архитектура модулей и потоки данных
  deploy-options.md         варианты деплоя (GitHub Pages, LAN, Docker, Netlify)
  data-quality.md           отчёт о качестве данных ЛЧ
deploy/
  README.md                 указатель на конфиги деплоя
  docker/                   Dockerfile, docker-compose, Caddyfile
  static/                   netlify.toml, vercel.json, GitHub Actions
  systemd/                  юниты для VPS
  windows/                  .bat для локального запуска и обновления
build/leagues/<slug>/model.json   обученные модели
dist/                       готовый сайт (index.html + <slug>.html)
bets.csv                    журнал ставок
pyproject.toml              метаданные проекта, настройки pytest и ruff
SECURITY.md                 управление токенами и защита сервера
tests/
  test_suite.py             pytest-набор тестов
  test_app.py               smoke-скрипт (97 проверок)
```

---

## Данные

- ЛЧ: 1105 матчей 2019/20–2026/27 (результаты, счёт по таймам, стадион, владение, удары, угловые, фолы, карточки).
- Источники: UEFA match API (ЛЧ), ESPN API (статистика и синхронизация). xG в источниках нет — его роль косвенно играют удары.
- Отчёт о качестве данных: [docs/data-quality.md](docs/data-quality.md); данные лиг: `data/leagues/<slug>/matches.csv`.

---

## Тесты и линтер

```bat
pytest -q
ruff check .
python tests\test_app.py
```

## Ограничения и дисклеймер

- xG отсутствует (FBref/Understat недоступны) — используются удары/удары в створ.
- Коэффициентов букмекеров в данных нет: вероятности — ориентир, а не «перевес».
- Команды с малым числом матчей сглажены регуляризацией, но менее надёжны.
- 18+. Сервис носит информационно-аналитический характер. Ставки связаны с риском потери денег. Никакая модель не гарантирует выигрыш.
