"""Подробная статистика: профили команд, форма, тренды, таблицы, H2H."""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

from .data import STAGE_LABELS_RU, STAGE_SHORT_RU

STAT_KEYS = ["possession", "shots", "sot", "corners", "fouls", "cards"]


def _side_values(row, team: str) -> dict:
    """Возвращает показатели команды в матче (с точки зрения team)."""
    is_home = row.home_team == team
    own = "home" if is_home else "away"
    opp = "away" if is_home else "home"
    return {
        "gf": row.score_home if is_home else row.score_away,
        "ga": row.score_away if is_home else row.score_home,
        "possession": getattr(row, f"possession_{own}"),
        "shots": getattr(row, f"shots_{own}"),
        "sot": getattr(row, f"shots_on_target_{own}"),
        "corners": getattr(row, f"corners_{own}"),
        "fouls": getattr(row, f"fouls_{own}"),
        "cards": getattr(row, f"yellow_cards_{own}"),
        "opp_possession": getattr(row, f"possession_{opp}"),
        "opp_shots": getattr(row, f"shots_{opp}"),
        "opp_sot": getattr(row, f"shots_on_target_{opp}"),
        "opp_corners": getattr(row, f"corners_{opp}"),
        "opp_cards": getattr(row, f"yellow_cards_{opp}"),
    }


def _avg(values: list[float]) -> float | None:
    vals = [v for v in values if v is not None and not (isinstance(v, float) and np.isnan(v))]
    if not vals:
        return None
    return float(np.mean(vals))


def _pct(num: int, den: int) -> float:
    return round(100.0 * num / den, 1) if den else 0.0


def _team_rows(df: pd.DataFrame, team: str) -> pd.DataFrame:
    return df[(df.home_team == team) | (df.away_team == team)].copy()


def _record(rows: pd.DataFrame, team: str) -> dict:
    w = d = l = 0
    gf = ga = 0
    for row in rows.itertuples(index=False):
        v = _side_values(row, team)
        gf += v["gf"]
        ga += v["ga"]
        if v["gf"] > v["ga"]:
            w += 1
        elif v["gf"] == v["ga"]:
            d += 1
        else:
            l += 1
    n = w + d + l
    return {
        "n": n, "W": w, "D": d, "L": l,
        "gf": int(gf), "ga": int(ga),
        "pts": 3 * w + d,
        "ppg": round((3 * w + d) / n, 2) if n else 0.0,
        "avg_for": round(gf / n, 2) if n else 0.0,
        "avg_against": round(ga / n, 2) if n else 0.0,
    }


def _split(rows: pd.DataFrame, team: str, home: bool) -> dict:
    sub = rows[rows.home_team == team] if home else rows[rows.away_team == team]
    return _record(sub, team)


def form_matches(rows: pd.DataFrame, team: str, limit: int = 10) -> list[dict]:
    out = []
    for row in rows.sort_values("date", ascending=False).itertuples(index=False):
        v = _side_values(row, team)
        res = "W" if v["gf"] > v["ga"] else ("D" if v["gf"] == v["ga"] else "L")
        opp = row.away_team if row.home_team == team else row.home_team
        out.append({
            "date": row.date.strftime("%Y-%m-%d"),
            "season": row.season,
            "stage": row.stage,
            "stage_ru": STAGE_SHORT_RU.get(row.stage, row.stage),
            "home": row.home_team == team,
            "opponent": opp,
            "score": f"{v['gf']}:{v['ga']}",
            "result": res,
            "venue": row.venue,
        })
        if len(out) >= limit:
            break
    return out


