"""Dixon–Coles: оценка атаки/защиты команд и вероятностей счёта.

Модель ожидаемых голов:
    λ_home = exp(mu + gamma * is_home + att[home] + dfn[away])
    λ_away = exp(mu + att[away] + dfn[home])
где att — сила атаки, dfn — слабость обороны, gamma — домашнее преимущество.
Матчи взвешиваются по времени (свежие важнее), плюс L2-регуляризация на att/dfn,
чтобы команды с 1–2 матчами не получали экстремальных оценок.

Дополнительно оценивается rho — поправка на низкие счета (0:0, 1:0, 0:1, 1:1).

Оптимизация: L-BFGS-B (если установлен scipy) или Adam на numpy с остановкой
по сходимости лог-правдоподобия.
"""
from __future__ import annotations

import math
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


def _tau_vec(gh: np.ndarray, ga: np.ndarray, lam_h: np.ndarray, lam_a: np.ndarray, rho: float) -> np.ndarray:
    """Векторизованная поправка Диксона–Коулза τ для массива матчей."""
    t = np.ones_like(lam_h, dtype=float)
    m00 = (gh == 0) & (ga == 0)
    m01 = (gh == 0) & (ga == 1)
    m10 = (gh == 1) & (ga == 0)
    m11 = (gh == 1) & (ga == 1)
    t = np.where(m00, 1.0 - lam_h * lam_a * rho, t)
    t = np.where(m01, 1.0 + lam_h * rho, t)
    t = np.where(m10, 1.0 + lam_a * rho, t)
    t = np.where(m11, 1.0 - rho, t)
    return np.maximum(t, 1e-8)


def _lgamma_arr(vals: np.ndarray) -> np.ndarray:
    return np.fromiter((math.lgamma(float(x) + 1.0) for x in vals), dtype=float, count=len(vals))


def _poisson_ll(gh: np.ndarray, ga: np.ndarray, lam_h: np.ndarray, lam_a: np.ndarray,
                w: np.ndarray, lg_h: np.ndarray | None = None, lg_a: np.ndarray | None = None) -> float:
    if lg_h is None:
        lg_h = _lgamma_arr(gh)
    if lg_a is None:
        lg_a = _lgamma_arr(ga)
    return float(np.sum(w * (gh * np.log(lam_h) - lam_h - lg_h + ga * np.log(lam_a) - lam_a - lg_a)))


def _weighted_ll(gh, ga, lam_h, lam_a, w, rho) -> float:
    gh_a = np.asarray(gh, dtype=float)
    ga_a = np.asarray(ga, dtype=float)
    lh_a = np.asarray(lam_h, dtype=float)
    la_a = np.asarray(lam_a, dtype=float)
    w_a = np.asarray(w, dtype=float)
    base = _poisson_ll(gh_a, ga_a, lh_a, la_a, w_a)
    if rho == 0.0:
        return base
    tau = _tau_vec(gh_a, ga_a, lh_a, la_a, float(rho))
    return float(base + np.sum(w_a * np.log(tau)))


def _fit_scipy(hi: np.ndarray, ai: np.ndarray, gh: np.ndarray, ga: np.ndarray,
               home_flag: np.ndarray, w: np.ndarray, n_teams: int, reg: float,
               mu0: float, gamma0: float, att0: np.ndarray, dfn0: np.ndarray):
    from scipy.optimize import minimize

    x0 = np.concatenate([[mu0, gamma0], att0, dfn0])
    lg_h = _lgamma_arr(gh)
    lg_a = _lgamma_arr(ga)

    def obj_and_grad(x: np.ndarray):
        mu = x[0]
        gamma = x[1]
        att = x[2:2 + n_teams]
        dfn = x[2 + n_teams:]
        lam_h = np.clip(np.exp(np.clip(mu + gamma * home_flag + att[hi] + dfn[ai], -10, 10)), MIN_LAMBDA, MAX_LAMBDA)
        lam_a = np.clip(np.exp(np.clip(mu + att[ai] + dfn[hi], -10, 10)), MIN_LAMBDA, MAX_LAMBDA)
        ll = _poisson_ll(gh, ga, lam_h, lam_a, w, lg_h, lg_a) - 0.5 * reg * (np.sum(att ** 2) + np.sum(dfn ** 2))
        res_h = gh - lam_h
        res_a = ga - lam_a
        g_mu = float(np.sum(w * (res_h + res_a)))
        g_g = float(np.sum(w * home_flag * res_h))
        g_att = np.bincount(hi, weights=w * res_h, minlength=n_teams) + np.bincount(ai, weights=w * res_a, minlength=n_teams) - reg * att
        g_dfn = np.bincount(ai, weights=w * res_h, minlength=n_teams) + np.bincount(hi, weights=w * res_a, minlength=n_teams) - reg * dfn
        grad = np.concatenate([[g_mu, g_g], g_att, g_dfn])
        return -ll, -grad

    bounds = [(-5.0, 5.0), (-1.0, 1.0)] + [(None, None)] * (2 * n_teams)
    res = minimize(obj_and_grad, x0, method="L-BFGS-B", jac=True, bounds=bounds)
    x = res.x
    att = x[2:2 + n_teams] - x[2:2 + n_teams].mean()
    dfn = x[2 + n_teams:] - x[2 + n_teams:].mean()
    return float(x[0]), float(x[1]), att, dfn


