"""Генератор автономного HTML-дашборда со всей статистикой и журналом ставок."""
from __future__ import annotations

import html as html_mod
import json
import math
import os
from functools import lru_cache

import numpy as np
import pandas as pd

from . import bets as bets_mod
from . import data as data_mod
from . import leagues as leagues_mod
from . import stats as stats_mod

_APP_DIR = os.path.dirname(os.path.abspath(__file__))
TEMPLATE_PATH = os.path.join(_APP_DIR, "templates", "dashboard.html")
CSS_PATH = os.path.join(_APP_DIR, "static", "dashboard.css")
JS_PATH = os.path.join(_APP_DIR, "static", "dashboard.js")


@lru_cache(maxsize=4)
def _read_asset(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _json_safe(obj):
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        v = float(obj)
        return None if math.isnan(v) else v
    if isinstance(obj, (pd.Timestamp,)):
        return obj.strftime("%Y-%m-%d")
    return obj


def build_payload(df: pd.DataFrame, model: dict, elo_ratings: dict,
                  league: dict | None = None) -> dict:
    teams = data_mod.teams(df)
    rank = {t: i + 1 for i, t in enumerate(sorted(elo_ratings, key=lambda x: -elo_ratings[x]))}

    matches = []
    for idx, row in enumerate(df.sort_values("date", ascending=False).itertuples(index=False)):
        has_stats = pd.notna(row.possession_home)
        matches.append({
            "idx": idx,
            "season": row.season,
            "date": row.date.strftime("%Y-%m-%d"),
            "stage": row.stage,
            "stage_ru": data_mod.STAGE_SHORT_RU.get(row.stage, row.stage),
            "home": row.home_team,
            "away": row.away_team,
            "hs": int(row.score_home),
            "as": int(row.score_away),
            "ht": None if pd.isna(row.ht_score_home) else f"{int(row.ht_score_home)}:{int(row.ht_score_away)}",
            "venue": row.venue,
            "neutral": bool(row.neutral),
            "stats": {
                "possession_h": None if pd.isna(row.possession_home) else float(row.possession_home),
                "possession_a": None if pd.isna(row.possession_away) else float(row.possession_away),
                "shots_h": None if pd.isna(row.shots_home) else int(row.shots_home),
                "shots_a": None if pd.isna(row.shots_away) else int(row.shots_away),
                "sot_h": None if pd.isna(row.shots_on_target_home) else int(row.shots_on_target_home),
                "sot_a": None if pd.isna(row.shots_on_target_away) else int(row.shots_on_target_away),
                "corners_h": None if pd.isna(row.corners_home) else int(row.corners_home),
                "corners_a": None if pd.isna(row.corners_away) else int(row.corners_away),
                "fouls_h": None if pd.isna(row.fouls_home) else int(row.fouls_home),
                "fouls_a": None if pd.isna(row.fouls_away) else int(row.fouls_away),
                "yellow_h": None if pd.isna(row.yellow_cards_home) else int(row.yellow_cards_home),
                "yellow_a": None if pd.isna(row.yellow_cards_away) else int(row.yellow_cards_away),
                "red_h": None if pd.isna(row.red_cards_home) else int(row.red_cards_home),
                "red_a": None if pd.isna(row.red_cards_away) else int(row.red_cards_away),
            } if has_stats else None,
        })

    profiles = {
        t: stats_mod.team_profile(
            df, t, elo_ratings.get(t), rank.get(t),
            model["att"].get(t), model["dfn"].get(t),
        )
        for t in teams
    }

    seasons = sorted(df["season"].unique())
    standings = {}
    league_slug = (league or {}).get("slug") or data_mod.DEFAULT_LEAGUE
    for s in seasons:
        groups = stats_mod.season_standings(df, s)
        if groups:
            if league_slug != "ucl":
                for g in groups:
                    g["title"] = "Таблица"
            standings[s] = groups

    bets_metrics = bets_mod.metrics()

    cv = model.get("cv") or {}
    cv_summary = cv.get("summary", {}) if isinstance(cv, dict) else {}
    best_w = cv.get("best_elo_weight") if isinstance(cv, dict) else None
    cv_table = []
    if cv_summary:
        for key, label in [
            (str(best_w), f"Смесь (вес Elo {best_w})"),
            ("dc_only", "Только Dixon–Coles"),
            ("elo_only", "Только Elo"),
            ("base_rates", "Базовые частоты"),
            ("uniform", "Случайно (1/3)"),
        ]:
            if key in cv_summary:
                cv_table.append({"name": label, **cv_summary[key]})

    payload = {
        "meta": {
            "created_at": pd.Timestamp.now().strftime("%Y-%m-%d %H:%M"),
            "data_updated": df["date"].max().strftime("%Y-%m-%d") if len(df) else "—",
            "matches": int(len(df)),
            "teams": len(teams),
            "seasons": seasons,
            "league": {
                "slug": (league or {}).get("slug", data_mod.DEFAULT_LEAGUE),
                "name": (league or {}).get("name", "Лига чемпионов"),
                "short": (league or {}).get("short", "ЛЧ"),
            },
            "model": {
                "mu": round(model["mu"], 4),
                "home_adv": round(model["home_adv"], 4),
                "rho": round(model["rho"], 4),
                "elo_weight": round(model.get("elo_weight", 0.75), 3),
                "n_matches": model["n_matches"],
                "xi": model["xi"],
                "reg": model["reg"],
            },
            "cv_table": cv_table,
        },
        "model": {
            "mu": model["mu"],
            "home_adv": model["home_adv"],
            "rho": model["rho"],
            "elo_weight": model.get("elo_weight", 0.75),
            "att": {t: model["att"].get(t, 0.0) for t in teams},
            "dfn": {t: model["dfn"].get(t, 0.0) for t in teams},
        },
        "elo": {t: round(elo_ratings.get(t, 1500.0), 1) for t in teams},
        "teams": teams,
        "matches": matches,
        "profiles": profiles,
        "standings": standings,
        "bets": bets_metrics,
    }
    return _json_safe(payload)


def _render_nav(league: dict, leagues: list[dict]) -> str:
    return "".join(
        '<a class="{cls}" href="{slug}.html">{short}</a>'.format(
            cls="active" if lg["slug"] == league["slug"] else "",
            slug=html_mod.escape(lg["slug"]),
            short=html_mod.escape(lg.get("short") or lg["slug"]),
        )
        for lg in leagues
    )


def build_dashboard(df: pd.DataFrame, model: dict, elo_ratings: dict,
                    path: str | None = None, league: dict | None = None,
                    leagues: list[dict] | None = None) -> str:
    league = league or {"slug": data_mod.DEFAULT_LEAGUE, "name": "Лига чемпионов", "short": "ЛЧ"}
    leagues = leagues or [league]
    path = path or leagues_mod.dashboard_path(league["slug"])
    payload = build_payload(df, model, elo_ratings, league=league)

    html = (
        _read_asset(TEMPLATE_PATH)
        .replace("__CSS__", _read_asset(CSS_PATH))
        .replace("__JS__", _read_asset(JS_PATH))
        .replace("__LEAGUE_NAME__", html_mod.escape(league.get("name", "")))
        .replace("__LEAGUE_SHORT__", html_mod.escape(league.get("short", "")))
        .replace("__LEAGUE_NAV__", _render_nav(league, leagues))
        .replace("__PAYLOAD__", json.dumps(payload, ensure_ascii=False, allow_nan=False))
    )
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path
