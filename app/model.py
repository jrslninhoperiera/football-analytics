"""Вероятности: матрица счетов, рынки, смесь Dixon–Coles и Elo, метрики качества."""
from __future__ import annotations

import json
import math
import os
from datetime import datetime

import numpy as np
import pandas as pd

from . import data as data_mod
from . import dc as dc_mod
from . import elo as elo_mod

MAX_GOALS = 10
DEFAULT_ELO_WEIGHT = 0.75
DEFAULT_CV_WEIGHTS: tuple[float, ...] = (0.0, 0.25, 0.5, 0.75, 1.0)


# ---------------------------------------------------------------- базовые функции

def poisson_probs(max_goals: int, lam: float) -> np.ndarray:
    ks = np.arange(max_goals + 1, dtype=float)
    logp = ks * math.log(lam) - lam - np.array([math.lgamma(k + 1.0) for k in ks])
    return np.exp(logp)


def score_matrix(lam_h: float, lam_a: float, rho: float, max_goals: int = MAX_GOALS) -> np.ndarray:
    """Матрица вероятностей P(i:j), i — голы хозяев, j — гостей."""
    ph = poisson_probs(max_goals, lam_h)
    pa = poisson_probs(max_goals, lam_a)
    P = np.outer(ph, pa)
    tau = dc_mod._tau
    for i, j in dc_mod.DC_CELLS:
        P[i, j] *= tau(i, j, lam_h, lam_a, rho)
    P = np.clip(P, 0, None)
    total = P.sum()
    if total <= 0:
        raise ValueError("Матрица счетов вырождена")
    return P / total


def outcome_probs(P: np.ndarray) -> np.ndarray:
    """Возвращает вероятности 1X2 [P(H), P(D), P(A)] из матрицы счетов."""
    return np.array([float(np.tril(P, -1).sum()), float(np.trace(P)), float(np.triu(P, 1).sum())])


def markets_from_matrix(P: np.ndarray) -> dict:
    idx = np.arange(P.shape[0])
    I, J = np.meshgrid(idx, idx, indexing="ij")

    p_home, p_draw, p_away = (float(x) for x in outcome_probs(P))
    total_goals = I + J

    over = {}
    for line in (0.5, 1.5, 2.5, 3.5, 4.5):
        over[f"over_{line}"] = float(P[total_goals > line].sum())
        over[f"under_{line}"] = float(P[total_goals < line].sum())

    btts_yes = float(P[(I > 0) & (J > 0)].sum())

    flat = [(int(i), int(j), float(P[i, j])) for i in idx for j in idx]
    flat.sort(key=lambda x: -x[2])
    top_scores = [
        {"score": f"{i}:{j}", "p": round(p, 4)}
        for i, j, p in flat[:8]
    ]

    home_goals = P.sum(axis=1)
    away_goals = P.sum(axis=0)

    def goal_dist(arr):
        return {
            "0": float(arr[0]),
            "1": float(arr[1]),
            "2": float(arr[2]),
            "3+": float(arr[3:].sum()),
        }

    return {
        "1x2": {"H": p_home, "D": p_draw, "A": p_away},
        "double_chance": {
            "1X": p_home + p_draw,
            "X2": p_draw + p_away,
            "12": p_home + p_away,
        },
        "totals": over,
        "btts": {"yes": btts_yes, "no": 1 - btts_yes},
        "top_scores": top_scores,
        "home_goals": goal_dist(home_goals),
        "away_goals": goal_dist(away_goals),
        "expected_total": float(np.sum(P * (I + J))),
    }


def elo_1x2(r_home: float, r_away: float, neutral: bool = False,
            home_adv: float = elo_mod.HOME_ADV_ELO, draw_base: float = 0.27) -> tuple[np.ndarray, float]:
    """Переводит разницу Elo в вероятности 1X2 через модель «ожидаемого счёта»."""
    adv = 0.0 if neutral else home_adv
    e = 1.0 / (1.0 + 10.0 ** (-(r_home + adv - r_away) / 400.0))  # ожидаемый счёт
    p_draw = draw_base * math.exp(-((e - 0.5) / 0.26) ** 2)
    p_home = e - 0.5 * p_draw
    p_away = 1.0 - e - 0.5 * p_draw
    p = np.array([max(p_home, 1e-4), max(p_draw, 1e-4), max(p_away, 1e-4)])
    return p / p.sum(), e


# ---------------------------------------------------------------- прогноз

def dc_matrix(model: dict, home: str, away: str, neutral: bool = False,
              max_goals: int = MAX_GOALS) -> np.ndarray:
    lam_h, lam_a, _ = dc_mod.expected_goals(model, home, away, neutral)
    return score_matrix(lam_h, lam_a, model["rho"], max_goals)


