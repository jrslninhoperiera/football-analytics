"""Pytest-набор тестов приложения Football Analytics."""
from __future__ import annotations

import json
import os
import threading
import urllib.error
import urllib.request

import numpy as np
import pytest

from app import bets, data, dc, elo, leagues, model, report, server, stats, sync

FIXTURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")


@pytest.fixture(scope="module")
def ucl_df():
    return data.load_league("ucl")


@pytest.fixture(scope="module")
def fitted_ucl(ucl_df):
    teams = data.teams(ucl_df)
    m = dc.fit(ucl_df, teams, xi=0.002, reg=1.0, anchor=ucl_df["date"].max().to_pydatetime())
    el = elo.compute_elo(ucl_df)
    return m, el


def test_score_matrix_normalized_and_non_negative():
    for lh, la, rho in [(1.5, 1.2, 0.05), (0.3, 0.2, -0.2), (3.5, 0.4, 0.15)]:
        P = model.score_matrix(lh, la, rho)
        assert P.shape == (model.MAX_GOALS + 1, model.MAX_GOALS + 1)
        assert float(P.sum()) == pytest.approx(1.0, abs=1e-9)
        assert (P >= 0).all()


def test_markets_from_matrix_consistency():
    P = model.score_matrix(1.8, 1.1, 0.05)
    mk = model.markets_from_matrix(P)
    assert sum(mk["1x2"].values()) == pytest.approx(1.0, abs=1e-9)
    assert mk["double_chance"]["1X"] == pytest.approx(mk["1x2"]["H"] + mk["1x2"]["D"], abs=1e-9)
    assert mk["double_chance"]["X2"] == pytest.approx(mk["1x2"]["D"] + mk["1x2"]["A"], abs=1e-9)
    assert mk["double_chance"]["12"] == pytest.approx(mk["1x2"]["H"] + mk["1x2"]["A"], abs=1e-9)
    for line in (0.5, 1.5, 2.5, 3.5, 4.5):
        assert mk["totals"][f"over_{line}"] + mk["totals"][f"under_{line}"] == pytest.approx(1.0, abs=1e-9)
    assert mk["btts"]["yes"] + mk["btts"]["no"] == pytest.approx(1.0, abs=1e-9)
    probs = [s["p"] for s in mk["top_scores"]]
    assert probs == sorted(probs, reverse=True)


def test_dc_fit_determinism(ucl_df):
    sample = ucl_df.tail(150).copy()
    teams = data.teams(sample)
    anchor = sample["date"].max().to_pydatetime()
    m1 = dc.fit(sample, teams, xi=0.002, reg=1.0, anchor=anchor, iters=300, seed=42)
    m2 = dc.fit(sample, teams, xi=0.002, reg=1.0, anchor=anchor, iters=300, seed=42)
    assert m1["mu"] == pytest.approx(m2["mu"], abs=1e-12)
    assert m1["home_adv"] == pytest.approx(m2["home_adv"], abs=1e-12)
    assert m1["rho"] == pytest.approx(m2["rho"], abs=1e-12)
    assert m1["att"] == m2["att"]
    assert m1["dfn"] == m2["dfn"]


def test_bets_roi_and_calibration(tmp_path, ucl_df, fitted_ucl):
    m, el = fitted_ucl
    bets_path = str(tmp_path / "bets.csv")
    r1 = bets.add_bet(
        ucl_df, m, el["ratings"], match_date="2026-12-09", home="Arsenal", away="Real Madrid",
        market="1X2", selection="A", odds=2.2, stake=200, prob=0.5, path=bets_path,
    )
    assert r1["status"] == "won"
    assert r1["profit"] == pytest.approx(240.0, abs=1e-6)

    r2 = bets.add_bet(
        ucl_df, m, el["ratings"], match_date="2026-12-09", home="Arsenal", away="Real Madrid",
        market="OU25", selection="under", odds=1.8, stake=100, prob=0.3, path=bets_path,
    )
    assert r2["status"] == "lost"
    assert r2["profit"] == pytest.approx(-100.0, abs=1e-6)

    met = bets.metrics(path=bets_path)
    assert met["n_settled"] == 2
    assert met["profit"] == pytest.approx(140.0, abs=1e-6)
    assert met["roi"] == pytest.approx(140.0 / 300.0, abs=1e-3)
    assert met["hit_rate"] == pytest.approx(0.5, abs=1e-6)
    assert met["calibration"]["n"] == 2
    assert met["model_compare"]["n"] == 2