def _fit_adam(hi: np.ndarray, ai: np.ndarray, gh: np.ndarray, ga: np.ndarray,
              home_flag: np.ndarray, w: np.ndarray, n_teams: int, reg: float,
              mu: float, gamma: float, att: np.ndarray, dfn: np.ndarray,
              iters: int, lr: float, tol: float, verbose: bool):
    b1, b2, eps = 0.9, 0.999, 1e-8
    m_mu = v_mu = m_g = v_g = 0.0
    m_att = v_att = np.zeros(n_teams)
    m_dfn = v_dfn = np.zeros(n_teams)

    lg_h = _lgamma_arr(gh)
    lg_a = _lgamma_arr(ga)
    prev_ll = -np.inf
    check_every = 50
    min_iters = min(200, iters)

    for it in range(1, iters + 1):
        lam_h = np.clip(np.exp(np.clip(mu + gamma * home_flag + att[hi] + dfn[ai], -10, 10)), MIN_LAMBDA, MAX_LAMBDA)
        lam_a = np.clip(np.exp(np.clip(mu + att[ai] + dfn[hi], -10, 10)), MIN_LAMBDA, MAX_LAMBDA)

        res_h = gh - lam_h
        res_a = ga - lam_a

        g_mu = float(np.sum(w * (res_h + res_a)))
        g_g = float(np.sum(w * home_flag * res_h))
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
        step = lr * math.sqrt(bc2) / bc1
        mu += step * m_mu / (math.sqrt(v_mu) + eps)
        gamma += step * m_g / (math.sqrt(v_g) + eps)
        att += step * m_att / (np.sqrt(v_att) + eps)
        dfn += step * m_dfn / (np.sqrt(v_dfn) + eps)

        # центрирование для идентифицируемости
        att -= att.mean()
        dfn -= dfn.mean()
        mu = float(np.clip(mu, -5, 5))
        gamma = float(np.clip(gamma, -1.0, 1.0))

        if it % check_every == 0:
            ll = _poisson_ll(gh, ga, lam_h, lam_a, w, lg_h, lg_a) - 0.5 * reg * (
                float(np.sum(att ** 2)) + float(np.sum(dfn ** 2)))
            if verbose and it % 250 == 0:
                print(f"  iter {it:5d}  mu={mu:.4f} gamma={gamma:.4f} ll={ll:.2f}")
            if it >= min_iters and abs(ll - prev_ll) < tol:
                break
            prev_ll = ll

    return mu, gamma, att, dfn


def fit(df: pd.DataFrame, team_list: list[str], xi: float = 0.002,
        reg: float = 1.0, anchor: datetime | None = None,
        iters: int = 2500, lr: float = 0.05, seed: int = 0,
        tol: float = 1e-6, use_scipy: bool = True,
        verbose: bool = False) -> dict:
    """Оценивает параметры модели по матчам df.

    xi        — коэффициент затухания по времени (0 = все матчи равны);
    anchor    — дата «сейчас» для взвешивания (по умолчанию max(date) в df);
    reg       — L2-регуляризация att/dfn;
    tol       — порог остановки Adam по изменению лог-правдоподобия;
    use_scipy — использовать L-BFGS-B из scipy, если пакет установлен.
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

    anchor_ts = pd.Timestamp(anchor) if anchor is not None else pd.Timestamp(d["date"].max())
    delta = anchor_ts - pd.to_datetime(d["date"])
    days = np.clip(delta.dt.total_seconds().to_numpy(dtype=float) / 86400.0, 0.0, None)
    w = np.exp(-xi * days)

    mu = float(np.log(max(gh.mean(), 1e-6)))
    gamma = float(np.log(max(gh.sum(), 1e-6) / max(ga.sum(), 1e-6)))
    rng = np.random.default_rng(seed)
    att = rng.normal(0, 1e-3, n_teams)
    dfn = rng.normal(0, 1e-3, n_teams)

    fitted_with_scipy = False
    if use_scipy:
        try:
            mu, gamma, att, dfn = _fit_scipy(hi, ai, gh, ga, home_flag, w, n_teams, reg, mu, gamma, att, dfn)
            fitted_with_scipy = True
        except ImportError:
            pass
    if not fitted_with_scipy:
        mu, gamma, att, dfn = _fit_adam(
            hi, ai, gh, ga, home_flag, w, n_teams, reg, mu, gamma, att, dfn, iters, lr, tol, verbose
        )

    # финальные ожидаемые голы и векторизованный подбор rho
    lam_h = np.clip(np.exp(np.clip(mu + gamma * home_flag + att[hi] + dfn[ai], -10, 10)), MIN_LAMBDA, MAX_LAMBDA)
    lam_a = np.clip(np.exp(np.clip(mu + att[ai] + dfn[hi], -10, 10)), MIN_LAMBDA, MAX_LAMBDA)

    base_ll = _poisson_ll(gh, ga, lam_h, lam_a, w)
    low_mask = (gh <= 1) & (ga <= 1)
    gh_low, ga_low = gh[low_mask], ga[low_mask]
    lh_low, la_low, w_low = lam_h[low_mask], lam_a[low_mask], w[low_mask]

    best_rho, best_ll = 0.0, -np.inf
    for rho in np.linspace(-0.25, 0.25, 101):
        rho_f = float(rho)
        ll = base_ll + float(np.sum(w_low * np.log(_tau_vec(gh_low, ga_low, lh_low, la_low, rho_f))))
        if ll > best_ll:
            best_ll, best_rho = ll, rho_f

    ll_final = best_ll - 0.5 * reg * (float(np.sum(att ** 2)) + float(np.sum(dfn ** 2)))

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
        "anchor": anchor_ts.strftime("%Y-%m-%d"),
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
