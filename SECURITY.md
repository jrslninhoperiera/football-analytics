# Безопасность и управление токенами

## 1. Отзыв скомпрометированного токена GitHub

Если в папке проекта ранее лежал файл `.gh_token.tmp` или токен попадал в логи/чат, его нужно отозвать:

1. Открой GitHub → **Settings** → **Applications** → **Authorized OAuth Apps** → **GitHub CLI** → **Revoke** (если токен был выпущен через `gh auth`).
2. Если использовался Personal Access Token: **Settings** → **Developer settings** → **Personal access tokens** → удали старый токен (**Delete** / **Revoke**).

## 2. Выпуск нового токена для публикации GitHub Pages

Скрипт `scripts/publish_pages.py` пушит собранный сайт `dist/` в ветку `gh-pages`. Для этого достаточно токена с правами на запись в репозиторий:

- **Fine-grained token (рекомендуется):**
  1. GitHub → **Settings** → **Developer settings** → **Personal access tokens** → **Fine-grained tokens** → **Generate new token**.
  2. Выбери только репозиторий `football-analytics`.
  3. Права (**Repository permissions**): **Contents → Read and write**.
- **Classic token:** scope `repo`.

> **Важно:** никогда не сохраняй токен в файлах внутри репозитория и не передавай его в URL вида `https://token@github.com/...`.

## 3. Передача токена через переменную окружения

Скрипты `scripts/publish_pages.py` и `scripts/auto_update.py` читают токен **только** из `GH_TOKEN` (или `GITHUB_TOKEN`):

**PowerShell (только текущая сессия):**
```powershell
$env:GH_TOKEN = "github_pat_..."
python scripts\publish_pages.py
```

**Windows CMD:**
```bat
set GH_TOKEN=github_pat_...
python scripts\publish_pages.py
```

**Linux / macOS (bash/zsh):**
```bash
export GH_TOKEN="github_pat_..."
python scripts/publish_pages.py
```

## 4. Защита локального сервера (`app.cli serve`)

При запуске сервера в локальной сети (`--host 0.0.0.0`) или на VPS **обязательно** задавай токен защиты для `POST /api/bet`, иначе добавлять ставки сможет любой пользователь с доступом к порту:

```powershell
$env:BET_TOKEN = "длинный-случайный-секрет"
python -m app.cli serve --host 0.0.0.0 --port 8765
```

Или флагом:
```powershell
python -m app.cli serve --host 0.0.0.0 --port 8765 --token "длинный-случайный-секрет"
```

В браузере открой вкладку **«Мои ставки»** и введи этот токен в поле «Токен доступа» (сохраняется в `localStorage` браузера и отправляется в заголовке `X-Auth-Token`).

Ограничения сервера:
- Максимальный размер тела `POST /api/bet` — 64 КБ (при превышении возвращается `413`).
- Внутренние исключения пишутся в лог сервера и не раскрываются клиенту.
