"""Dixon–Coles: оценка атаки/защиты команд и вероятностей счёта.

Модель ожидаемых голов:
    λ_home = exp(mu + gamma * is_home + att[home] + dfn[away])
    λ_away = exp(mu + att[away] + dfn[home])
где att — сила атаки, dfn — слабость обороны, gamma — домашнее преимущество.
Матчи взвешиваются по времени (свежие важнее), плюс L2-регуляризация на att/dfn,
чтобы команды с 1–2 матчами не получали экстремальных оценок.

Дополнительно оценивается rho — поправка на низкие счета (0:0, 1:0, 0:1, 1:1).

Оптимизация — Adam по взвешенному лог-правдоподобию, реализовано на numpy
(в окружении нет scipy).
"""
from __future__ import annotations

from datetime import datetime

import numpy as np
import pandas as pd

MAX_LAMBDA = 8.0
MIN_LAMBDA = 0.02

# Поправка Диксона–Коулза на низкие счета
DC_CELLS = [(0, 0), (0, 1), (1, 0), (1, 1)]


def _tau(gh: int, ga: int, lam_h: float, lam_a: float, rho: float) -> float:
    if gh == 0 and ga == 0:
        t = 1.0 - lam_h * lam_a * rho
    elif gh == 0 and ga == 1:
        t = 1.0 + lam_h * rho
    elif gh == 1 and ga == 0:
        t = 1.0 + lam_a * rho
    elif gh == 1 and ga == 1:
        t = 1.0 - rho
    else:
        return 1.0
    return t if t > 1e-8 else 1e-8


def _weighted_ll(gh, ga, lam_h, lam_a, w, rho) -> float:
    from math import lgamma
    ll = 0.0
    n = len(gh)
    for k in range(n):
        lh, la = lam_h[k], lam_a[k]
        ll += w[k] * (
            gh[k] * np.log(lh) - lh - lgamma(gh[k] + 1.0)
            + ga[k] * np.log(la) - la - lgamma(ga[k] + 1.0)
            + np.log(_tau(int(gh[k]), int(ga[k]), lh, la, rho))
        )
    return float(ll)


