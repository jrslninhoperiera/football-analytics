"""Журнал ставок и оценка уровня анализа.

Ты вносишь свои ставки, система:
  * фиксирует вероятность модели на момент внесения (model_prob);
  * автоматически рассчитывает исход после матча;
  * считает hit-rate, ROI, Brier/log loss твоих вероятностей, калибровку;
  * сравнивает твои вероятности с вероятностями модели.
"""
from __future__ import annotations

import logging
import math
import os
from datetime import datetime

import numpy as np
import pandas as pd

from . import data as data_mod
from . import model as model_mod

log = logging.getLogger(__name__)

BET_COLS = [
    "id", "league", "created_at", "match_date", "home_team", "away_team",
    "market", "selection", "odds", "stake", "prob",
    "model_prob", "model_fair", "note", "status", "settled_at", "profit",
]

MARKETS = {
    "1X2": {"H": "П1 (победа хозяев)", "D": "X (ничья)", "A": "П2 (победа гостей)"},
    "OU15": {"over": "ТБ 1.5", "under": "ТМ 1.5"},
    "OU25": {"over": "ТБ 2.5", "under": "ТМ 2.5"},
    "OU35": {"over": "ТБ 3.5", "under": "ТМ 3.5"},
    "BTTS": {"yes": "Обе забьют — да", "no": "Обе забьют — нет"},
    "CS": {},
}

ALIASES_1X2 = {
    "h": "H", "1": "H", "home": "H", "п1": "H", "победа хозяев": "H",
    "d": "D", "x": "D", "draw": "D", "ничья": "D", "х": "D",
    "a": "A", "2": "A", "away": "A", "п2": "A", "победа гостей": "A",
}
ALIASES_OU = {
    "over": "over", "б": "over", "тб": "over", "больше": "over",
    "under": "under", "м": "under", "тм": "under", "меньше": "under",
}
ALIASES_BTTS = {
    "yes": "yes", "y": "yes", "да": "yes", "1": "yes",
    "no": "no", "n": "no", "нет": "no", "0": "no",
}


def _empty() -> pd.DataFrame:
    return pd.DataFrame(columns=BET_COLS)


