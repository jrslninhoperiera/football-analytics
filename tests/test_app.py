"""Тесты приложения. Запуск: python tests/test_app.py (без pytest)."""
from __future__ import annotations

import json
import math
import os
import sys
import tempfile

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import bets, data, dc, elo, model, report, stats  # noqa: E402

FAILS = []
CHECKS = 0


def check(cond, msg):
    global CHECKS
    CHECKS += 1
    if not cond:
        FAILS.append(msg)
        print(f"  FAIL: {msg}")


def approx(a, b, tol=1e-6):
    return abs(a - b) <= tol


print("== данные ==")
df = data.load_matches()
check(len(df) == 1105, f"1105 матчей, получено {len(df)}")
check(len(data.teams(df)) == 90, "90 команд")
check(df["match_id"].is_unique, "match_id уникальны")
check(int(df["neutral"].sum()) == 33, "33 нейтральных матча")
check((df["score_home"] >= 0).all(), "счёт не отрицательный")
check(int(df["season"].nunique()) == 8, "8 сезонов")

print("== Elo ==")
elo1 = elo.compute_elo(df)
elo2 = elo.compute_elo(df)
check(elo1["ratings"] == elo2["ratings"], "Elo детерминирован")
check(len(elo1["ratings"]) == 90, "рейтинг для каждой команды")
check(approx(elo.expected_score(1600, 1400, 0), 1 / (1 + 10 ** (-200 / 400))), "формула ожидаемого счёта")
check(elo.expected_score(1600, 1400, 45) > elo.expected_score(1600, 1400, 0), "домашнее преимущество повышает шансы")
check(len(elo1["pre"]) == len(df), "pre-match состояние для каждого матча")

print("== Dixon–Coles ==")
teams = data.teams(df)
m = dc.fit(df, teams, xi=0.002, reg=1.0, anchor=df["date"].max().to_pydatetime())
check(abs(sum(m["att"].values())) < 1e-6, "сумма атак ≈ 0")
check(abs(sum(m["dfn"].values())) < 1e-6, "сумма защит ≈ 0")
check(-1 < m["mu"] < 3, "mu разумна")
check(-0.5 < m["home_adv"] < 1.5, "home_adv разумен")
check(-0.25 <= m["rho"] <= 0.25, "rho в диапазоне")
check(len(m["att"]) == 90 and len(m["dfn"]) == 90, "параметры для всех команд")
lh, la, note = dc.expected_goals(m, "Real Madrid", "Bayern Munich", False)
check(0.02 <= lh <= 8 and 0.02 <= la <= 8, "ожидаемые голы в разумных пределах")
lh_n, la_n, _ = dc.expected_goals(m, "Real Madrid", "Bayern Munich", True)
check(lh_n < lh, "на нейтральном поле у хозяев меньше λ")

print("== матрица и рынки ==")
P = model.score_matrix(1.6, 1.1, 0.05)
check(approx(float(P.sum()), 1.0, 1e-9), "матрица нормирована")
check((P >= 0).all(), "нет отрицательных вероятностей")
mk = model.markets_from_matrix(P)
check(approx(sum(mk["1x2"].values()), 1.0, 1e-9), "1X2 суммируется в 1")
check(approx(mk["totals"]["over_2.5"] + mk["totals"]["under_2.5"], 1.0, 1e-9), "тотал 2.5 суммируется в 1")
check(approx(mk["btts"]["yes"] + mk["btts"]["no"], 1.0, 1e-9), "BTTS суммируется в 1")
check(mk["top_scores"][0]["p"] >= mk["top_scores"][1]["p"], "топ счетов отсортирован")
p_strong = model.score_matrix(2.5, 0.7, 0.05)
mk_s = model.markets_from_matrix(p_strong)
check(mk_s["1x2"]["H"] > 0.6, "сильный фаворит дома имеет > 60%")