def test_parse_espn_fixture():
    with open(os.path.join(FIXTURES_DIR, "espn_event.json"), "r", encoding="utf-8") as f:
        fx = json.load(f)
    aliases = leagues.load_aliases()
    row = sync._parse_event("uefa.champions", fx["event"], fx["summary"], aliases, "league")
    assert row is not None
    assert row["home_team"] == "Bayern Munich"
    assert row["away_team"] == "Paris Saint-Germain"
    assert row["score_home"] == 2 and row["score_away"] == 1
    assert row["ht_score_home"] == 1 and row["ht_score_away"] == 0
    assert row["venue"] == "Allianz Arena"
    assert row["possession_home"] == 54.5
    assert row["shots_home"] == 14 and row["shots_on_target_home"] == 6
    assert row["season"] == "2026/27"


def test_payload_json_valid_no_nan(ucl_df, fitted_ucl):
    m, el = fitted_ucl
    payload = report.build_payload(ucl_df, m, el["ratings"])
    dumped = json.dumps(payload, ensure_ascii=False, allow_nan=False)
    assert len(dumped) > 1000
    assert payload["meta"]["matches"] == len(ucl_df)
    assert len(payload["profiles"]) == len(data.teams(ucl_df))


def test_server_auth_and_body_limit():
    class FakeState:
        leagues = [{"slug": "ucl", "name": "UCL", "short": "UCL"}]
        pages = {"": b"<h1>ok</h1>", "ucl": b"<h1>ok</h1>"}

        def page(self, slug):
            return b"<h1>ok</h1>"

        def add_bet(self, payload):
            if payload.get("note") == "BOOM":
                raise RuntimeError("internal_secret_details")
            return {"id": 1, "home_team": payload["home"], "away_team": payload["away"], "status": "pending"}

    httpd = server.make_server(FakeState(), "127.0.0.1", 0, token="test-secret")
    port = httpd.server_address[1]
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()

    def post(body: bytes, headers: dict):
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}/api/bet", data=body, headers=headers, method="POST",
        )
        try:
            with urllib.request.urlopen(req) as resp:
                return resp.status, json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read().decode("utf-8"))

    try:
        good = json.dumps({
            "date": "2026-12-09", "home": "Arsenal", "away": "Real Madrid",
            "market": "1X2", "selection": "H", "odds": 2.0, "stake": 100,
        }).encode("utf-8")

        code, _ = post(good, {"Content-Type": "application/json"})
        assert code == 401

        code, _ = post(good, {"Content-Type": "application/json", "X-Auth-Token": "wrong"})
        assert code == 401

        code, body = post(good, {"Content-Type": "application/json", "X-Auth-Token": "test-secret"})
        assert code == 200 and body["ok"] is True

        code, _ = post(b"x" * (65 * 1024), {"Content-Type": "application/json", "X-Auth-Token": "test-secret"})
        assert code == 413

        boom = json.dumps({
            "date": "2026-12-09", "home": "Arsenal", "away": "Real Madrid",
            "market": "1X2", "selection": "H", "odds": 2.0, "stake": 100, "note": "BOOM",
        }).encode("utf-8")
        code, body = post(boom, {"Content-Type": "application/json", "X-Auth-Token": "test-secret"})
        assert code == 500
        assert "internal_secret_details" not in body["error"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_h2h_and_standings_smoke(ucl_df):
    h1 = stats.head_to_head(ucl_df, "Real Madrid", "Bayern Munich")
    h2 = stats.head_to_head(ucl_df, "Bayern Munich", "Real Madrid")
    assert h1["n"] == h2["n"]
    assert h1["wins_a"] == h2["wins_b"]
    assert np.isfinite(h1["avg_total"])


def test_validate_matches_detects_anomalies():
    import pandas as pd

    bad_df = pd.DataFrame([
        {
            "date": "2026-12-01", "home_team": "Arsenal", "away_team": "New FC",
            "score_home": 1, "score_away": 0, "ht_score_home": 2, "ht_score_away": 0,
            "shots_home": 5, "shots_on_target_home": 6, "shots_away": 3, "shots_on_target_away": 1,
        },
        {
            "date": "2026-12-01", "home_team": "Arsenal", "away_team": "New FC",
            "score_home": 1, "score_away": 0, "ht_score_home": 1, "ht_score_away": 0,
            "shots_home": 5, "shots_on_target_home": 2, "shots_away": 3, "shots_on_target_away": 1,
        },
    ])
    warns = sync.validate_matches(bad_df, known_teams={"Arsenal"})
    text = " | ".join(warns)
    assert "дубли" in text
    assert "ht > ft" in text
    assert "shots_on_target > shots" in text
    assert "New FC" in text

