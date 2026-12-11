"""Ядро приложения: загрузка и подготовка данных матчей.

Данные одной лиги лежат в data/leagues/<slug>/matches.csv (26 колонок).
Лига по умолчанию — data/leagues.json → "default" (обычно ucl).
"""
from __future__ import annotations

import os
from datetime import datetime

import numpy as np
import pandas as pd

from . import leagues as leagues_mod

ROOT = leagues_mod.ROOT
BUILD_DIR = leagues_mod.BUILD_DIR
DIST_DIR = leagues_mod.DIST_DIR
BETS_CSV = leagues_mod.BETS_CSV

DEFAULT_LEAGUE = leagues_mod.default_slug()
DATA_CSV = leagues_mod.matches_path(DEFAULT_LEAGUE)
MODEL_JSON = leagues_mod.model_path(DEFAULT_LEAGUE)
DASHBOARD_HTML = leagues_mod.dashboard_path(DEFAULT_LEAGUE)

STAGE_WEIGHTS = {
    "group": 20.0,
    "league": 20.0,
    "ko_playoff": 22.0,
    "r16": 26.0,
    "qf": 28.0,
    "sf": 30.0,
    "final": 34.0,
}

STAGE_LABELS_RU = {
    "group": "Групповой этап",
    "league": "Лиговая фаза",
    "ko_playoff": "Стыковые плей-офф",
    "r16": "1/8 финала",
    "qf": "1/4 финала",
    "sf": "1/2 финала",
    "final": "Финал",
}

STAGE_SHORT_RU = {
    "group": "группа",
    "league": "лига",
    "ko_playoff": "стыки",
    "r16": "1/8",
    "qf": "1/4",
    "sf": "1/2",
    "final": "финал",
}

INT_COLS = [
    "score_home", "score_away", "ht_score_home", "ht_score_away",
    "shots_home", "shots_away", "shots_on_target_home", "shots_on_target_away",
    "corners_home", "corners_away", "fouls_home", "fouls_away",
    "yellow_cards_home", "yellow_cards_away", "red_cards_home", "red_cards_away",
]
FLOAT_COLS = ["possession_home", "possession_away", "xg_home", "xg_away"]

REQUIRED_COLS = ["season", "date", "stage", "home_team", "away_team",
                 "score_home", "score_away"]


def _coerce(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in INT_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in FLOAT_COLS:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    for c in ["season", "stage", "home_team", "away_team", "venue"]:
        if c in df.columns:
            df[c] = df[c].astype(str).str.strip()
    return df


def _finalize(df: pd.DataFrame) -> pd.DataFrame:
    df = df.sort_values(["date", "home_team", "away_team"], kind="stable").reset_index(drop=True)
    df["neutral"] = df["venue"].astype(str).str.strip().str.lower().eq("neutral")
    df["stage_weight"] = df["stage"].map(STAGE_WEIGHTS).fillna(20.0)
    df["match_id"] = (
        df["date"].dt.strftime("%Y-%m-%d") + "|" + df["home_team"] + "|" + df["away_team"]
    )
    df["total_goals"] = df["score_home"] + df["score_away"]
    return df


def load_matches(path: str | None = None) -> pd.DataFrame:
    """Читает CSV матчей, приводит типы и добавляет вычисляемые колонки."""
    path = path or DATA_CSV
    df = pd.read_csv(path)
    df = _coerce(df)
    missing = [c for c in REQUIRED_COLS if c not in df.columns]
    if missing:
        raise ValueError(f"В CSV нет обязательных колонок: {missing}")

    if df.empty:
        df["date"] = pd.to_datetime(df["date"])
        return _finalize(df)

    df = df[df["date"].notna()].copy()
    for c in ["score_home", "score_away"]:
        df = df[df[c].notna()]
    df["season"] = df["season"].astype(str).str.strip()
    df["date"] = pd.to_datetime(df["date"], errors="coerce")
    df = df[df["date"].notna()]
    return _finalize(df)


def load_league(slug: str) -> pd.DataFrame:
    return load_matches(leagues_mod.matches_path(slug))


def teams(df: pd.DataFrame) -> list[str]:
    if df.empty:
        return []
    return sorted(set(df["home_team"]) | set(df["away_team"]))


def match_key(d: datetime | str, home: str, away: str) -> str:
    if isinstance(d, str):
        d = datetime.strptime(d[:10], "%Y-%m-%d")
    return f"{d:%Y-%m-%d}|{home.strip()}|{away.strip()}"


def resolve_team(name: str, known: list[str]) -> str | None:
    """Ищет команду по имени без учёта регистра; поддерживает частичное совпадение."""
    if not name:
        return None
    key = name.strip().lower()
    by_lower = {t.lower(): t for t in known}
    if key in by_lower:
        return by_lower[key]
    hits = [t for t in known if key in t.lower()]
    if len(hits) == 1:
        return hits[0]
    return None


def suggest_teams(name: str, known: list[str], n: int = 3) -> list[str]:
    import difflib
    return difflib.get_close_matches(name, known, n=n, cutoff=0.35)