def blended_matrix(model: dict, elo_ratings: dict, home: str, away: str,
                   neutral: bool = False, elo_weight: float | None = None,
                   max_goals: int = MAX_GOALS,
                   dc_mat: np.ndarray | None = None) -> np.ndarray:
    """Матрица счетов, смешанная с Elo: исходные вероятности 1X2 смешиваются,
    а клетки матрицы масштабируются так, чтобы рынки остались согласованными."""
    P = dc_matrix(model, home, away, neutral, max_goals) if dc_mat is None else dc_mat
    n = P.shape[0]
    I, J = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
    p_dc = outcome_probs(P)

    r_home = elo_ratings.get(home, elo_mod.START_RATING)
    r_away = elo_ratings.get(away, elo_mod.START_RATING)
    p_elo, _ = elo_1x2(r_home, r_away, neutral)

    w = model.get("elo_weight", DEFAULT_ELO_WEIGHT) if elo_weight is None else elo_weight
    p = w * p_dc + (1.0 - w) * p_elo
    p = p / p.sum()

    scale = p / np.maximum(p_dc, 1e-12)
    P2 = P.copy()
    P2[I > J] *= scale[0]
    P2[I == J] *= scale[1]
    P2[I < J] *= scale[2]
    P2 = np.clip(P2, 0, None)
    return P2 / P2.sum()


def predict(model: dict, elo_ratings: dict, home: str, away: str,
            neutral: bool = False, elo_weight: float | None = None,
            max_goals: int = MAX_GOALS) -> dict:
    lam_h, lam_a, note = dc_mod.expected_goals(model, home, away, neutral)
    Pdc = score_matrix(lam_h, lam_a, model["rho"], max_goals)
    P = blended_matrix(model, elo_ratings, home, away, neutral, elo_weight, max_goals, dc_mat=Pdc)
    mk = markets_from_matrix(P)

    p_dc = outcome_probs(Pdc)
    r_home = elo_ratings.get(home, elo_mod.START_RATING)
    r_away = elo_ratings.get(away, elo_mod.START_RATING)
    p_elo, e_home = elo_1x2(r_home, r_away, neutral)

    w = model.get("elo_weight", DEFAULT_ELO_WEIGHT) if elo_weight is None else elo_weight
    notes = [n for n in [note] if n]

    return {
        "home": home,
        "away": away,
        "neutral": bool(neutral),
        "lambda_home": round(float(lam_h), 3),
        "lambda_away": round(float(lam_a), 3),
        "prob": {"H": mk["1x2"]["H"], "D": mk["1x2"]["D"], "A": mk["1x2"]["A"]},
        "prob_dc": {"H": float(p_dc[0]), "D": float(p_dc[1]), "A": float(p_dc[2])},
        "prob_elo": {"H": float(p_elo[0]), "D": float(p_elo[1]), "A": float(p_elo[2])},
        "elo_home": round(float(r_home), 1),
        "elo_away": round(float(r_away), 1),
        "elo_expected": round(float(e_home), 4),
        "elo_weight": round(float(w), 3),
        "markets": {
            "double_chance": mk["double_chance"],
            "totals": mk["totals"],
            "btts": mk["btts"],
            "home_goals": mk["home_goals"],
            "away_goals": mk["away_goals"],
        },
        "top_scores": mk["top_scores"],
        "expected_total": round(float(lam_h + lam_a), 2),
        "notes": notes,
    }


# ---------------------------------------------------------------- метрики

def outcome_index(gh: int, ga: int) -> int:
    if gh > ga:
        return 0
    if gh == ga:
        return 1
    return 2


def metrics(y: np.ndarray, probs: np.ndarray) -> dict:
    """y — индексы исходов (0/1/2), probs — матрица N×3."""
    y = np.asarray(y, dtype=int)
    probs = np.asarray(probs, dtype=float)
    probs = np.clip(probs, 1e-12, 1 - 1e-12)
    probs = probs / probs.sum(axis=1, keepdims=True)
    n = len(y)

    logloss = float(-np.mean(np.log(probs[np.arange(n), y])))
    brier = float(np.mean(np.sum((probs - np.eye(3)[y]) ** 2, axis=1)))

    onehot = np.eye(3)[y]
    cum_p = np.cumsum(probs, axis=1)
    cum_o = np.cumsum(onehot, axis=1)
    rps = float(np.mean(np.sum((cum_p[:, :2] - cum_o[:, :2]) ** 2, axis=1) / 2.0))

    acc = float(np.mean(np.argmax(probs, axis=1) == y))
    return {"n": n, "logloss": logloss, "brier": brier, "rps": rps, "accuracy": acc}


