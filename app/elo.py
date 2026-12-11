"""Elo-рейтинг команд ЛЧ.

Рейтинг обновляется последовательно по хронологии матчей:
    E = 1 / (1 + 10^(-(R_home + H - R_away)/400))
    R' = R + K * (S - E)
где S = 1 / 0.5 / 0 за победу/ничью/поражение, H — домашнее преимущество,
K — вес стадии турнира.

Между сезонами рейтинг слегка тянется к среднему (регрессия к среднему),
чтобы старые заслуги не доминировали вечно.
"""
from __future__ import annotations

from collections import defaultdict

import numpy as np
import pandas as pd

HOME_ADV_ELO = 45.0          # домашнее преимущество в очках Elo
START_RATING = 1500.0
SEASON_REGRESS = 0.85        # к среднему между сезонами


def expected_score(r_home: float, r_away: float, home_adv: float) -> float:
    return 1.0 / (1.0 + 10.0 ** (-(r_home + home_adv - r_away) / 400.0))


def compute_elo(df: pd.DataFrame, start: float = START_RATING,
                home_adv: float = HOME_ADV_ELO, regress: float = SEASON_REGRESS) -> dict:
    """Возвращает словарь с рейтингами и per-match состоянием.

    Результат:
        ratings:        {team: rating}       — текущие рейтинги
        pre:            list[dict]           — по матчу: pre_home, pre_away, e_home, k
        history:        {team: [(date, rating)]}
    """
    ratings: dict[str, float] = defaultdict(lambda: start)
    history: dict[str, list] = defaultdict(list)
    pre: list[dict] = []

    df = df.sort_values("date", kind="stable")
    current_season = None

    for row in df.itertuples(index=False):
        if str(row.season) != current_season:
            if current_season is not None:
                # регрессия к среднему на стыке сезонов
                for t in list(ratings.keys()):
                    ratings[t] = start + regress * (ratings[t] - start)
            current_season = str(row.season)

        home, away = row.home_team, row.away_team
        rh, ra = ratings[home], ratings[away]
        adv = 0.0 if bool(row.neutral) else home_adv
        e_home = expected_score(rh, ra, adv)

        if row.score_home > row.score_away:
            s_home = 1.0
        elif row.score_home < row.score_away:
            s_home = 0.0
        else:
            s_home = 0.5

        k = float(row.stage_weight)
        delta = k * (s_home - e_home)

        pre.append({
            "match_id": row.match_id,
            "pre_home": rh,
            "pre_away": ra,
            "e_home": e_home,
            "k": k,
            "home_adv": adv,
        })

        ratings[home] = rh + delta
        ratings[away] = ra - delta
        history[home].append((row.date, ratings[home]))
        history[away].append((row.date, ratings[away]))

    return {
        "ratings": dict(ratings),
        "pre": pre,
        "history": {k: v for k, v in history.items()},
        "config": {
            "start": start,
            "home_adv": home_adv,
            "season_regress": regress,
        },
    }


def table(elo: dict) -> list[dict]:
    """Рейтинг-таблица команд, отсортированная по убыванию."""
    rows = [{"team": t, "elo": round(r, 1)} for t, r in elo["ratings"].items()]
    rows.sort(key=lambda x: -x["elo"])
    return rows