print("== прогноз ==")
p_home = model.predict(m, elo1["ratings"], "Real Madrid", "Bayern Munich", False)
p_neut = model.predict(m, elo1["ratings"], "Real Madrid", "Bayern Munich", True)
check(approx(sum(p_home["prob"].values()), 1.0, 1e-9), "вероятности суммируются в 1")
check(p_home["prob"]["H"] > p_neut["prob"]["H"], "дома вероятность победы выше")
check(0 <= p_home["prob"]["D"] <= 1, "ничья в [0,1]")
check(len(p_home["top_scores"]) == 8, "8 вероятных счетов")
check(p_home["lambda_home"] > 0, "λ положительна")

print("== метрики качества ==")
y = np.array([0, 1, 2])
perfect = np.array([[1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]])
mm = model.metrics(y, perfect)
check(mm["logloss"] < 1e-6 and mm["accuracy"] == 1.0, "идеальный прогноз: logloss≈0, accuracy=1")
uniform = np.full((3, 3), 1 / 3)
mm_u = model.metrics(y, uniform)
check(approx(mm_u["logloss"], math.log(3), 1e-9), "равномерный прогноз: logloss=ln3")
check(approx(mm_u["rps"], 2 / 9, 1e-9), "равномерный прогноз: RPS=2/9")

print("== статистика ==")
prof = stats.team_profile(df, "Arsenal", elo1["ratings"].get("Arsenal"), 1,
                          m["att"].get("Arsenal"), m["dfn"].get("Arsenal"))
r = prof["record"]
check(r["n"] == r["W"] + r["D"] + r["L"], "W+D+L = число матчей")
check(sum(s["n"] for s in prof["seasons"]) == r["n"], "сумма матчей по сезонам = всего")
check(len(prof["form"]) <= 10 and len(prof["form"]) > 0, "форма 1..10 матчей")
check(abs(prof["home"]["n"] + prof["away"]["n"] - r["n"]) == 0, "дом+гости = всего")
check(0 <= prof["over25_pct"] <= 100, "процент ТБ в [0,100]")

g23 = stats.season_standings(df, "2023/24")
check(len(g23) == 8 and all(len(g["rows"]) == 4 for g in g23), "2023/24: 8 групп по 4")
g25 = stats.season_standings(df, "2025/26")
check(len(g25) == 1 and len(g25[0]["rows"]) == 36, "2025/26: одна таблица из 36")
check(all(r["P"] == r["W"] + r["D"] + r["L"] and r["Pts"] == 3 * r["W"] + r["D"] for r in g25[0]["rows"]), "в таблице согласованы И/В/Н/П и очки")

h = stats.head_to_head(df, "Real Madrid", "Bayern Munich")
h2 = stats.head_to_head(df, "Bayern Munich", "Real Madrid")
check(h["wins_a"] == h2["wins_b"] and h["wins_b"] == h2["wins_a"], "H2H симметричен")
check(h["n"] == h2["n"], "H2H: одинаковое число матчей")

print("== журнал ставок ==")
tmpdir = tempfile.mkdtemp()
path = os.path.join(tmpdir, "bets.csv")
rec = bets.add_bet(df, m, elo1["ratings"], match_date="2026-12-09", home="Arsenal",
                   away="Real Madrid", market="1X2", selection="A", odds=2.10, stake=500,
                   prob=0.45, path=path)
check(rec["status"] == "won", "ставка на гостей рассчитана как выигрыш")
check(approx(rec["profit"], 550.0), "профит = 500*(2.1-1)")
check(rec["model_prob"] is not None and 0 < rec["model_prob"] < 1, "сохранена вероятность модели")

rec2 = bets.add_bet(df, m, elo1["ratings"], match_date="2026-12-09", home="Arsenal",
                    away="Real Madrid", market="OU25", selection="under", odds=1.7, stake=300,
                    prob=0.3, path=path)
