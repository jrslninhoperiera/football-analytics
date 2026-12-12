"""Командный интерфейс приложения (несколько лиг).

Примеры:
    python -m app.cli build --league ucl
    python -m app.cli build-site                       # собрать dist/ по всем лигам
    python -m app.cli sync --all --days 7 --build      # докачать матчи и пересобрать
    python -m app.cli predict "Real Madrid" "Bayern Munich"
    python -m app.cli stats "Arsenal"
    python -m app.cli bet add --league ucl --date 2026-12-09 --home "Arsenal" --away "Real Madrid" \\
        --market 1X2 --selection A --odds 2.1 --stake 500 --prob 0.45
    python -m app.cli level
    python -m app.cli serve --host 0.0.0.0 --port 8765
"""
from __future__ import annotations

import argparse
import json
import logging
import os

import pandas as pd

from . import bets as bets_mod
from . import data as data_mod
from . import leagues as leagues_mod
from . import model as model_mod
from . import report as report_mod
from . import stats as stats_mod
from . import sync as sync_mod

log = logging.getLogger(__name__)
MIN_MATCHES_FOR_CV = 300


def _out(msg: str = "") -> None:
    print(msg, flush=True)


def _slug(args) -> str:
    return getattr(args, "league", None) or leagues_mod.default_slug()


def _load_matches(slug: str) -> pd.DataFrame:
    leagues_mod.ensure_league_data(slug)
    return data_mod.load_league(slug)


def _load_model(slug: str, auto_build: bool = True) -> tuple[dict, dict]:
    path = leagues_mod.model_path(slug)
    if os.path.exists(path):
        payload = model_mod.load_model(path)
        return payload["model"], payload["elo"]["ratings"]
    if not auto_build:
        raise SystemExit(f"Модель лиги «{slug}» не обучена. Выполни: python -m app.cli build --league {slug}")
    _out(f"Модель лиги «{slug}» не найдена — обучаю...")
    _rebuild_league(slug, do_cv=False)
    payload = model_mod.load_model(path)
    return payload["model"], payload["elo"]["ratings"]


def _rebuild_league(slug: str, do_cv: bool | None = None) -> tuple[dict, dict, dict | None]:
    df = _load_matches(slug)
    if df.empty:
        raise SystemExit(f"В лиге «{slug}» нет матчей — сначала добавь данные (sync / match add).")
    if do_cv is None:
        do_cv = len(df) >= MIN_MATCHES_FOR_CV
    model, elo, cv = model_mod.build_pipeline(df, do_cv=do_cv)
    model_mod.save_model(model, elo, path=leagues_mod.model_path(slug), cv=cv)
    return model, elo, cv


def _resolve(name: str, known: list[str]) -> str:
    r = data_mod.resolve_team(name, known)
    if r is None:
        sugg = data_mod.suggest_teams(name, known)
        raise SystemExit(f"Команда не найдена: «{name}». Похожие: {', '.join(sugg) or '—'}")
    return r


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def _num(x: float | None, digits: int = 2) -> str:
    return "—" if x is None else f"{x:.{digits}f}"


def _leagues_with_data() -> list[dict]:
    out = []
    for lg in leagues_mod.list_leagues():
        path = leagues_mod.matches_path(lg["slug"])
        if os.path.exists(path):
            try:
                df = data_mod.load_league(lg["slug"])
                if len(df) > 0:
                    out.append(lg)
            except Exception as exc:
                log.warning("Не удалось загрузить матчи лиги %s: %s", lg["slug"], exc)
                continue
    return out


# ---------------------------------------------------------------- модель и сайт

