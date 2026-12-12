"""Локальный сервер: все лиги, страницы и форма добавления ставок.

Запуск:  python -m app.cli serve --port 8765 [--host 0.0.0.0] [--token СЕКРЕТ]
Открыть: http://127.0.0.1:8765

Защита записи: если задан токен (флаг --token или переменная окружения BET_TOKEN),
POST /api/bet принимается только с заголовком ``X-Auth-Token: <токен>``.
"""
from __future__ import annotations

import hmac
import json
import logging
import os
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from . import bets as bets_mod
from . import data as data_mod
from . import leagues as leagues_mod
from . import model as model_mod
from . import report as report_mod

log = logging.getLogger(__name__)

MAX_BODY_BYTES = 64 * 1024
TOKEN_HEADER = "X-Auth-Token"
REQUIRED_BET_FIELDS = ("date", "home", "away", "market", "selection", "odds", "stake")

_LOCK = threading.RLock()
_SLUG_RE = re.compile(r"^/([a-z0-9_-]+)(?:\.html)?$")


class _State:
    def __init__(self):
        self.leagues = leagues_mod.list_leagues()
        self.default = leagues_mod.default_slug()
        self.pages: dict[str, bytes] = {}
        self._cache: dict[str, tuple[dict, dict, object]] = {}
        self.build_all()

    def _ctx(self, slug: str):
        """(model, elo_ratings, df) для лиги, с кэшем."""
        with _LOCK:
            if slug in self._cache:
                return self._cache[slug]
            path = leagues_mod.model_path(slug)
            if not os.path.exists(path):
                raise KeyError(f"Модель лиги «{slug}» не обучена")
            payload = model_mod.load_model(path)
            df = data_mod.load_league(slug)
            ctx = (payload["model"], payload["elo"]["ratings"], df)
            self._cache[slug] = ctx
            return ctx

    def _build_page(self, slug: str) -> None:
        league = leagues_mod.get_league(slug) or {"slug": slug, "name": slug, "short": slug}
        with _LOCK:
            model, elo, df = self._ctx(slug)
            out = report_mod.build_dashboard(
                df, model, elo, path=leagues_mod.dashboard_path(slug),
                league=league, leagues=self.leagues)
            with open(out, "rb") as f:
                self.pages[slug] = f.read()
            if slug == self.default:
                self.pages[""] = self.pages[slug]

    def build_all(self) -> list[str]:
        built = []
        for lg in self.leagues:
            slug = lg["slug"]
            if not os.path.exists(leagues_mod.matches_path(slug)):
                continue
            if not os.path.exists(leagues_mod.model_path(slug)):
                continue
            try:
                self._build_page(slug)
                built.append(slug)
            except Exception:
                log.exception("не удалось собрать страницу лиги %s", slug)
        return built

    def page(self, slug: str | None) -> bytes | None:
        if slug in (None, "", "index"):
            return self.pages.get("")
        return self.pages.get(slug)

    def add_bet(self, payload: dict) -> dict:
        slug = payload.get("league") or self.default
        with _LOCK:
            model, elo, df = self._ctx(slug)
            rec = bets_mod.add_bet(
                df, model, elo, league=slug,
                match_date=payload["date"], home=payload["home"], away=payload["away"],
                market=payload["market"], selection=payload["selection"],
                odds=float(payload["odds"]), stake=float(payload["stake"]),
                prob=payload.get("prob"), note=payload.get("note", ""),
                neutral=payload.get("neutral"),
            )
            self._cache.pop(slug, None)
            self._build_page(slug)
        return rec


STATE: _State | None = None
TOKEN: str | None = None


def _validate_bet_payload(payload) -> dict:
    """Проверяет форму запроса; ValueError с понятным текстом при ошибке."""
    if not isinstance(payload, dict):
        raise ValueError("Тело запроса должно быть JSON-объектом")
    missing = [k for k in REQUIRED_BET_FIELDS if payload.get(k) in (None, "")]
    if missing:
        raise ValueError(f"Не заполнены поля: {', '.join(missing)}")
    for key in ("odds", "stake"):
        try:
            float(payload[key])
        except (TypeError, ValueError):
            raise ValueError(f"Поле «{key}» должно быть числом") from None
    prob = payload.get("prob")
    if prob is not None:
        try:
            payload["prob"] = float(prob)
        except (TypeError, ValueError):
            raise ValueError("Поле «prob» должно быть числом от 0 до 1") from None
    return payload