def _trends(rows: pd.DataFrame, team: str, n: int = 10) -> list[str]:
    recent = rows.sort_values("date", ascending=False).head(n)
    if len(recent) < 3:
        return []
    over, btts, cs, fts = 0, 0, 0, 0
    goals_total = 0
    for row in recent.itertuples(index=False):
        v = _side_values(row, team)
        total = v["gf"] + v["ga"]
        goals_total += total
        if total > 2.5:
            over += 1
        if v["gf"] > 0 and v["ga"] > 0:
            btts += 1
        if v["ga"] == 0:
            cs += 1
        if v["gf"] == 0:
            fts += 1
    k = len(recent)
    out = [f"Средний тотал в последних {k}: {goals_total / k:.2f}"]
    if over / k >= 0.6:
        out.append(f"Тотал больше 2.5 — {over} из {k} последних")
    elif over / k <= 0.4:
        out.append(f"Тотал больше 2.5 — лишь {over} из {k} последних")
    if btts / k >= 0.6:
        out.append(f"Обе команды забивали — {btts} из {k}")
    elif btts / k <= 0.3:
        out.append(f"Обе забивали редко — {btts} из {k}")
    if cs >= max(2, k // 2):
        out.append(f"Сухих матчей — {cs} из {k}")
    if fts >= max(2, k // 2):
        out.append(f"Не забивала — {fts} из {k}")
    return out


def team_profile(df: pd.DataFrame, team: str, elo_rating: float | None = None,
                 elo_rank: int | None = None, att: float | None = None,
                 dfn: float | None = None) -> dict:
    rows = _team_rows(df, team)
    rec = _record(rows, team)
    n = rec["n"]

    over25 = btts = cs = fts = 0
    for row in rows.itertuples(index=False):
        v = _side_values(row, team)
        total = v["gf"] + v["ga"]
        if total > 2.5:
            over25 += 1
        if v["gf"] > 0 and v["ga"] > 0:
            btts += 1
        if v["ga"] == 0:
            cs += 1
        if v["gf"] == 0:
            fts += 1

    # средние по своим/чужим показателям считаем вручную (команда бывает и хозяином, и гостем)
    poss, shots, sot, corners, fouls, cards = [], [], [], [], [], []
    oposs, oshots, osot, ocorners, ocards = [], [], [], [], []
    for row in rows.itertuples(index=False):
        v = _side_values(row, team)
        for key, arr in (("possession", poss), ("shots", shots), ("sot", sot),
                         ("corners", corners), ("fouls", fouls), ("cards", cards)):
            arr.append(v[key])
        oposs.append(v["opp_possession"])
        oshots.append(v["opp_shots"])
        osot.append(v["opp_sot"])
        ocorners.append(v["opp_corners"])
        ocards.append(v["opp_cards"])

    seasons = []
    for season, sub in rows.groupby("season", sort=True):
        r = _record(sub, team)
        seasons.append({"season": season, **r})

    form = form_matches(rows, team, limit=10)
    last5 = [m["result"] for m in form[:5]]
    last10 = [m["result"] for m in form]

    def count(results):
        return {r: results.count(r) for r in ("W", "D", "L")}

    return {
        "team": team,
        "elo": round(elo_rating, 1) if elo_rating is not None else None,
        "elo_rank": elo_rank,
        "att": round(att, 3) if att is not None else None,
        "dfn": round(dfn, 3) if dfn is not None else None,
        "record": rec,
        "home": _split(rows, team, True),
        "away": _split(rows, team, False),
        "over25_pct": _pct(over25, n),
        "btts_pct": _pct(btts, n),
        "clean_sheet_pct": _pct(cs, n),
        "failed_to_score_pct": _pct(fts, n),
        "avg": {
            "possession": _avg(poss), "shots": _avg(shots), "sot": _avg(sot),
            "corners": _avg(corners), "fouls": _avg(fouls), "cards": _avg(cards),
            "opp_possession": _avg(oposs), "opp_shots": _avg(oshots),
            "opp_sot": _avg(osot), "opp_corners": _avg(ocorners),
            "opp_cards": _avg(ocards),
        },
        "form": form,
        "form_last5": "".join(last5),
        "form_last10": "".join(last10),
        "last5": count(last5),
        "last10": count(last10),
        "trends": _trends(rows, team),
        "seasons": seasons,
        "matches_count": n,
    }


def head_to_head(df: pd.DataFrame, a: str, b: str, limit: int = 12) -> dict:
    mask = ((df.home_team == a) & (df.away_team == b)) | ((df.home_team == b) & (df.away_team == a))
    rows = df[mask].sort_values("date", ascending=False)
    w_a = d = w_b = 0
    gf_a = ga_a = 0
    games = []
    for row in rows.itertuples(index=False):
        a_home = row.home_team == a
        gf = row.score_home if a_home else row.score_away
        ga = row.score_away if a_home else row.score_home
        gf_a += gf
        ga_a += ga
        if gf > ga:
            w_a += 1
        elif gf == ga:
            d += 1
        else:
            w_b += 1
        if len(games) < limit:
            games.append({
                "date": row.date.strftime("%Y-%m-%d"),
                "season": row.season,
                "stage": STAGE_SHORT_RU.get(row.stage, row.stage),
                "home": row.home_team,
                "away": row.away_team,
                "score": f"{row.score_home}:{row.score_away}",
            })
    total = w_a + d + w_b
    return {
        "team_a": a, "team_b": b, "n": total,
        "wins_a": w_a, "draws": d, "wins_b": w_b,
        "goals_a": gf_a, "goals_b": ga_a,
        "avg_total": round((gf_a + ga_a) / total, 2) if total else None,
        "games": games,
    }


# ---------------------------------------------------------------- таблицы

def season_standings(df: pd.DataFrame, season: str) -> list[dict]:
    """Таблицы сезона. Групповой этап разбивается на группы по связности,
    лиговая фаза — единая таблица."""
    sub = df[(df.season == season) & (df.stage.isin(["group", "league"]))]
    if sub.empty:
        return []

    # union-find по командам, игравшим друг с другом
    parent: dict[str, str] = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(x, y):
        rx, ry = find(x), find(y)
        if rx != ry:
            parent[rx] = ry

    for row in sub.itertuples(index=False):
        union(row.home_team, row.away_team)

    groups: dict[str, list[str]] = defaultdict(list)
    for team in parent:
        groups[find(team)].append(team)

    out = []
    for gi, (root, team_list) in enumerate(sorted(groups.items(), key=lambda kv: -len(kv[1]))):
        table = []
        for team in team_list:
            r = _record(sub[(sub.home_team == team) | (sub.away_team == team)], team)
            table.append({
                "team": team, "P": r["n"], "W": r["W"], "D": r["D"], "L": r["L"],
                "GF": r["gf"], "GA": r["ga"], "GD": r["gf"] - r["ga"], "Pts": r["pts"],
            })
        table.sort(key=lambda x: (-x["Pts"], -x["GD"], -x["GF"]))
        for pos, row in enumerate(table, start=1):
            row["pos"] = pos
        title = "Лиговая фаза" if sub.stage.nunique() == 1 and sub.stage.iloc[0] == "league" \
            else f"Группа {gi + 1}"
        out.append({"title": title, "rows": table})
    return out


def team_season_row(df: pd.DataFrame, team: str, season: str) -> dict | None:
    rows = df[(df.season == season) & ((df.home_team == team) | (df.away_team == team))]
    if rows.empty:
        return None
    return _record(rows, team)