def cmd_build(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    lg = leagues_mod.get_league(slug) or {"name": slug}
    _out(f"Лига: {lg.get('name', slug)} ({slug}) — матчей: {len(df)}, команд: {len(data_mod.teams(df))}")
    model, _elo, cv = _rebuild_league(slug, do_cv=None if not args.no_cv else False)
    _out(f"Модель: mu={model['mu']:.3f}, home_adv={model['home_adv']:.3f}, "
         f"rho={model['rho']:.3f}, вес Elo={model['elo_weight']}")
    if cv:
        best = cv["summary"].get(str(cv["best_elo_weight"]))
        if best:
            _out(f"Кросс-валидация: logloss={best['logloss']:.4f}, RPS={best['rps']:.4f}, "
                 f"точность={best['accuracy'] * 100:.1f}% (n={best['n']})")
    _out(f"Сохранено: {leagues_mod.model_path(slug)}")


def _drop_league_artifacts(slug: str) -> None:
    """Удаляет модель и страницу лиги (например, если матчей стало слишком мало)."""
    import shutil
    model_dir = os.path.dirname(leagues_mod.model_path(slug))
    if os.path.isdir(model_dir):
        shutil.rmtree(model_dir, ignore_errors=True)
    page = leagues_mod.dashboard_path(slug)
    if os.path.exists(page):
        os.remove(page)


def cmd_build_site(args) -> None:
    leagues = _leagues_with_data()
    if not leagues:
        raise SystemExit("Нет ни одной лиги с данными. Сначала: sync / match add.")
    os.makedirs(leagues_mod.DIST_DIR, exist_ok=True)
    default = leagues_mod.default_slug()
    threshold = leagues_mod.MIN_MATCHES_FOR_PAGE

    prepared = []
    for lg in leagues:
        df = _load_matches(lg["slug"])
        if len(df) < threshold:
            _out(f"  … {lg['name']}: {len(df)} матчей — мало для страницы "
                 f"(нужно ≥ {threshold}), пропускаю")
            if lg["slug"] != default:
                _drop_league_artifacts(lg["slug"])
            continue
        prepared.append((lg, df))

    if not prepared:
        raise SystemExit(f"Нет лиг с достаточным числом матчей (≥ {threshold}).")

    pages = [lg for lg, _ in prepared]
    built = []
    for lg, df in prepared:
        slug = lg["slug"]
        try:
            model, elo, _cv = _rebuild_league(slug, do_cv=False)
            path = report_mod.build_dashboard(df, model, elo["ratings"], path=leagues_mod.dashboard_path(slug),
                                              league=lg, leagues=pages)
            built.append((slug, len(df), path))
            _out(f"  ✓ {lg['name']}: {len(df)} матчей → {path}")
        except Exception as exc:  # noqa: BLE001
            log.exception("Ошибка сборки лиги %s", slug)
            _out(f"  ✗ {lg.get('name', slug)}: {exc}")
    if any(slug == default for slug, _, _ in built):
        import shutil
        shutil.copyfile(leagues_mod.dashboard_path(default), leagues_mod.index_path())
        _out(f"Индекс: {leagues_mod.index_path()}")
    _out(f"Готово: {len(built)} лиг в {leagues_mod.DIST_DIR}")


def cmd_sync(args) -> None:
    if args.all:
        results = sync_mod.sync_all(days=args.days, with_stats=not args.no_stats, dry_run=args.dry_run)
    else:
        slug = _slug(args)
        results = [sync_mod.sync_league(slug, days=args.days, with_stats=not args.no_stats,
                                        dry_run=args.dry_run, start=args.start, end=args.end)]
    added_total = sum(r.get("added", 0) for r in results)
    if args.build and added_total and not args.dry_run:
        _out("\nПересобираю модели и страницы...")
        affected = {r["league"] for r in results if r.get("added")}
        for lg in _leagues_with_data():
            if lg["slug"] in affected or args.all:
                try:
                    _rebuild_league(lg["slug"], do_cv=False)
                    df = _load_matches(lg["slug"])
                    report_mod.build_dashboard(df, *_load_model(lg["slug"]),
                                               path=leagues_mod.dashboard_path(lg["slug"]),
                                               league=lg, leagues=_leagues_with_data())
                except Exception as exc:  # noqa: BLE001
                    log.exception("Ошибка пересборки лиги %s после sync", lg["slug"])
                    _out(f"  ✗ {lg['slug']}: {exc}")
        _out(f"Новых матчей: {added_total}")


def cmd_report(args) -> None:
    slug = _slug(args)
    lg = leagues_mod.get_league(slug) or {"slug": slug, "name": slug, "short": slug}
    model, elo = _load_model(slug)
    df = _load_matches(slug)
    leagues = [l for l in leagues_mod.list_leagues()
               if os.path.exists(leagues_mod.model_path(l["slug"]))] or [lg]
    if not any(l["slug"] == slug for l in leagues):
        leagues.append(lg)
    path = report_mod.build_dashboard(df, model, elo, path=leagues_mod.dashboard_path(slug),
                                      league=lg, leagues=leagues)
    if slug == leagues_mod.default_slug():
        import shutil
        shutil.copyfile(path, leagues_mod.index_path())
        path = leagues_mod.index_path()
    _out(f"Готово: {path}")
    _out("Открой файл в браузере (двойной клик).")


# ---------------------------------------------------------------- прогнозы и статистика

def cmd_predict(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    model, elo = _load_model(slug)
    known = data_mod.teams(df)
    home = _resolve(args.home, known)
    away = _resolve(args.away, known)
    p = model_mod.predict(model, elo, home, away, args.neutral)

    if args.json:
        _out(json.dumps({"home": home, "away": away, **{k: v for k, v in p.items() if k not in ("home", "away")}},
                        ensure_ascii=False, indent=2))
        return

    k = 54
    _out("=" * k)
    _out(f"  {home} — {away}" + ("   (нейтральное поле)" if args.neutral else ""))
    _out("=" * k)
    _out(f"  Elo: {p['elo_home']:.0f} vs {p['elo_away']:.0f}   "
         f"ожидаемый счёт Elo: {p['elo_expected']:.2f}")
    _out(f"  Ожидаемые голы (λ): {p['lambda_home']:.2f} : {p['lambda_away']:.2f}   "
         f"ожидаемый тотал: {p['expected_total']:.1f}")
    _out("")
    _out(f"  1X2:  П1 {_pct(p['prob']['H'])}   X {_pct(p['prob']['D'])}   П2 {_pct(p['prob']['A'])}")
    _out(f"        (только Dixon–Coles: {p['prob_dc']['H'] * 100:.1f} / "
         f"{p['prob_dc']['D'] * 100:.1f} / {p['prob_dc']['A'] * 100:.1f}; "
         f"только Elo: {p['prob_elo']['H'] * 100:.1f} / {p['prob_elo']['D'] * 100:.1f} / "
         f"{p['prob_elo']['A'] * 100:.1f})")
    _out("")
    dc = p["markets"]["double_chance"]
    _out(f"  Двойной шанс: 1X {_pct(dc['1X'])}   X2 {_pct(dc['X2'])}   12 {_pct(dc['12'])}")
    t = p["markets"]["totals"]
    _out(f"  Тоталы: ТБ1.5 {_pct(t['over_1.5'])} | ТБ2.5 {_pct(t['over_2.5'])} | "
         f"ТБ3.5 {_pct(t['over_3.5'])} | ТМ2.5 {_pct(t['under_2.5'])}")
    b = p["markets"]["btts"]
    _out(f"  Обе забьют: да {_pct(b['yes'])} / нет {_pct(b['no'])}")
    _out("")
    _out("  Вероятные счета:")
    for s in p["top_scores"][:5]:
        _out(f"    {s['score']:>4}  {s['p'] * 100:5.1f}%")
    if p["notes"]:
        _out("")
        for n in p["notes"]:
            _out(f"  ! {n}")
    _out("")
    _out("  Это ориентир, а не рекомендация к ставке.")


def cmd_stats(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    model, elo = _load_model(slug)
    known = data_mod.teams(df)
    team = _resolve(args.team, known)
    ranks = {t: i + 1 for i, t in enumerate(sorted(elo, key=lambda x: -elo[x]))}
    prof = stats_mod.team_profile(df, team, elo.get(team), ranks.get(team),
                                  model["att"].get(team), model["dfn"].get(team))

    _out("=" * 60)
    _out(f"  {team}")
    _out("=" * 60)
    _out(f"  Elo: {prof['elo']:.0f} (#{prof['elo_rank']} из {len(known)})   "
         f"атака: {prof['att']:+.2f}   защита: {prof['dfn']:+.2f}")
    r = prof["record"]
    _out(f"  Всего матчей: {r['n']}   {r['W']}-{r['D']}-{r['L']}   очков/матч: {r['ppg']}   "
         f"голы: {r['gf']}:{r['ga']} ({r['avg_for']:.2f} : {r['avg_against']:.2f})")
    h, a = prof["home"], prof["away"]
    _out(f"  Дома:  {h['W']}-{h['D']}-{h['L']}  голы {h['gf']}:{h['ga']}  очков/матч {h['ppg']}")
    _out(f"  В гостях: {a['W']}-{a['D']}-{a['L']}  голы {a['gf']}:{a['ga']}  очков/матч {a['ppg']}")
    _out(f"  ТБ2.5: {prof['over25_pct']}%   Обе забьют: {prof['btts_pct']}%   "
         f"Сухие: {prof['clean_sheet_pct']}%   Не забили: {prof['failed_to_score_pct']}%")
    av = prof["avg"]
    _out(f"  Средние: владение {_num(av['possession'])}%  удары {_num(av['shots'], 1)} "
         f"(в створ {_num(av['sot'], 1)})  угловые {_num(av['corners'], 1)}  "
         f"фолы {_num(av['fouls'], 1)}  жёлтые {_num(av['cards'], 1)}")
    _out(f"  Форма (последние 10): {prof['form_last10']}")
    _out("")
    _out("  Последние матчи:")
    for m in prof["form"][:8]:
        venue = "дом" if m["home"] else "гость"
        _out(f"    {m['date']}  {m['opponent']:<24} {m['score']:>4}  {m['result']}  ({venue}, {m['stage_ru']})")
    if prof["trends"]:
        _out("")
        _out("  Тренды:")
        for t in prof["trends"]:
            _out(f"    • {t}")
    _out("")
    _out("  По сезонам:")
    for s in prof["seasons"]:
        _out(f"    {s['season']}: {s['n']:>2} матчей  {s['W']}-{s['D']}-{s['L']}  "
             f"голы {s['gf']}:{s['ga']}")


def cmd_matches(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    known = data_mod.teams(df)
    sub = df
    if args.team:
        team = _resolve(args.team, known)
        sub = sub[(sub.home_team == team) | (sub.away_team == team)]
    if args.season:
        sub = sub[sub.season == args.season]
    if args.stage:
        sub = sub[sub.stage == args.stage]
    if args.query:
        q = args.query.lower()
        sub = sub[sub.home_team.str.lower().str.contains(q) | sub.away_team.str.lower().str.contains(q)]

    sub = sub.sort_values("date", ascending=False)
    if args.json:
        cols = ["season", "date", "stage", "home_team", "away_team", "score_home", "score_away",
                "venue", "possession_home", "possession_away", "shots_home", "shots_away",
                "shots_on_target_home", "shots_on_target_away", "corners_home", "corners_away",
                "fouls_home", "fouls_away", "yellow_cards_home", "yellow_cards_away",
                "red_cards_home", "red_cards_away"]
        sub = sub.assign(date=sub.date.dt.strftime("%Y-%m-%d"))
        _out(sub[cols].head(args.limit).to_json(orient="records", force_ascii=False, indent=1))
        return

    _out(f"Матчей: {len(sub)} (показаны {min(args.limit, len(sub))})")
    for row in sub.head(args.limit).itertuples(index=False):
        _out(f"  {row.date:%Y-%m-%d}  {row.stage:<8}  {row.home_team:<24} {row.score_home}:{row.score_away}  "
             f"{row.away_team:<24}  {row.venue}")


def cmd_h2h(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    known = data_mod.teams(df)
    a = _resolve(args.team_a, known)
    b = _resolve(args.team_b, known)
    h = stats_mod.head_to_head(df, a, b)
    _out("=" * 60)
    _out(f"  {a} vs {b}")
    _out("=" * 60)
    if h["n"] == 0:
        _out("  Матчей между командами в базе нет.")
        return
    _out(f"  Матчей: {h['n']}   {a}: {h['wins_a']} побед   ничьих: {h['draws']}   {b}: {h['wins_b']}")
    _out(f"  Голы: {a} {h['goals_a']} — {h['goals_b']} {b}   средний тотал: {h['avg_total']}")
    _out("")
    for g in h["games"]:
        _out(f"    {g['date']}  {g['home']:<24} {g['score']}  {g['away']:<24} ({g['season']}, {g['stage']})")


def cmd_compare(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    model, elo = _load_model(slug)
    known = data_mod.teams(df)
    a = _resolve(args.team_a, known)
    b = _resolve(args.team_b, known)
    ranks = {t: i + 1 for i, t in enumerate(sorted(elo, key=lambda x: -elo[x]))}
    pa = stats_mod.team_profile(df, a, elo.get(a), ranks.get(a), model["att"].get(a), model["dfn"].get(a))
    pb = stats_mod.team_profile(df, b, elo.get(b), ranks.get(b), model["att"].get(b), model["dfn"].get(b))

    def line(label, x, y, fmt="{:.2f}"):
        _out(f"  {label:<28} {fmt.format(x) if x is not None else '—':>14} {fmt.format(y) if y is not None else '—':>14}")

    _out("=" * 74)
    _out(f"  {'':28} {a:>14} {b:>14}")
    _out("=" * 74)
    line("Elo", pa["elo"], pb["elo"])
    line("Атака", pa["att"], pb["att"], "{:+.2f}")
    line("Защита", pa["dfn"], pb["dfn"], "{:+.2f}")
    line("Матчей", pa["record"]["n"], pb["record"]["n"], "{:.0f}")
    line("Очков/матч", pa["record"]["ppg"], pb["record"]["ppg"])
    line("Голов за матч", pa["record"]["avg_for"], pb["record"]["avg_for"])
    line("Пропущено/матч", pa["record"]["avg_against"], pb["record"]["avg_against"])
    line("ТБ2.5, %", pa["over25_pct"], pb["over25_pct"], "{:.1f}")
    line("Обе забьют, %", pa["btts_pct"], pb["btts_pct"], "{:.1f}")
    line("Сухих матчей, %", pa["clean_sheet_pct"], pb["clean_sheet_pct"], "{:.1f}")
    line("Владение, %", pa["avg"]["possession"], pb["avg"]["possession"])
    line("Удары", pa["avg"]["shots"], pb["avg"]["shots"])
    line("Удары в створ", pa["avg"]["sot"], pb["avg"]["sot"])
    _out()
    h = stats_mod.head_to_head(df, a, b)
    if h["n"]:
        _out(f"  H2H: {h['n']} матчей, {a} {h['wins_a']} — {h['draws']} ничьих — {h['wins_b']} {b}")


def cmd_table(args) -> None:
    slug = _slug(args)
    df = _load_matches(slug)
    season = args.season or (df["season"].max() if len(df) else None)
    if season is None:
        raise SystemExit("Нет данных.")
    groups = stats_mod.season_standings(df, season)
    if not groups:
        _out(f"Для сезона {season} таблицы нет (нет матчей групповой/лиговой стадии).")
        return
    _out(f"Сезон {season}")
    for g in groups:
        _out("")
        _out(f"  {g['title']}")
        _out(f"  {'#':>2}  {'Команда':<26} {'И':>2} {'В':>2} {'Н':>2} {'П':>2} "
             f"{'З':>3} {'Пр':>3} {'Р':>4} {'О':>3}")
        for r in g["rows"]:
            _out(f"  {r['pos']:>2}  {r['team']:<26} {r['P']:>2} {r['W']:>2} {r['D']:>2} {r['L']:>2} "
                 f"{r['GF']:>3} {r['GA']:>3} {r['GD']:>+4} {r['Pts']:>3}")


def cmd_ratings(args) -> None:
    slug = _slug(args)
    model, elo = _load_model(slug)
    rows = sorted(elo.items(), key=lambda kv: -kv[1])
    _out(f"  {'#':>3}  {'Команда':<26} {'Elo':>6} {'Атака':>7} {'Защита':>7}")
    for i, (team, rating) in enumerate(rows[:args.top], start=1):
        _out(f"  {i:>3}  {team:<26} {rating:>6.0f} {model['att'].get(team, 0):>+7.2f} "
             f"{model['dfn'].get(team, 0):>+7.2f}")


# ---------------------------------------------------------------- ставки

def cmd_bet(args) -> None:
    if args.action == "add":
        slug = _slug(args)
        df = _load_matches(slug)
        model, elo = _load_model(slug)
        rec = bets_mod.add_bet(
            df, model, elo, league=slug,
            match_date=args.date, home=args.home, away=args.away,
            market=args.market, selection=args.selection,
            odds=args.odds, stake=args.stake, prob=args.prob,
            neutral=args.neutral, note=args.note or "",
        )
        _out(f"Ставка #{rec['id']} добавлена ({slug}): {rec['home_team']} — {rec['away_team']}, "
             f"{rec['market']} / {rec['selection']}, коэф. {rec['odds']}, сумма {rec['stake']}")
        if rec.get("model_prob") is not None:
            _out(f"  Вероятность модели: {rec['model_prob'] * 100:.1f}% (справедливый коэф. {rec['model_fair']})")
        if rec["status"] == "pending":
            _out("  Статус: ожидает результата.")
        else:
            _out(f"  Матч уже сыгран → статус: {rec['status']}, профит: {rec['profit']}")
    elif args.action == "list":
        _settle_all()
        m = bets_mod.metrics(league=getattr(args, "league", None))
        rows = m["settled_list"] + m["pending_list"]
        rows.sort(key=lambda r: -int(r["id"]))
        if not rows:
            _out("Ставок пока нет.")
            return
        for r in rows:
            prob = f"{r['prob'] * 100:.0f}%" if pd.notna(r.get("prob")) else "—"
            mp = f"{r['model_prob'] * 100:.0f}%" if pd.notna(r.get("model_prob")) else "—"
            prof = r.get("profit")
            prof_s = f"{prof:+.0f}" if pd.notna(prof) else ""
            _out(f"  #{int(r['id']):>3}  [{r.get('league', 'ucl')}]  {r['match_date']}  "
                 f"{r['home_team']} — {r['away_team']}  {r['market']}/{r['selection']}  @{r['odds']}  {r['stake']}  "
                 f"твоя p={prob} модель p={mp}  {r['status']}  {prof_s}")
        _out("")
        _out(f"Итог: {m['n_settled']} рассчитанных, {m['n_pending']} ожидает. "
             f"Профит: {m['profit']:+.2f} (ROI {_pct(m['roi'])})" if m['n_settled'] else "Итог: пока нет рассчитанных ставок.")
    elif args.action == "settle":
        rec = bets_mod.manual_settle(args.id, args.result)
        _out(f"Ставка #{rec['id']} → {rec['status']}, профит {rec['profit']:+.2f}")
    elif args.action == "settle-pending":
        n = _settle_all()
        _out(f"Рассчитано ставок: {n}")


def _settle_all() -> int:
    matches = {}
    for lg in leagues_mod.list_leagues():
        path = leagues_mod.matches_path(lg["slug"])
        if os.path.exists(path):
            try:
                matches[lg["slug"]] = data_mod.load_league(lg["slug"])
            except Exception as exc:
                log.warning("Не удалось загрузить матчи лиги %s для расчёта ставок: %s", lg["slug"], exc)
                continue
    return bets_mod.settle_pending(matches)


def cmd_level(args) -> None:
    _settle_all()
    m = bets_mod.metrics(league=getattr(args, "league", None))
    _out("=" * 62)
    _out("  ТВОЙ УРОВЕНЬ АНАЛИЗА")
    _out("=" * 62)
    if m["n_settled"] == 0:
        _out(f"  Ставок: {m['n_total']}, рассчитанных: 0, ожидает: {m['n_pending']}")
        _out("  Добавь ставки: python -m app.cli bet add ...")
        return
    _out(f"  Рассчитано ставок: {m['n_settled']}   (в ожидании: {m['n_pending']}, возврат: {m['n_void']})")
    _out(f"  Побед: {m['wins']}   поражений: {m['losses']}   hit-rate: {_pct(m['hit_rate'])}")
    _out(f"  Поставлено: {m['staked']:.2f}   возвращено: {m['returned']:.2f}   профит: {m['profit']:+.2f}")
    _out(f"  ROI: {_pct(m['roi'])}   средний коэффициент: {m['avg_odds']}")
    if m["claimed_ev"] is not None:
        _out(f"  Средний заявленный EV (по твоим вероятностям): {m['claimed_ev'] * 100:+.1f}%")
    _out("")
    if m["by_market"]:
        _out("  По рынкам:")
        for mk, v in sorted(m["by_market"].items(), key=lambda kv: -kv[1]["n"]):
            _out(f"    {mk:<6} n={v['n']:<3} побед={v['wins']:<3} hit={v['hit_rate'] * 100:5.1f}%  "
                 f"профит={v['profit']:+8.2f}  ROI={_pct(v['roi'])}")
        _out("")
    if m["calibration"].get("n"):
        c = m["calibration"]
        _out(f"  Калибровка твоих вероятностей (n={c['n']}):")
        _out(f"    заявленная средняя вероятность: {c['avg_prob'] * 100:.1f}%, "
             f"фактическая частота: {c['actual_rate'] * 100:.1f}%")
        _out(f"    Brier: {c['brier']:.4f}   LogLoss: {c['logloss']:.4f}")
        for b in c["bins"]:
            _out(f"    {b['range']:<8} n={b['n']:<3} p(сред)={b['avg_prob'] * 100:5.1f}%  "
                 f"факт={b['actual_rate'] * 100:5.1f}%")
        _out("")
    mc = m["model_compare"]
    if mc.get("n"):
        _out(f"  Сравнение с моделью на твоих выборах (n={mc['n']}):")
        _out(f"    Brier:    ты {mc['brier_user']:.4f}  |  модель {mc['brier_model']:.4f}")
        _out(f"    LogLoss:  ты {mc['logloss_user']:.4f}  |  модель {mc['logloss_model']:.4f}")
        _out("")
    _out(f"  Вывод: {m['verdict']}")
    _out("")
    _out("  Внимание: это твоя личная статистика, а не гарантия будущих результатов.")


# ---------------------------------------------------------------- данные

def cmd_match_add(args) -> None:
    slug = _slug(args)
    path = leagues_mod.ensure_league_data(slug)
    raw = pd.read_csv(path)
    known = data_mod.teams(_load_matches(slug))
    home = _resolve(args.home, known) if known else args.home.strip()
    away = _resolve(args.away, known) if known else args.away.strip()
    stage = args.stage
    if stage not in data_mod.STAGE_WEIGHTS:
        raise SystemExit(f"Стадия должна быть одной из: {', '.join(data_mod.STAGE_WEIGHTS)}")
    date = pd.Timestamp(args.date)
    if ((raw["date"] == date.strftime("%Y-%m-%d")) &
            (raw["home_team"] == home) & (raw["away_team"] == away)).any():
        raise SystemExit("Такой матч уже есть в базе (дата + команды).")

    row = {c: "" for c in leagues_mod.MATCH_COLUMNS}
    row.update({
        "season": args.season or (raw["season"].iloc[-1] if len(raw) else ""),
        "date": date.strftime("%Y-%m-%d"),
        "stage": stage,
        "home_team": home,
        "away_team": away,
        "score_home": int(args.score_home),
        "score_away": int(args.score_away),
        "ht_score_home": "" if args.ht_home is None else int(args.ht_home),
        "ht_score_away": "" if args.ht_away is None else int(args.ht_away),
        "venue": "neutral" if args.neutral else (args.venue or ""),
    })
    raw = pd.concat([raw, pd.DataFrame([row])], ignore_index=True)
    raw[leagues_mod.MATCH_COLUMNS].to_csv(path, index=False, encoding="utf-8")
    _out(f"Матч добавлен в {slug}: {date:%Y-%m-%d} {home} {args.score_home}:{args.score_away} {away}")
    if args.rebuild:
        _out("Переобучаю модель...")
        _rebuild_league(slug, do_cv=False)
        _out("Готово. Для страницы: python -m app.cli report --league " + slug)


def cmd_dedupe(args) -> None:
    slugs = [lg["slug"] for lg in leagues_mod.list_leagues()] if args.all else [_slug(args)]
    total = 0
    for slug in slugs:
        try:
            total += sync_mod.dedupe_csv(slug, verbose=True)
        except Exception as exc:  # noqa: BLE001
            log.exception("Ошибка дедупликации лиги %s", slug)
            _out(f"[{slug}] ошибка: {exc}")
    _out(f"Итого удалено дублей: {total}")


def cmd_serve(args) -> None:
    from . import server as server_mod
    server_mod.serve(host=args.host, port=args.port, token=args.token)


def cmd_leagues(args) -> None:
    _out(f"  {'slug':<12} {'название':<30} {'матчей':>7}  модель")
    for lg in leagues_mod.list_leagues():
        try:
            n = len(data_mod.load_league(lg["slug"]))
        except Exception as exc:
            log.warning("Не удалось прочитать матчи лиги %s: %s", lg["slug"], exc)
            n = 0
        has_model = "да" if os.path.exists(leagues_mod.model_path(lg["slug"])) else "—"
        _out(f"  {lg['slug']:<12} {lg['name']:<30} {n:>7}  {has_model}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="app.cli", description="Футбол: статистика, вероятности, уровень анализа")
    sub = parser.add_subparsers(dest="cmd", required=True)

    def add_league(p):
        p.add_argument("--league", "-l", default=None, help="slug лиги (ucl, epl, ...)")

    p = sub.add_parser("build", help="обучить модель лиги")
    add_league(p)
    p.add_argument("--no-cv", action="store_true")
    p.set_defaults(func=cmd_build)

    p = sub.add_parser("build-site", help="собрать dist/ для всех лиг")
    p.set_defaults(func=cmd_build_site)

    p = sub.add_parser("sync", help="докачать матчи из ESPN")
    add_league(p)
    p.add_argument("--all", action="store_true", help="все лиги из реестра")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--no-stats", action="store_true")
    p.add_argument("--build", action="store_true", help="пересобрать модели и страницы после синхронизации")
    p.add_argument("--from", dest="start", default=None, help="начало периода YYYY-MM-DD (для докачки истории)")
    p.add_argument("--to", dest="end", default=None, help="конец периода YYYY-MM-DD")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("predict", help="прогноз на матч")
    add_league(p)
    p.add_argument("home")
    p.add_argument("away")
    p.add_argument("--neutral", action="store_true", help="нейтральное поле")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_predict)

    p = sub.add_parser("stats", help="профиль команды")
    add_league(p)
    p.add_argument("team")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("matches", help="список матчей")
    add_league(p)
    p.add_argument("--team")
    p.add_argument("--season")
    p.add_argument("--stage")
    p.add_argument("--query")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_matches)

    p = sub.add_parser("h2h", help="личные встречи")
    add_league(p)
    p.add_argument("team_a")
    p.add_argument("team_b")
    p.set_defaults(func=cmd_h2h)

    p = sub.add_parser("compare", help="сравнить две команды")
    add_league(p)
    p.add_argument("team_a")
    p.add_argument("team_b")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("table", help="таблицы сезона")
    add_league(p)
    p.add_argument("--season")
    p.set_defaults(func=cmd_table)

    p = sub.add_parser("ratings", help="рейтинги команд")
    add_league(p)
    p.add_argument("--top", type=int, default=30)
    p.set_defaults(func=cmd_ratings)

    p = sub.add_parser("leagues", help="список лиг проекта")
    p.set_defaults(func=cmd_leagues)

    p = sub.add_parser("bet", help="журнал ставок")
    bsub = p.add_subparsers(dest="action", required=True)
    pa = bsub.add_parser("add", help="добавить ставку")
    add_league(pa)
    pa.add_argument("--date", required=True)
    pa.add_argument("--home", required=True)
    pa.add_argument("--away", required=True)
    pa.add_argument("--market", required=True, help="1X2 | OU15 | OU25 | OU35 | BTTS | CS")
    pa.add_argument("--selection", required=True)
    pa.add_argument("--odds", type=float, required=True)
    pa.add_argument("--stake", type=float, required=True)
    pa.add_argument("--prob", type=float, default=None, help="твоя оценка вероятности, 0..1")
    pa.add_argument("--neutral", action="store_true")
    pa.add_argument("--note", default="")
    pa.set_defaults(func=cmd_bet)
    pl = bsub.add_parser("list", help="список ставок")
    add_league(pl)
    pl.set_defaults(func=cmd_bet)
    ps = bsub.add_parser("settle", help="рассчитать вручную")
    ps.add_argument("--id", type=int, required=True)
    ps.add_argument("--result", required=True, help="won | lost | void")
    ps.set_defaults(func=cmd_bet)
    psp = bsub.add_parser("settle-pending", help="рассчитать все возможные")
    psp.set_defaults(func=cmd_bet)

    p = sub.add_parser("level", help="оценка твоего уровня анализа")
    add_league(p)
    p.set_defaults(func=cmd_level)

    p = sub.add_parser("match", help="добавить сыгранный матч вручную")
    add_league(p)
    p.add_argument("--date", required=True)
    p.add_argument("--home", required=True)
    p.add_argument("--away", required=True)
    p.add_argument("--score-home", type=int, required=True, dest="score_home")
    p.add_argument("--score-away", type=int, required=True, dest="score_away")
    p.add_argument("--ht-home", type=int, default=None, dest="ht_home")
    p.add_argument("--ht-away", type=int, default=None, dest="ht_away")
    p.add_argument("--stage", required=True,
                   help="group | league | ko_playoff | r16 | qf | sf | final")
    p.add_argument("--season", default=None)
    p.add_argument("--venue", default=None)
    p.add_argument("--neutral", action="store_true")
    p.add_argument("--rebuild", action="store_true")
    p.set_defaults(func=cmd_match_add)

    p = sub.add_parser("report", help="сгенерировать HTML-страницу лиги")
    add_league(p)
    p.set_defaults(func=cmd_report)

    p = sub.add_parser("dedupe", help="удалить дубли матчей (разные написания команд)")
    add_league(p)
    p.add_argument("--all", action="store_true")
    p.set_defaults(func=cmd_dedupe)

    p = sub.add_parser("serve", help="локальный сервер (все лиги, форма ставок)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--token", default=None, help="токен для POST /api/bet (или env BET_TOKEN)")
    p.set_defaults(func=cmd_serve)

    logging.basicConfig(level=logging.INFO, format="[%(levelname)s] %(name)s: %(message)s")
    args = parser.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