def fit(df: pd.DataFrame, team_list: list[str], xi: float = 0.002,
        reg: float = 1.0, anchor: datetime | None = None,
        iters: int = 2500, lr: float = 0.05, seed: int = 0,
        verbose: bool = False) -> dict:
    """Оценивает параметры модели по матчам df.

    xi     — коэффициент затухания по времени (0 = все матчи равны);
    anchor — дата «сейчас» для взвешивания (по умолчанию max(date) в df);
    reg    — L2-регуляризация att/dfn.
    """
    teams = list(team_list)
    idx = {t: i for i, t in enumerate(teams)}
    n_teams = len(teams)

    d = df.copy()
    hi = np.array([idx.get(t, -1) for t in d.home_team], dtype=np.int64)
    ai = np.array([idx.get(t, -1) for t in d.away_team], dtype=np.int64)
    keep = (hi >= 0) & (ai >= 0)
    d = d[keep]
    hi, ai = hi[keep], ai[keep]

    gh = d["score_home"].to_numpy(dtype=float)
    ga = d["score_away"].to_numpy(dtype=float)
    home_flag = (~d["neutral"].to_numpy(dtype=bool)).astype(float)
    home_adv_flag = home_flag

    if anchor is None:
        anchor = d["date"].max().to_pydatetime()
    delta = (pd.Timestamp(anchor) - pd.to_datetime(d["date"]))
    days = delta.dt.total_seconds().to_numpy(dtype=float) / 86400.0
    days = np.clip(days, 0.0, None)
    w = np.exp(-xi * days)

    mu = float(np.log(max(gh.mean(), 1e-6)))
    gamma = float(np.log(max(gh.sum(), 1e-6) / max(ga.sum(), 1e-6)))
    att = np.zeros(n_teams)
    dfn = np.zeros(n_teams)

    # Adam
    b1, b2, eps = 0.9, 0.999, 1e-8
    m_mu = v_mu = m_g = v_g = 0.0
    m_att = v_att = np.zeros(n_teams)
    m_dfn = v_dfn = np.zeros(n_teams)

    rng = np.random.default_rng(seed)
    att += rng.normal(0, 1e-3, n_teams)
    dfn += rng.normal(0, 1e-3, n_teams)

    ll_prev = -np.inf
    for it in range(1, iters + 1):
        lam_h = np.exp(np.clip(mu + gamma * home_adv_flag + att[hi] + dfn[ai], -10, 10))
        lam_a = np.exp(np.clip(mu + att[ai] + dfn[hi], -10, 10))
        lam_h = np.clip(lam_h, MIN_LAMBDA, MAX_LAMBDA)
        lam_a = np.clip(lam_a, MIN_LAMBDA, MAX_LAMBDA)

        res_h = gh - lam_h
        res_a = ga - lam_a

        g_mu = float(np.sum(w * (res_h + res_a)))
        g_g = float(np.sum(w * home_adv_flag * res_h))
        g_att = np.bincount(hi, weights=w * res_h, minlength=n_teams) \
            + np.bincount(ai, weights=w * res_a, minlength=n_teams) - reg * att
        g_dfn = np.bincount(ai, weights=w * res_h, minlength=n_teams) \
            + np.bincount(hi, weights=w * res_a, minlength=n_teams) - reg * dfn

        m_mu = b1 * m_mu + (1 - b1) * g_mu
        v_mu = b2 * v_mu + (1 - b2) * g_mu * g_mu
        m_g = b1 * m_g + (1 - b1) * g_g
        v_g = b2 * v_g + (1 - b2) * g_g * g_g
        m_att = b1 * m_att + (1 - b1) * g_att
        v_att = b2 * v_att + (1 - b2) * g_att * g_att
        m_dfn = b1 * m_dfn + (1 - b1) * g_dfn
        v_dfn = b2 * v_dfn + (1 - b2) * g_dfn * g_dfn

        bc1 = 1 - b1 ** it
        bc2 = 1 - b2 ** it
        step = lr * np.sqrt(bc2) / bc1
        mu += step * m_mu / (np.sqrt(v_mu) + eps)
        gamma += step * m_g / (np.sqrt(v_g) + eps)
        att += step * m_att / (np.sqrt(v_att) + eps)
        dfn += step * m_dfn / (np.sqrt(v_dfn) + eps)

        # центрирование для идентифицируемости
        att -= att.mean()
        dfn -= dfn.mean()
        mu = float(np.clip(mu, -5, 5))
        gamma = float(np.clip(gamma, -1.0, 1.0))

        if verbose and it % 250 == 0:
            ll = _weighted_ll(gh, ga, lam_h, lam_a, w, 0.0) - reg * (
                np.sum(att ** 2) + np.sum(dfn ** 2)) / 2
            print(f"  iter {it:5d}  mu={mu:.4f} gamma={gamma:.4f} ll={ll:.2f}")
            ll_prev = ll

    # финальные ожидаемые голы и rho
    lam_h = np.exp(np.clip(mu + gamma * home_adv_flag + att[hi] + dfn[ai], -10, 10))
    lam_a = np.exp(np.clip(mu + att[ai] + dfn[hi], -10, 10))
    lam_h = np.clip(lam_h, MIN_LAMBDA, MAX_LAMBDA)
    lam_a = np.clip(lam_a, MIN_LAMBDA, MAX_LAMBDA)

    best_rho, best_ll = 0.0, -np.inf
    for rho in np.linspace(-0.25, 0.25, 101):
        ll = _weighted_ll(gh, ga, lam_h, lam_a, w, float(rho))
        if ll > best_ll:
            best_ll, best_rho = ll, float(rho)

    ll_final = best_ll - reg * (np.sum(att ** 2) + np.sum(dfn ** 2)) / 2

    return {
        "mu": float(mu),
        "home_adv": float(gamma),
        "rho": float(best_rho),
        "att": {t: float(att[i]) for i, t in enumerate(teams)},
        "dfn": {t: float(dfn[i]) for i, t in enumerate(teams)},
        "teams": teams,
        "n_teams": n_teams,
        "n_matches": int(len(d)),
        "xi": float(xi),
        "reg": float(reg),
        "anchor": anchor.strftime("%Y-%m-%d") if hasattr(anchor, "strftime") else str(anchor)[:10],
        "weighted_ll": float(ll_final),
        "avg_goals": float((gh.sum() + ga.sum()) / len(d)),
    }


def expected_goals(model: dict, home: str, away: str, neutral: bool = False) -> tuple[float, float, str]:
    """Возвращает (λ_home, λ_away, source_note)."""
    att = model["att"]
    dfn = model["dfn"]
    known = model["teams"]
    note = []
    for t in (home, away):
        if t not in known:
            note.append(f"«{t}» нет в обучающих данных — взята средняя сила")
    ah = att.get(home, 0.0)
    dh = dfn.get(home, 0.0)
    aa = att.get(away, 0.0)
    da = dfn.get(away, 0.0)
    lam_h = np.exp(model["mu"] + (0.0 if neutral else model["home_adv"]) + ah + da)
    lam_a = np.exp(model["mu"] + aa + dh)
    lam_h = float(np.clip(lam_h, MIN_LAMBDA, MAX_LAMBDA))
    lam_a = float(np.clip(lam_a, MIN_LAMBDA, MAX_LAMBDA))
    return lam_h, lam_a, "; ".join(note)
