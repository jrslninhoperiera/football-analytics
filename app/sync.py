"""Синхронизация матчей из открытого API ESPN (без ключей и оплаты).

ESPN soccer API:
    scoreboard: https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/scoreboard?dates=YYYYMMDD
    summary:    https://site.api.espn.com/apis/site/v2/sports/soccer/{slug}/summary?event={id}

Из матча берём: дату, счёт, счёт по таймам, стадион, нейтральное поле,
владение, удары, удары в створ, угловые, фолы, жёлтые/красные карточки.
"""
from __future__ import annotations

import json
import logging
import os
import random
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta

import pandas as pd

from . import leagues as leagues_mod

log = logging.getLogger(__name__)

ESPN_BASE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) UCLAnalytics/1.0"
REQUEST_PAUSE = 0.25
RETRY_ATTEMPTS = 3
RETRY_BASE_DELAY = 1.0
MAX_REQUESTS_DEFAULT = 500

STAT_MAP = {
    "possessionPct": "possession",
    "totalShots": "shots",
    "shotsOnTarget": "shots_on_target",
    "wonCorners": "corners",
    "foulsCommitted": "fouls",
    "yellowCards": "yellow",
    "redCards": "red",
}


def _get_json(url: str, timeout: int = 25, retries: int = RETRY_ATTEMPTS) -> dict:
    """GET JSON с повторными попытками (экспоненциальный backoff 1/2/4 c + jitter)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (400, 401, 403, 404):
                raise
            last_exc = exc
            log.warning("HTTP %s от ESPN (%s), попытка %d/%d", exc.code, url, attempt + 1, retries)
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_exc = exc
            log.warning("Сетевая ошибка ESPN (%s): %s, попытка %d/%d", url, exc, attempt + 1, retries)
        if attempt + 1 < retries:
            delay = RETRY_BASE_DELAY * (2 ** attempt) + random.uniform(0.0, 0.3)
            time.sleep(delay)
    assert last_exc is not None
    raise last_exc


def fetch_day(espn_slug: str, day: str) -> list[dict]:
    """Все события ESPN за конкретный день (YYYY-MM-DD)."""
    compact = day.replace("-", "")
    url = f"{ESPN_BASE}/{espn_slug}/scoreboard?dates={compact}&limit=100"
    try:
        payload = _get_json(url)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return []
        raise
    return payload.get("events", [])


def fetch_summary(espn_slug: str, event_id: str) -> dict:
    url = f"{ESPN_BASE}/{espn_slug}/summary?event={event_id}"
    try:
        return _get_json(url)
    except Exception as exc:
        log.warning("Не удалось загрузить summary ESPN (%s/%s): %s", espn_slug, event_id, exc)
        return {}


def season_from_date(d: date) -> str:
    if d.month >= 8:
        return f"{d.year}/{str(d.year + 1)[2:]}"
    return f"{d.year - 1}/{str(d.year)[2:]}"


def _int_or_none(value) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _float_or_none(value) -> float | None:
    try:
        if value is None or value == "":
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_event(espn_slug: str, event: dict, summary: dict, aliases: dict,
                 stage: str, known: list[str] | None = None) -> dict | None:
    comp = (event.get("competitions") or [{}])[0]
    competitors = comp.get("competitors") or []
    home = away = None
    for c in competitors:
        if c.get("homeAway") == "home":
            home = c
        elif c.get("homeAway") == "away":
            away = c
    if home is None or away is None:
        return None

    status = event.get("status", {}).get("type", {})
    if not status.get("completed"):
        return None

    gh, ga = _int_or_none(home.get("score")), _int_or_none(away.get("score"))
    if gh is None or ga is None:
        return None

    raw_date = (event.get("date") or "")[:10]
    try:
        match_date = datetime.strptime(raw_date, "%Y-%m-%d").date()
    except ValueError:
        return None

    known = known or []
    home_name = leagues_mod.canonical_name(home.get("team", {}).get("displayName", ""), known, aliases)
    away_name = leagues_mod.canonical_name(away.get("team", {}).get("displayName", ""), known, aliases)

    header = (summary.get("header") or {}).get("competitions") or [{}]
    hcomp = header[0]
    neutral = bool(hcomp.get("neutralSite"))
    lines = {}
    for c in hcomp.get("competitors") or []:
        lines[c.get("homeAway")] = c.get("linescores") or []
    ht_h = _int_or_none(lines.get("home", [{}])[0].get("displayValue")) if lines.get("home") else None
    ht_a = _int_or_none(lines.get("away", [{}])[0].get("displayValue")) if lines.get("away") else None

    venue = ((summary.get("gameInfo") or {}).get("venue") or {}).get("fullName")
    if neutral or not venue:
        venue = "neutral" if neutral else (venue or "")

    stats = {"home": {}, "away": {}}
    for team_block in (summary.get("boxscore") or {}).get("teams", []):
        side = team_block.get("homeAway")
        if side not in ("home", "away"):
            continue
        for stat in team_block.get("statistics", []):
            key = STAT_MAP.get(stat.get("name"))
            if key:
                stats[side][key] = stat.get("displayValue")

    row = {c: "" for c in leagues_mod.MATCH_COLUMNS}
    row.update({
        "season": season_from_date(match_date),
        "date": match_date.strftime("%Y-%m-%d"),
        "stage": stage,
        "home_team": home_name,
        "away_team": away_name,
        "score_home": gh,
        "score_away": ga,
        "ht_score_home": "" if ht_h is None else ht_h,
        "ht_score_away": "" if ht_a is None else ht_a,
        "venue": venue,
        "possession_home": _float_or_none(stats["home"].get("possession")),
        "possession_away": _float_or_none(stats["away"].get("possession")),
        "shots_home": _int_or_none(stats["home"].get("shots")),
        "shots_away": _int_or_none(stats["away"].get("shots")),
        "shots_on_target_home": _int_or_none(stats["home"].get("shots_on_target")),
        "shots_on_target_away": _int_or_none(stats["away"].get("shots_on_target")),
        "corners_home": _int_or_none(stats["home"].get("corners")),
        "corners_away": _int_or_none(stats["away"].get("corners")),
        "fouls_home": _int_or_none(stats["home"].get("fouls")),
        "fouls_away": _int_or_none(stats["away"].get("fouls")),
        "yellow_cards_home": _int_or_none(stats["home"].get("yellow")),
        "yellow_cards_away": _int_or_none(stats["away"].get("yellow")),
        "red_cards_home": _int_or_none(stats["home"].get("red")),
        "red_cards_away": _int_or_none(stats["away"].get("red")),
    })
    return row


def validate_matches(df: pd.DataFrame, known_teams: set[str] | None = None) -> list[str]:
    """Проверяет качество данных после синхронизации: дубли, ht<=ft, sot<=shots, новые команды."""
    warnings: list[str] = []
    if df.empty:
        return warnings

    seen: set[tuple[str, str, str]] = set()
    dup_count = 0
    ht_bad = 0
    sot_bad = 0
    new_teams: set[str] = set()

    for r in df.itertuples(index=False):
        d = str(getattr(r, "date", ""))[:10]
        h = str(getattr(r, "home_team", ""))
        a = str(getattr(r, "away_team", ""))
        key = leagues_mod.dedupe_key(d, h, a)
        if key in seen:
            dup_count += 1
        seen.add(key)

        if known_teams is not None:
            for t in (h, a):
                if t and t not in known_teams:
                    new_teams.add(t)

        sh = _int_or_none(getattr(r, "score_home", None))
        sa = _int_or_none(getattr(r, "score_away", None))
        hth = _int_or_none(getattr(r, "ht_score_home", None))
        hta = _int_or_none(getattr(r, "ht_score_away", None))
        if (sh is not None and hth is not None and hth > sh) or (sa is not None and hta is not None and hta > sa):
            ht_bad += 1

        shots_h = _int_or_none(getattr(r, "shots_home", None))
        sot_h = _int_or_none(getattr(r, "shots_on_target_home", None))
        shots_a = _int_or_none(getattr(r, "shots_away", None))
        sot_a = _int_or_none(getattr(r, "shots_on_target_away", None))
        if (shots_h is not None and sot_h is not None and sot_h > shots_h) or (
            shots_a is not None and sot_a is not None and sot_a > shots_a
        ):
            sot_bad += 1

    if dup_count:
        warnings.append(f"Найдены возможные дубли матчей: {dup_count} (запусти `python -m app.cli dedupe`)")
    if ht_bad:
        warnings.append(f"Аномалия счёта (ht > ft) в {ht_bad} матчах")
    if sot_bad:
        warnings.append(f"Аномалия ударов (shots_on_target > shots) в {sot_bad} матчах")
    if new_teams:
        warnings.append(f"Новые команды ({len(new_teams)}): {', '.join(sorted(new_teams)[:10])}")
    return warnings


def sync_league(slug: str, days: int = 7, with_stats: bool = True, dry_run: bool = False,
                stage: str | None = None, verbose: bool = True,
                start: str | None = None, end: str | None = None,
                max_requests: int = MAX_REQUESTS_DEFAULT) -> dict:
    """Докачивает матчи лиги за период и дописывает их в CSV.

    По умолчанию — последние `days` дней. Можно задать период явно:
    start="2025-08-01", end="2026-06-01" (для докачки истории).
    """
    lg = leagues_mod.get_league(slug)
    if lg is None:
        raise KeyError(f"Лига не найдена в реестре: {slug}")
    espn_slug = lg.get("espn")
    if not espn_slug:
        raise ValueError(f"У лиги {slug} не задан ESPN slug — синхронизация недоступна")

    path = leagues_mod.ensure_league_data(slug)
    aliases = leagues_mod.load_aliases()
    stage = stage or lg.get("stage") or "league"

    try:
        existing = pd.read_csv(path)
    except (FileNotFoundError, pd.errors.EmptyDataError):
        existing = pd.DataFrame(columns=leagues_mod.MATCH_COLUMNS)
    except Exception as exc:
        log.warning("Ошибка чтения %s (%s) — начинаю с пустой таблицы", path, exc)
        existing = pd.DataFrame(columns=leagues_mod.MATCH_COLUMNS)

    known_teams: list[str] = []
    cmap: dict[str, str] = {}
    existing_keys = set()
    if not existing.empty and "date" in existing.columns:
        existing["date"] = existing["date"].astype(str).str[:10]
        known_teams = sorted(set(existing["home_team"]) | set(existing["away_team"]))
        cmap = leagues_mod.canonical_map(known_teams)
        existing_keys = {
            leagues_mod.dedupe_key(r.date, r.home_team, r.away_team)
            for r in existing.itertuples(index=False)
        }

    today = date.today()
    start_d = datetime.strptime(start[:10], "%Y-%m-%d").date() if start else today - timedelta(days=max(days, 1) - 1)
    end_d = datetime.strptime(end[:10], "%Y-%m-%d").date() if end else today

    scanned_days = 0
    seen_events = 0
    requests_made = 0
    added_rows: list[dict] = []
    skipped_completed = 0

    day = start_d
    while day <= end_d:
        if requests_made >= max_requests:
            log.warning("[%s] достигнут лимит запросов (%d) — синхронизация прервана", slug, max_requests)
            break
        requests_made += 1
        events = fetch_day(espn_slug, day.strftime("%Y-%m-%d"))
        scanned_days += 1
        for event in events:
            seen_events += 1
            if with_stats:
                if requests_made >= max_requests:
                    log.warning("[%s] достигнут лимит запросов (%d) при загрузке summary", slug, max_requests)
                    break
                requests_made += 1
                summary = fetch_summary(espn_slug, event.get("id", ""))
            else:
                summary = {}
            row = _parse_event(espn_slug, event, summary, aliases, stage, known_teams)
            if row is None:
                continue
            row["home_team"] = cmap.get(row["home_team"], row["home_team"])
            row["away_team"] = cmap.get(row["away_team"], row["away_team"])
            key = leagues_mod.dedupe_key(row["date"], row["home_team"], row["away_team"])
            if key in existing_keys:
                skipped_completed += 1
                continue
            existing_keys.add(key)
            added_rows.append(row)
            if verbose:
                print(f"  + {row['date']}  {row['home_team']} {row['score_home']}:{row['score_away']} "
                      f"{row['away_team']}", flush=True)
        if events and with_stats:
            time.sleep(REQUEST_PAUSE)
        day += timedelta(days=1)

    warnings: list[str] = []
    if added_rows:
        new_df = pd.DataFrame(added_rows, columns=leagues_mod.MATCH_COLUMNS)
        combined = pd.concat([existing, new_df], ignore_index=True)[leagues_mod.MATCH_COLUMNS]
        warnings = validate_matches(combined, known_teams=set(known_teams) if known_teams else None)
        for w_msg in warnings:
            log.warning("[%s] %s", slug, w_msg)
        if not dry_run:
            combined.to_csv(path, index=False, encoding="utf-8")

    result = {
        "league": slug,
        "espn": espn_slug,
        "days": days,
        "period": f"{start_d.isoformat()}..{end_d.isoformat()}",
        "scanned_days": scanned_days,
        "events_seen": seen_events,
        "requests": requests_made,
        "already_have": skipped_completed,
        "added": len(added_rows),
        "warnings": warnings,
        "dry_run": dry_run,
        "path": path,
        "rows": added_rows,
    }
    if verbose:
        print(f"[{slug}] дней: {scanned_days}, событий: {seen_events}, "
              f"уже было: {skipped_completed}, новых: {len(added_rows)}"
              + (" (dry-run, не записано)" if dry_run else ""))
        for w_msg in warnings:
            print(f"  ! {w_msg}")
    return result


def sync_all(days: int = 7, with_stats: bool = True, dry_run: bool = False) -> list[dict]:
    results = []
    for lg in leagues_mod.list_leagues():
        try:
            results.append(sync_league(lg["slug"], days=days, with_stats=with_stats, dry_run=dry_run))
        except Exception as exc:  # noqa: BLE001
            log.exception("Ошибка синхронизации лиги %s", lg["slug"])
            print(f"[{lg['slug']}] ошибка: {exc}")
            results.append({"league": lg["slug"], "error": str(exc)})
    return results


def dedupe_csv(slug: str, verbose: bool = True) -> int:
    """Удаляет дубли матчей с учётом разных написаний команд. Возвращает число удалённых."""
    path = leagues_mod.matches_path(slug)
    if not os.path.exists(path):
        return 0
    df = pd.read_csv(path)
    if df.empty:
        return 0
    df["date"] = df["date"].astype(str).str[:10]
    known = sorted(set(df["home_team"]) | set(df["away_team"]))
    aliases = leagues_mod.load_aliases()
    cmap = leagues_mod.canonical_map(known, aliases)
    seen = set()
    keep_idx = []
    duplicates = 0
    for i, row in df.iterrows():
        home = cmap.get(row.get("home_team", ""), row.get("home_team", ""))
        away = cmap.get(row.get("away_team", ""), row.get("away_team", ""))
        key = (row.get("date", ""), " ".join(leagues_mod.norm_tokens(home)),
               " ".join(leagues_mod.norm_tokens(away)))
        if key in seen:
            duplicates += 1
            if verbose:
                print(f"  дубль: {row.get('date')} {row.get('home_team')} — {row.get('away_team')}")
            continue
        seen.add(key)
        keep_idx.append(i)
    if duplicates:
        df.loc[keep_idx].to_csv(path, index=False, encoding="utf-8")
    if verbose:
        print(f"[{slug}] удалено дублей: {duplicates}, осталось матчей: {len(keep_idx)}")
    return duplicates