class Handler(BaseHTTPRequestHandler):
    server_version = "FootballAnalytics/2.0"

    def log_message(self, fmt, *args):
        log.info("%s %s", self.address_string(), fmt % args)

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, code: int, obj: dict) -> None:
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _html(self, code: int, text: str) -> None:
        self._send(code, text.encode("utf-8"), "text/html; charset=utf-8")

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            self._json(200, {"ok": True, "leagues": list(STATE.pages.keys()),
                             "auth_required": bool(TOKEN)})
            return
        if path == "/api/leagues":
            data = [{"slug": lg["slug"], "name": lg["name"], "short": lg["short"],
                     "has_page": lg["slug"] in STATE.pages} for lg in STATE.leagues]
            self._json(200, {"leagues": data})
            return
        if path in ("/", "/index.html"):
            body = STATE.page(None)
            if body is None:
                self._html(503, "<h1>Страницы ещё не собраны</h1><p>Выполни: python -m app.cli build-site</p>")
            else:
                self._send(200, body, "text/html; charset=utf-8")
            return
        m = _SLUG_RE.match(path)
        if m:
            body = STATE.page(m.group(1))
            if body is None:
                self._html(404, f"<h1>Лига «{m.group(1)}» не найдена</h1>")
            else:
                self._send(200, body, "text/html; charset=utf-8")
            return
        self._json(404, {"ok": False, "error": "not found"})

    def _authorized(self) -> bool:
        if not TOKEN:
            return True
        given = self.headers.get(TOKEN_HEADER, "")
        return hmac.compare_digest(given.encode("utf-8"), TOKEN.encode("utf-8"))

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/bet":
            self._json(404, {"ok": False, "error": "not found"})
            return
        if not self._authorized():
            log.warning("POST /api/bet без верного токена от %s", self.address_string())
            self._json(401, {"ok": False, "error": "Нужен токен доступа (заголовок X-Auth-Token)",
                             "auth_required": True})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json(400, {"ok": False, "error": "Некорректный Content-Length"})
            return
        if length < 0 or length > MAX_BODY_BYTES:
            self.close_connection = True
            self._json(413, {"ok": False, "error": f"Слишком большой запрос (лимит {MAX_BODY_BYTES // 1024} КБ)"})
            return
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = _validate_bet_payload(json.loads(raw.decode("utf-8")))
            rec = STATE.add_bet(payload)
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json(400, {"ok": False, "error": "Тело запроса — не JSON"})
            return
        except ValueError as exc:
            # Ошибки валидации формируются приложением (понятный текст без внутренних деталей).
            log.info("ставка отклонена: %s", exc)
            self._json(400, {"ok": False, "error": str(exc)})
            return
        except Exception:
            log.exception("ошибка при добавлении ставки")
            self._json(500, {"ok": False, "error": "Внутренняя ошибка сервера — подробности в логе"})
            return
        self._json(200, {
            "ok": True,
            "message": f"#{rec['id']} {rec['home_team']} — {rec['away_team']} ({rec['status']})",
            "bet": bets_mod.json_safe(rec),
        })


def make_server(state, host: str = "127.0.0.1", port: int = 8765,
                token: str | None = None) -> ThreadingHTTPServer:
    """Создаёт HTTP-сервер с заданным состоянием (удобно для тестов)."""
    global STATE, TOKEN
    STATE = state
    TOKEN = token or None
    return ThreadingHTTPServer((host, port), Handler)


def serve(port: int = 8765, host: str = "127.0.0.1", token: str | None = None) -> None:
    token = token or os.environ.get("BET_TOKEN") or None
    print("Загружаю лиги и собираю страницы...", flush=True)
    state = _State()
    print(f"Готово. Страницы: {', '.join(k for k in state.pages if k) or 'нет'}", flush=True)
    httpd = make_server(state, host, port, token)
    if token:
        print("Запись ставок защищена токеном (заголовок X-Auth-Token).", flush=True)
    else:
        print("ВНИМАНИЕ: токен не задан — добавлять ставки может любой, кто откроет страницу. "
              "Задай --token или переменную BET_TOKEN.", flush=True)
    if host == "0.0.0.0":
        import socket
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip = "IP-адрес"
        print(f"Для друзей в локальной сети: http://{ip}:{port}", flush=True)
    print(f"Локально: http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}")
    print("Ctrl+C — остановить.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        httpd.server_close()