check(rec2["status"] == "lost", "ТМ 2.5 при счёте 2:4 проигрывает")

bets.add_bet(df, m, elo1["ratings"], match_date="2027-01-01", home="Arsenal",
             away="Real Madrid", market="BTTS", selection="yes", odds=1.5, stake=100, path=path)
mm = bets.metrics(path=path)
check(mm["n_total"] == 3 and mm["n_settled"] == 2 and mm["n_pending"] == 1, "счётчики ставок верны")
check(approx(mm["profit"], 550 + (-300), 1e-6), "профит суммируется")
check(approx(mm["roi"], (550 - 300) / 800, 2e-3), "ROI = профит / оборот")
check(mm["hit_rate"] == 0.5, "hit-rate = 1 из 2")
check(mm["calibration"]["n"] == 2, "калибровка по 2 ставкам с вероятностями")
check(mm["model_compare"]["n"] == 2, "сравнение с моделью по 2 ставкам")

settled = bets.manual_settle(3, "won", path=path)
check(settled["status"] == "won" and settled["profit"] is not None, "ручной расчёт ставки")

check(bets.parse_selection("1X2", "п1") == "H", "алиас п1 → H")
check(bets.parse_selection("1X2", "x") == "D", "алиас x → D")
check(bets.parse_selection("OU25", "тб") == "over", "алиас тб → over")
check(bets.parse_selection("BTTS", "да") == "yes", "алиас да → yes")
check(bets.parse_selection("CS", "2:1") == "2:1", "точный счёт")
sel = bets.selection_probability(m, elo1["ratings"], "Arsenal", "Real Madrid", "1X2", "H", False)
check(sel is not None and 0 < sel < 1, "вероятность выбора в (0,1)")

p = bets.selection_probability(m, elo1["ratings"], "Arsenal", "Real Madrid", "CS", "2:1", False)
check(p is None or 0 <= p <= 1, "вероятность точного счёта")

print("== отчёт ==")
payload = report.build_payload(df, m, elo1["ratings"])
for key in ("meta", "model", "elo", "teams", "matches", "profiles", "standings", "bets"):
    check(key in payload, f"payload содержит {key}")
check(len(payload["matches"]) == 1105, "все матчи в payload")
check(len(payload["profiles"]) == 90, "профили всех команд")
json.dumps(payload, ensure_ascii=False, allow_nan=False)
check(True, "payload сериализуется в JSON без NaN")

print("== лиги ==")
from app import leagues  # noqa: E402
from app import sync  # noqa: E402

reg = leagues.load_registry()
check(len(reg["leagues"]) >= 6, "в реестре минимум 6 лиг")
check(leagues.get_league("ucl") is not None, "лига ucl есть в реестре")
check(leagues.resolve_slug("ЛЧ") == "ucl", "резолв по короткому названию")
check(leagues.resolve_slug("epl") == "epl", "резолв по slug")
check(leagues.default_slug() in {lg["slug"] for lg in leagues.list_leagues()}, "лига по умолчанию из реестра")
check(os.path.exists(leagues.matches_path("ucl")), "файл матчей ucl существует")
df_ucl = data.load_league("ucl")
check(len(df_ucl) == len(df), "load_league(ucl) = load_matches()")
check(leagues.apply_alias("Bayern München") == "Bayern Munich", "алиас команды работает")