def load_bets(path: str = data_mod.BETS_CSV) -> pd.DataFrame:
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return _empty()
    df = pd.read_csv(path)
    if "league" not in df.columns:
        df["league"] = "ucl"
    for c in BET_COLS:
        if c not in df.columns:
            df[c] = None
    df = df[BET_COLS]
    for c in ["odds", "stake", "prob", "model_prob", "model_fair", "profit"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    return df


def save_bets(df: pd.DataFrame, path: str = data_mod.BETS_CSV) -> None:
    df.to_csv(path, index=False, encoding="utf-8")


def parse_market(market: str) -> str:
    m = market.strip().upper()
    if m in MARKETS:
        return m
    if m in ("OU2.5", "TOTAL2.5", "ТБ2.5", "2.5"):
        return "OU25"
    raise ValueError(f"Неизвестный рынок «{market}». Доступно: {list(MARKETS)}")


def parse_selection(market: str, selection: str) -> str:
    s = selection.strip().lower()
    if market == "1X2":
        if s not in ALIASES_1X2:
            raise ValueError(f"Для 1X2 выбор должен быть H/D/A (или 1/X/2), получено «{selection}»")
        return ALIASES_1X2[s]
    if market.startswith("OU"):
        if s not in ALIASES_OU:
            raise ValueError(f"Для тотала выбор over/under (или ТБ/ТМ), получено «{selection}»")
        return ALIASES_OU[s]
    if market == "BTTS":
        if s not in ALIASES_BTTS:
            raise ValueError(f"Для BTTS выбор yes/no (или да/нет), получено «{selection}»")
        return ALIASES_BTTS[s]
    if market == "CS":
        s = s.replace(" ", "")
        if ":" not in s:
            raise ValueError("Точный счёт задаётся как «2:1»")
        i, j = s.split(":", 1)
        if not (i.isdigit() and j.isdigit()):
            raise ValueError("Точный счёт задаётся как «2:1» (целые числа)")
        return f"{int(i)}:{int(j)}"
    raise ValueError("Неизвестный рынок")


def _find_match(df: pd.DataFrame, match_date: str, home: str, away: str):
    """Ищет матч по дате и командам (без учёта регистра)."""
    d = pd.Timestamp(str(match_date)[:10])
    sub = df[(df.date.dt.normalize() == d)]
    if sub.empty:
        return None
    hl, al = home.strip().lower(), away.strip().lower()
    sub = sub[(sub.home_team.str.lower() == hl) & (sub.away_team.str.lower() == al)]
    if sub.empty:
        return None
    return sub.iloc[0]


def match_outcome(row, market: str, selection: str) -> bool | None:
    """True — ставка выиграла, False — проиграла, None — не удалось определить."""
    gh, ga = int(row.score_home), int(row.score_away)
    total = gh + ga
    if market == "1X2":
        return {"H": gh > ga, "D": gh == ga, "A": gh < ga}[selection]
    if market == "OU15":
        return total > 1.5 if selection == "over" else total < 1.5
    if market == "OU25":
        return total > 2.5 if selection == "over" else total < 2.5
    if market == "OU35":
        return total > 3.5 if selection == "over" else total < 3.5
    if market == "BTTS":
        btts = gh > 0 and ga > 0
        return btts if selection == "yes" else not btts
    if market == "CS":
        i, j = selection.split(":")
        return gh == int(i) and ga == int(j)
    return None


def json_safe(rec: dict) -> dict:
    """Приводит запись ставки к JSON-совместимому виду (NaN/numpy → None/int/float)."""
    out = {}
    for k, v in rec.items():
        if isinstance(v, (np.integer,)):
            out[k] = int(v)
        elif isinstance(v, (np.floating, float)):
            fv = float(v)
            out[k] = None if math.isnan(fv) else fv
        else:
            out[k] = v
    return out


def selection_probability(model: dict, elo_ratings: dict, home: str, away: str,
                          market: str, selection: str, neutral: bool = False,
                          elo_weight: float | None = None) -> float | None:
    try:
        P = model_mod.blended_matrix(model, elo_ratings, home, away, neutral, elo_weight)
    except Exception as exc:
        log.warning("Не удалось вычислить вероятность модели для %s — %s (%s/%s): %s",
                    home, away, market, selection, exc)
        return None
    n = P.shape[0]
    idx = np.arange(n)
    I, J = np.meshgrid(idx, idx, indexing="ij")
    total = I + J
    if market == "1X2":
        p = {"H": P[I > J].sum(), "D": P[I == J].sum(), "A": P[I < J].sum()}[selection]
    elif market.startswith("OU"):
        line = float(market[2:]) / 10.0
        p = P[total > line].sum() if selection == "over" else P[total < line].sum()
    elif market == "BTTS":
        btts = P[(I > 0) & (J > 0)].sum()
        p = btts if selection == "yes" else 1 - btts
    elif market == "CS":
        i, j = (int(x) for x in selection.split(":"))
        if i >= n or j >= n:
            return 0.0
        p = P[i, j]
    else:
        return None
    return float(p)


def add_bet(df_matches: pd.DataFrame, model: dict, elo_ratings: dict, *,
            match_date: str, home: str, away: str, market: str, selection: str,
            odds: float, stake: float, prob: float | None = None,
            neutral: bool | None = None, note: str = "", league: str = "ucl",
            path: str = data_mod.BETS_CSV, settle: bool = True) -> dict:
    known = data_mod.teams(df_matches)
    h = data_mod.resolve_team(home, known)
    a = data_mod.resolve_team(away, known)
    if h is None:
        raise ValueError(f"Команда не найдена: «{home}». Похожие: {data_mod.suggest_teams(home, known)}")
    if a is None:
        raise ValueError(f"Команда не найдена: «{away}». Похожие: {data_mod.suggest_teams(away, known)}")

    market = parse_market(market)
    selection = parse_selection(market, selection)

    row = _find_match(df_matches, match_date, h, a)
    if neutral is None:
        neutral = bool(row.neutral) if row is not None else False

    bets = load_bets(path)
    bet_id = int(bets["id"].max()) + 1 if len(bets) and bets["id"].notna().any() else 1

    mp = selection_probability(model, elo_ratings, h, a, market, selection, neutral)

    rec = {
        "id": bet_id,
        "league": league,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "match_date": str(match_date)[:10],
        "home_team": h,
        "away_team": a,
        "market": market,
        "selection": selection,
        "odds": float(odds),
        "stake": float(stake),
        "prob": float(prob) if prob is not None else None,
        "model_prob": round(mp, 4) if mp is not None else None,
        "model_fair": round(1.0 / mp, 2) if mp and mp > 0 else None,
        "note": note,
        "status": "pending",
        "settled_at": None,
        "profit": None,
    }

    if settle and row is not None:
        won = match_outcome(row, market, selection)
        if won is not None:
            rec["status"] = "won" if won else "lost"
            rec["profit"] = round(float(odds) * float(stake) - float(stake), 2) if won else -float(stake)
            rec["settled_at"] = datetime.now().isoformat(timespec="seconds")

    bets = pd.concat([bets, pd.DataFrame([rec])], ignore_index=True)
    bets = bets[BET_COLS]
    save_bets(bets, path)
    return rec


def settle_pending(matches_by_league: dict[str, pd.DataFrame] | pd.DataFrame,
                   path: str = data_mod.BETS_CSV) -> int:
    """Автоматически рассчитывает нерассчитанные ставки, для которых есть матч.

    matches_by_league: {slug: DataFrame} по лигам (или один DataFrame для одной лиги).
    """
    if isinstance(matches_by_league, pd.DataFrame):
        matches_by_league = {"ucl": matches_by_league}
    bets = load_bets(path)
    changed = 0
    for i, bet in bets.iterrows():
        if bet["status"] != "pending":
            continue
        league = str(bet.get("league") or "ucl")
        df = matches_by_league.get(league)
        if df is None:
            continue
        row = _find_match(df, bet["match_date"], bet["home_team"], bet["away_team"])
        if row is None:
            continue
        won = match_outcome(row, bet["market"], bet["selection"])
        if won is None:
            continue
        bets.at[i, "status"] = "won" if won else "lost"
        bets.at[i, "settled_at"] = datetime.now().isoformat(timespec="seconds")
        bets.at[i, "profit"] = round(
            float(bet["odds"]) * float(bet["stake"]) - float(bet["stake"]), 2) if won else -float(bet["stake"])
        changed += 1
    if changed:
        save_bets(bets, path)
    return changed


def manual_settle(bet_id: int, result: str, path: str = data_mod.BETS_CSV,
                  profit: float | None = None) -> dict:
    bets = load_bets(path)
    mask = bets["id"] == bet_id
    if not mask.any():
        raise ValueError(f"Ставка #{bet_id} не найдена")
    i = bets.index[mask][0]
    r = result.strip().lower()
    if r in ("won", "win", "w", "выиграла", "да"):
        status = "won"
        p = float(bets.at[i, "odds"]) * float(bets.at[i, "stake"]) - float(bets.at[i, "stake"])
    elif r in ("lost", "lose", "l", "проиграла", "нет"):
        status = "lost"
        p = -float(bets.at[i, "stake"])
    elif r in ("void", "возврат"):
        status = "void"
        p = 0.0
    else:
        raise ValueError("Результат: won / lost / void")
    bets.at[i, "status"] = status
    bets.at[i, "profit"] = round(profit if profit is not None else p, 2)
    bets.at[i, "settled_at"] = datetime.now().isoformat(timespec="seconds")
    save_bets(bets, path)
    return bets.loc[i].to_dict()


# ---------------------------------------------------------------- оценка уровня

def _verdict(m: dict) -> str:
    if m["n_settled"] == 0:
        return "Пока нет рассчитанных ставок — внеси результаты."
    parts = []
    roi = m["roi"]
    n = m["n_settled"]
    if n < 10:
        parts.append(f"выборка мала ({n}), выводы предварительные")
    if roi is not None:
        if roi > 0.05:
            parts.append("ROI заметно положительный — уровень выше среднего")
        elif roi > 0:
            parts.append("ROI слегка положительный — около нуля с плюсом")
        elif roi > -0.05:
            parts.append("ROI около нуля — результат без явного перевеса")
        else:
            parts.append("ROI отрицательный — ставки в минусе")
    if m.get("calibration", {}).get("n", 0) >= 10:
        cal = m["calibration"]
        diff = cal["actual_rate"] - cal["avg_prob"]
        if diff > 0.07:
            parts.append("недооцениваешь свои шансы (реально проходит чаще)")
        elif diff < -0.07:
            parts.append("переоцениваешь шансы (реально проходит реже)")
        else:
            parts.append("вероятности калиброваны хорошо")
    mc = m.get("model_compare", {})
    if mc.get("n", 0) >= 10 and mc.get("logloss_user") is not None:
        if mc["logloss_user"] < mc["logloss_model"] - 0.005:
            parts.append("твои вероятности точнее модели на твоих выборах")
        elif mc["logloss_user"] > mc["logloss_model"] + 0.005:
            parts.append("модель точнее твоих вероятностей")
        else:
            parts.append("точность на уровне модели")
    return "; ".join(parts).capitalize() + "."


def metrics(path: str = data_mod.BETS_CSV, league: str | None = None) -> dict:
    bets = load_bets(path)
    if league:
        bets = bets[bets["league"] == league]
    total = len(bets)
    settled = bets[bets["status"].isin(["won", "lost"])].copy()
    pending = bets[bets["status"] == "pending"]
    void = bets[bets["status"] == "void"]
    n = len(settled)

    res = {
        "n_total": int(total),
        "n_settled": int(n),
        "n_pending": int(len(pending)),
        "n_void": int(len(void)),
        "wins": int((settled["status"] == "won").sum()),
        "losses": int((settled["status"] == "lost").sum()),
        "pending_list": pending.to_dict(orient="records"),
        "settled_list": settled.sort_values("id").to_dict(orient="records"),
    }
    if n == 0:
        res.update({"hit_rate": None, "staked": 0.0, "returned": 0.0, "profit": 0.0,
                    "roi": None, "by_market": {}, "calibration": {}, "model_compare": {},
                    "claimed_ev": None})
        res["verdict"] = _verdict(res)
        return res

    staked = float(settled["stake"].sum())
    profit = float(settled["profit"].sum())
    returned = staked + profit
    res.update({
        "hit_rate": round(float((settled["status"] == "won").mean()), 3),
        "staked": round(staked, 2),
        "returned": round(returned, 2),
        "profit": round(profit, 2),
        "roi": round(profit / staked, 3) if staked else None,
        "avg_odds": round(float(settled["odds"].mean()), 2),
    })

    by_market = {}
    for market, sub in settled.groupby("market"):
        st = float(sub["stake"].sum())
        pr = float(sub["profit"].sum())
        by_market[market] = {
            "n": int(len(sub)),
            "wins": int((sub["status"] == "won").sum()),
            "hit_rate": round(float((sub["status"] == "won").mean()), 3),
            "staked": round(st, 2),
            "profit": round(pr, 2),
            "roi": round(pr / st, 3) if st else None,
        }
    res["by_market"] = by_market

    # калибровка твоих вероятностей
    cal_rows = settled[settled["prob"].notna()].copy()
    calibration = {}
    if len(cal_rows) > 0:
        won = (cal_rows["status"] == "won").astype(float).to_numpy()
        p = cal_rows["prob"].clip(1e-6, 1 - 1e-6).to_numpy()
        bins = [(0.0, 0.2), (0.2, 0.4), (0.4, 0.6), (0.6, 0.8), (0.8, 1.0)]
        bin_rows = []
        for lo, hi in bins:
            mask = (p >= lo) & (p < hi if hi < 1 else p <= 1)
            if mask.sum() == 0:
                continue
            bin_rows.append({
                "range": f"{int(lo*100)}–{int(hi*100)}%",
                "n": int(mask.sum()),
                "avg_prob": round(float(p[mask].mean()), 3),
                "actual_rate": round(float(won[mask].mean()), 3),
            })
        calibration = {
            "n": int(len(cal_rows)),
            "brier": round(float(np.mean((p - won) ** 2)), 4),
            "logloss": round(float(-np.mean(won * np.log(p) + (1 - won) * np.log(1 - p))), 4),
            "avg_prob": round(float(p.mean()), 3),
            "actual_rate": round(float(won.mean()), 3),
            "bins": bin_rows,
        }
    res["calibration"] = calibration

    # сравнение с моделью на тех же выборах
    mc_rows = settled[settled["model_prob"].notna() & settled["prob"].notna()].copy()
    model_compare = {}
    if len(mc_rows) > 0:
        won = (mc_rows["status"] == "won").astype(float).to_numpy()
        pu = mc_rows["prob"].clip(1e-6, 1 - 1e-6).to_numpy()
        pm = mc_rows["model_prob"].clip(1e-6, 1 - 1e-6).to_numpy()
        model_compare = {
            "n": int(len(mc_rows)),
            "brier_user": round(float(np.mean((pu - won) ** 2)), 4),
            "brier_model": round(float(np.mean((pm - won) ** 2)), 4),
            "logloss_user": round(float(-np.mean(won * np.log(pu) + (1 - won) * np.log(1 - pu))), 4),
            "logloss_model": round(float(-np.mean(won * np.log(pm) + (1 - won) * np.log(1 - pm))), 4),
        }
    res["model_compare"] = model_compare

    # средний заявленный EV (по твоим вероятностям и коэффициентам)
    ev_rows = settled[settled["prob"].notna()]
    if len(ev_rows) > 0:
        res["claimed_ev"] = round(float((ev_rows["prob"] * ev_rows["odds"] - 1).mean()), 4)
    else:
        res["claimed_ev"] = None

    res["verdict"] = _verdict(res)
    return res