def cross_validate(df: pd.DataFrame, xi: float = 0.002, reg: float = 1.0,
                   weights: tuple[float, ...] = DEFAULT_CV_WEIGHTS,
                   max_goals: int = MAX_GOALS) -> dict:
    """Честная проверка по сезонам: обучаемся на всех матчах ДО сезона, оцениваем на сезоне."""
    all_teams = data_mod.teams(df)
    elo_full = elo_mod.compute_elo(df)
    pre_by_match = {m["match_id"]: m for m in elo_full["pre"]}

    seasons = sorted(df["season"].unique())
    per_season = []
    weight_rows: dict[float, list] = {float(w): [] for w in weights}
    baseline_rows: dict[str, list] = {
        "elo_only": [],
        "dc_only": [],
        "uniform": [],
        "base_rates": [],
    }

    for s in seasons:
        val = df[df["season"] == s]
        if len(val) == 0:
            continue
        season_start = val["date"].min()
        train = df[df["date"] < season_start]
        if len(train) < 100:
            continue
        anchor = (season_start - pd.Timedelta(days=1)).to_pydatetime()
        model = dc_mod.fit(train, all_teams, xi=xi, reg=reg, anchor=anchor, iters=2000, lr=0.05)

        base = np.array([(train.score_home > train.score_away).mean(),
                         (train.score_home == train.score_away).mean(),
                         (train.score_home < train.score_away).mean()])
        base = base / base.sum()

        rows = []
        for row in val.itertuples(index=False):
            y = outcome_index(int(row.score_home), int(row.score_away))
            pre = pre_by_match[row.match_id]
            lam_h, lam_a, _ = dc_mod.expected_goals(model, row.home_team, row.away_team, bool(row.neutral))
            P = score_matrix(lam_h, lam_a, model["rho"], max_goals)
            p_dc = outcome_probs(P)
            p_elo, _ = elo_1x2(pre["pre_home"], pre["pre_away"], bool(row.neutral))
            rows.append((y, p_dc, p_elo))

        for w in weight_rows:
            probs = []
            ys = []
            for y, p_dc, p_elo in rows:
                p = w * p_dc + (1.0 - w) * p_elo
                probs.append(p / p.sum())
                ys.append(y)
            weight_rows[w].extend(zip(ys, probs))
            m = metrics(np.array(ys), np.array(probs))
            per_season.append({"season": s, "weight": w, **m})

        ys = [r[0] for r in rows]
        baseline_rows["dc_only"].extend([(y, r[1]) for y, r in zip(ys, rows)])
        baseline_rows["elo_only"].extend([(y, r[2]) for y, r in zip(ys, rows)])
        baseline_rows["uniform"].extend([(y, np.array([1 / 3, 1 / 3, 1 / 3])) for y in ys])
        baseline_rows["base_rates"].extend([(y, base.copy()) for y in ys])

    summary: dict[str, dict] = {}
    weight_summary: dict[float, dict] = {}
    for w, rows in weight_rows.items():
        if not rows:
            continue
        m = metrics(np.array([r[0] for r in rows]), np.array([r[1] for r in rows]))
        weight_summary[w] = m
        summary[str(w)] = m
    for name, rows in baseline_rows.items():
        if not rows:
            continue
        summary[name] = metrics(np.array([r[0] for r in rows]), np.array([r[1] for r in rows]))

    best_w = min(weight_summary, key=lambda w: weight_summary[w]["logloss"]) if weight_summary else None

    return {
        "per_season": per_season,
        "summary": summary,
        "best_elo_weight": best_w,
        "weights": list(weights),
    }


# ---------------------------------------------------------------- сохранение

def fit_all(df: pd.DataFrame, xi: float = 0.002, reg: float = 1.0,
            elo_weight: float | None = None) -> tuple[dict, dict]:
    teams = data_mod.teams(df)
    model = dc_mod.fit(df, teams, xi=xi, reg=reg, anchor=df["date"].max().to_pydatetime())
    elo = elo_mod.compute_elo(df)
    model["elo_weight"] = float(elo_weight if elo_weight is not None else DEFAULT_ELO_WEIGHT)
    return model, elo


def build_pipeline(df: pd.DataFrame, xi: float = 0.002, reg: float = 1.0,
                   weights: tuple[float, ...] = DEFAULT_CV_WEIGHTS,
                   do_cv: bool = True) -> tuple[dict, dict, dict | None]:
    """Полный цикл: честная кросс-валидация → выбор веса Elo → финальное обучение."""
    cv = None
    weight = DEFAULT_ELO_WEIGHT
    if do_cv:
        cv = cross_validate(df, xi=xi, reg=reg, weights=weights)
        if cv.get("best_elo_weight") is not None:
            weight = cv["best_elo_weight"]
    model, elo = fit_all(df, xi=xi, reg=reg, elo_weight=weight)
    model["cv"] = cv
    return model, elo, cv


def save_model(model: dict, elo: dict, path: str = data_mod.MODEL_JSON,
               cv: dict | None = None) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    payload = {
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "model": model,
        "elo": {"ratings": elo["ratings"], "config": elo["config"]},
        "cv": cv if cv is not None else model.get("cv"),
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=1)


def load_model(path: str = data_mod.MODEL_JSON) -> dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)