print("== парсинг ESPN ==")
fake_event = {
    "id": "12345",
    "date": "2026-12-05T15:00Z",
    "status": {"type": {"completed": True}},
    "competitions": [{
        "competitors": [
            {"homeAway": "home", "score": "3", "team": {"displayName": "Chelsea"}},
            {"homeAway": "away", "score": "0", "team": {"displayName": "Liverpool"}},
        ]
    }],
}
fake_summary = {
    "header": {"competitions": [{
        "neutralSite": False,
        "competitors": [
            {"homeAway": "home", "linescores": [{"displayValue": "2"}, {"displayValue": "3"}]},
            {"homeAway": "away", "linescores": [{"displayValue": "0"}, {"displayValue": "0"}]},
        ],
    }]},
    "gameInfo": {"venue": {"fullName": "Stamford Bridge"}},
    "boxscore": {"teams": [
        {"homeAway": "home", "statistics": [
            {"name": "possessionPct", "displayValue": "58.0"},
            {"name": "totalShots", "displayValue": "15"},
            {"name": "shotsOnTarget", "displayValue": "6"},
            {"name": "wonCorners", "displayValue": "7"},
            {"name": "foulsCommitted", "displayValue": "11"},
            {"name": "yellowCards", "displayValue": "1"},
            {"name": "redCards", "displayValue": "0"},
        ]},
        {"homeAway": "away", "statistics": [
            {"name": "possessionPct", "displayValue": "42.0"},
            {"name": "totalShots", "displayValue": "8"},
        ]},
    ]},
}
row = sync._parse_event("eng.1", fake_event, fake_summary, {}, "league")
check(row is not None, "событие ESPN распарсено")
check(row["home_team"] == "Chelsea" and row["away_team"] == "Liverpool", "команды верно")
check(row["score_home"] == 3 and row["score_away"] == 0, "счёт верно")
check(row["ht_score_home"] == 2 and row["ht_score_away"] == 0, "счёт по таймам верно")
check(row["possession_home"] == 58.0, "владение верно")
check(row["shots_home"] == 15 and row["shots_on_target_home"] == 6, "удары верно")
check(row["corners_home"] == 7 and row["fouls_away"] is None, "угловые/фолы верно (нет данных → None)")
check(row["venue"] == "Stamford Bridge", "стадион верно")
check(row["season"] == "2026/27", "сезон вычислен верно")

fake_neutral = json.loads(json.dumps(fake_event))
fake_summary_neutral = json.loads(json.dumps(fake_summary))
fake_summary_neutral["header"]["competitions"][0]["neutralSite"] = True
row_n = sync._parse_event("uefa.champions", fake_neutral, fake_summary_neutral, {}, "final")
check(row_n["venue"] == "neutral", "нейтральное поле определяется")

not_completed = json.loads(json.dumps(fake_event))
not_completed["status"]["type"]["completed"] = False
check(sync._parse_event("eng.1", not_completed, fake_summary, {}, "league") is None,
      "незавершённый матч пропускается")

print("== журнал по лигам ==")
bets_path = os.path.join(tmpdir, "bets_league.csv")
bets.add_bet(df, m, elo1["ratings"], match_date="2026-12-09", home="Arsenal",
             away="Real Madrid", market="1X2", selection="H", odds=2.0, stake=100,
             league="ucl", path=bets_path)
m_ucl = bets.metrics(path=bets_path, league="ucl")
m_epl = bets.metrics(path=bets_path, league="epl")
check(m_ucl["n_total"] == 1, "ставка попала в журнал ucl")
check(m_epl["n_total"] == 0, "фильтр по лиге работает")

print("== страница лиги ==")
page_path = os.path.join(tmpdir, "ucl.html")
leagues_list = leagues.list_leagues()
out = report.build_dashboard(df, m, elo1["ratings"], path=page_path,
                             league=leagues.get_league("ucl"), leagues=leagues_list)
html_text = open(out, encoding="utf-8").read()
check('class="active" href="ucl.html"' in html_text, "переключатель лиг содержит активную лигу")
check('href="epl.html"' in html_text, "переключатель лиг содержит другие лиги")
check("Лига чемпионов" in html_text, "название лиги в заголовке")

print()
print(f"Проверок: {CHECKS}, провалов: {len(FAILS)}")
if FAILS:
    print("ПРОВАЛЫ:")
    for f in FAILS:
        print("  -", f)
    sys.exit(1)
print("Все тесты пройдены ✓")
