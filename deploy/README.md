# Деплой и обновление: как сделать ссылку для друзей

> **Проект уже задеплоен:** https://jrslninhoperiera.github.io/football-analytics/
> (GitHub Pages, ветка gh-pages; репозиторий https://github.com/jrslninhoperiera/football-analytics).
> Обновление сайта: python scripts/publish_pages.py — собирает dist/ и пушит в gh-pages.


Здесь несколько вариантов — от «показать друзьям за 5 минут» до «постоянный сайт 24/7 с автообновлением».
Выбери свой уровень. Подробные шаги — в каждом разделе.

| Вариант | Время | Ссылка | Автообновление | Цена |
|---|---|---|---|---|
| A. Локальная сеть | 5 мин | `http://192.168.x.x:8765` (только своя Wi-Fi) | да (если запущен updater) | 0 |
| B. Статика (Netlify Drop) | 10–15 мин | `https://xxx.netlify.app` (весь интернет) | вручную или через GitHub Actions | 0 |
| C. VPS + Docker | 30–40 мин | `http://IP:8765` или `https://домен` | да, 24/7 | ~$5–10/мес |
| D. GitHub Pages | 20–30 мин | `https://username.github.io/repo/` | да, по расписанию | 0 |

Важно:
- **Вся статистика и прогнозы работают в любом варианте** (они «запекаются» в HTML).
- **Форма добавления ставок** (и авто-расчёт по API) работает только у вариантов **A и C** (нужен Python-сервер).
- В вариантах **B и D** журнал ставок показывается на момент сборки; чтобы увидеть новые ставки — пересобери `python -m app.cli build-site` и обнови файлы на хостинге.

---

## A. Локальная сеть (быстро, для друзей рядом)

Подходит: друзья в той же Wi-Fi/квартире/офисе. Ничего не покупаешь.

1. Дважды кликни `deploy/windows/start_lan.bat`.
2. В окне сервера появится строка вида `Для друзей в локальной сети: http://192.168.1.104:8765` — это и есть ссылка.
3. Друзья открывают её с телефонов в той же сети.

Автообновление (по желанию): запусти `deploy/windows/update_loop.bat` — каждые 30 минут докачивает матчи и пересобирает страницы.

Минусы: ссылка живёт, пока компьютер включён и запущен сервер; сети должны совпадать.
Плюсы: форма ставок работает, обновление мгновенное.

---

## B. Статика: Netlify Drop (ссылка для всех, без сервера)

Подходит: нужна постоянная публичная ссылка, друзья открывают с любого устройства.

1. Собери сайт локально:
   ```bat
   python -m app.cli build-site
   ```
   Появится папка `dist/` (index.html + страницы лиг).
2. Открой https://app.netlify.com/drop и **перетащи туда папку `dist`** (целиком).
3. Через ~20 секунд получишь ссылку вида `https://random-name.netlify.app` — отправляй друзьям.

Обновление:
- вручную: повторить `build-site` и перетащить папку снова (или зарегистрироваться в Netlify и включить перетаскивание как «deploy»);
- автоматически: залей проект в GitHub и используй файл `deploy/static/.github/workflows/pages.yml` (см. вариант D) — там автообновление по расписанию.

Другие статические хостинги так же: Cloudflare Pages, Vercel, GitHub Pages — нужна только папка `dist`.

---

## C. VPS + Docker (24/7, ссылка навсегда, автообновление)

Подходит: постоянный сайт с формой ставок и автообновлением. Нужен VPS (~$5–10/мес, подойдёт любой: Hetzner, Timeweb, Reg.ru, Beget).

1. Арендуй VPS с Ubuntu 22.04+.
2. Подключись по SSH и поставь Docker:
   ```bash
   curl -fsSL https://get.docker.com | sh
   ```
3. Скопируй проект на сервер (scp/git) в `/opt/football`.
4. Запусти:
   ```bash
   cd /opt/football
   docker compose -f deploy/docker/docker-compose.yml up -d --build
   ```
5. Сайт доступен по `http://IP_СЕРВЕРА:8765`. Открывай фаервол:
   ```bash
   # ufw (если включён)
   ufw allow 8765/tcp
   ```
6. Автообновление уже включено: контейнер `updater` каждые 30 минут докачивает матчи и пересобирает страницы.

### HTTPS и красивый домен (опционально)
1. Купи домен и сделай A-запись на IP сервера.
2. Создай `deploy/docker/.env`:
   ```
   DOMAIN=твой-домен.ру
   ```
3. Перезапусти с профилем https:
   ```bash
   docker compose -f deploy/docker/docker-compose.yml --profile https up -d
   ```
   Caddy сам получит HTTPS-сертификат. Сайт будет на `https://твой-домен.ру`.

Проверка: `docker compose -f deploy/docker/docker-compose.yml logs -f updater` — видно, как проходят обновления.

---

## D. GitHub Pages (бесплатно, 24/7, автообновление)

Подходит: проект уже в GitHub (или не страшно залить).

1. Создай репозиторий и залей проект:
   ```bash
   git init
   git add .
   git commit -m "init"
   git branch -M main
   git remote add origin https://github.com/USERNAME/REPO.git
   git push -u origin main
   ```
   (если git не установлен — поставь Git for Windows)
2. Скопируй `deploy/static/.github/workflows/pages.yml` в `.github/workflows/pages.yml` в корне репозитория.
3. В GitHub: Settings → Pages → Source: **GitHub Actions**.
4. Запушь изменения — workflow соберёт сайт и задеплоит.
   Ссылка будет в Actions → deploy → `page_url` (вида `https://USERNAME.github.io/REPO/`).

Автообновление: workflow запускается каждые 6 часов (`cron`), докачивает матчи, пересобирает сайт, коммитит обновлённые данные и деплоит.

Ограничение: форма добавления ставок не работает (нет Python-сервера); журнал ставок — снимок на момент сборки.

---

## Как добавить новую лигу (для теста)

1. Открой `data/leagues.json` и добавь запись:
   ```json
   {
     "slug": "seriea",
     "name": "Серия А",
     "short": "Серия А",
     "espn": "ita.1",
     "stage": "league",
     "csv": "data/leagues/seriea/matches.csv"
   }
   ```
   Уже предустановлены: `ucl` (Лига чемпионов), `epl` (АПЛ), `laliga`, `seriea`, `bundesliga`, `ligue1`.
2. Докачай историю и текущие матчи (пример за сезон):
   ```bat
   python -m app.cli sync --league seriea --from 2025-08-01 --to 2026-06-01
   ```
   Быстрая проверка: `--days 7` (только последняя неделя).
3. Собери модели и страницы:
   ```bat
   python -m app.cli build-site
   ```
   Появится `dist/seriea.html`, лига попадёт в переключатель на сайте.

Полезные команды:
```bat
python -m app.cli leagues                      :: список лиг и сколько матчей
python -m app.cli sync --all --days 3          :: докачать все лиги
python -m app.cli sync --league epl --days 30  :: докачать АПЛ за месяц
python -m app.cli sync --league epl --from 2025-08-01 --to 2026-06-01 --dry-run
python -m app.cli build --league epl           :: переобучить одну лигу (с кросс-валидацией)
python -m app.cli serve --host 0.0.0.0 --port 8765
```

ESPN-коды лиг (поле `espn`): `uefa.champions` (ЛЧ), `uefa.europa` (Лига Европы), `uefa.europa.conf` (Конференция), `eng.1` (АПЛ), `esp.1` (Ла Лига), `ita.1` (Серия А), `ger.1` (Бундеслига), `fra.1` (Лига 1) и другие — смотри на сайте ESPN под названием лиги.

Если названия команд из ESPN не совпадают с базой — добавь соответствие в `data/aliases.json`:
```json
{ "Bayern München": "Bayern Munich" }
```

---

## Автообновление на Windows без сервера

Можно поставить обновление в Планировщик задач:
1. Win+R → `taskschd.msc` → «Создать задачу».
2. Триггер: «При входе в систему» + повтор каждые 30 минут.
3. Действие: запустить `deploy\windows\update_once.bat`.
4. Если сайт статический — после обновления нужно перетащить `dist/` на хостинг (либо использовать вариант C/D, где это автоматически).

---

## Быстрая шпаргалка

```bat
:: собрать всё: модели + страницы в dist/
python -m app.cli build-site

:: посмотреть, что получилось локально
start dist\index.html

:: запустить сайт для друзей в сети
deploy\windows\start_lan.bat

:: обновить данные и пересобрать
python -m app.cli sync --all --days 3 --build
```
