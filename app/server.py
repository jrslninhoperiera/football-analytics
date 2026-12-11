"""Локальный сервер: все лиги, страницы и форма добавления ставок.

Запуск:  python -m app.cli serve --port 8765 [--host 0.0.0.0]
Открыть: http://127.0.0.1:8765
"""
from __future__ import annotations

import json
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

_LOCK = threading.Lock()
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
        model, elo, df = self._ctx(slug)
        with _LOCK:
            out = report_mod.build_dashboard(
                df, model, elo, path=leagues_mod.dashboard_path(slug),
                league=league, leagues=self.leagues)
            with open(out, "rb") as f:
                self.pages[slug] = f.read()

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
            except Exception as exc:  # noqa: BLE001
                print(f"[server] не удалось собрать {slug}: {exc}", flush=True)
        if self.default in self.pages:
            self.pages[""] = self.pages[self.default]
        return built

    def page(self, slug: str | None) -> bytes | None:
        if slug in (None, "", "index"):
            return self.pages.get("")
        return self.pages.get(slug)

    def add_bet(self, payload: dict) -> dict:
        slug = payload.get("league") or self.default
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


class Handler(BaseHTTPRequestHandler):
    server_version = "FootballAnalytics/2.0"

    def log_message(self, fmt, *args):
        print("[server] " + fmt % args, flush=True)

    def _send(self, code: int, body: bytes, ctype: str = "application/json; charset=utf-8") -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/health":
            self._send(200, json.dumps({"ok": True, "leagues": list(STATE.pages.keys())}).encode("utf-8"))
            return
        if path == "/api/leagues":
            data = [{"slug": lg["slug"], "name": lg["name"], "short": lg["short"],
                     "has_page": lg["slug"] in STATE.pages} for lg in STATE.leagues]
            self._send(200, json.dumps({"leagues": data}, ensure_ascii=False).encode("utf-8"))
            return
        if path in ("/", "/index.html"):
            body = STATE.page(None)
            if body is None:
                self._send(503, "<h1>Страницы ещё не собраны</h1><p>Выполни: python -m app.cli build-site</p>".encode("utf-8"),
                           "text/html; charset=utf-8")
            else:
                self._send(200, body, "text/html; charset=utf-8")
            return
        m = _SLUG_RE.match(path)
        if m:
            body = STATE.page(m.group(1))
            if body is None:
                self._send(404, f"<h1>Лига «{m.group(1)}» не найдена</h1>".encode("utf-8"),
                           "text/html; charset=utf-8")
            else:
                self._send(200, body, "text/html; charset=utf-8")
            return
        self._send(404, json.dumps({"ok": False, "error": "not found"}).encode("utf-8"))

    def do_POST(self):
        path = urlparse(self.path).path
        if path != "/api/bet":
            self._send(404, json.dumps({"ok": False, "error": "not found"}).encode("utf-8"))
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            payload = json.loads(raw.decode("utf-8"))
            rec = STATE.add_bet(payload)
            self._send(200, json.dumps({
                "ok": True,
                "message": f"#{rec['id']} {rec['home_team']} — {rec['away_team']} ({rec['status']})",
                "bet": rec,
            }, ensure_ascii=False).encode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            self._send(400, json.dumps({"ok": False, "error": str(exc)}, ensure_ascii=False).encode("utf-8"))


def serve(port: int = 8765, host: str = "127.0.0.1") -> None:
    global STATE
    print("Загружаю лиги и собираю страницы...", flush=True)
    STATE = _State()
    print(f"Готово. Страницы: {', '.join(k for k in STATE.pages if k) or 'нет'}", flush=True)
    if host == "0.0.0.0":
        import socket
        try:
            ip = socket.gethostbyname(socket.gethostname())
        except OSError:
            ip = "IP-адрес"
        print(f"Для друзей в локальной сети: http://{ip}:{port}", flush=True)
    httpd = ThreadingHTTPServer((host, port), Handler)
    print(f"Локально: http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}")
    print("Ctrl+C — остановить.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nОстановлено.")
    finally:
        httpd.server_close()
