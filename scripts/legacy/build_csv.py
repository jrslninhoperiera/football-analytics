import json, os, sys, csv
sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

core = json.load(open(os.path.join(DATA, "core_matches.json"), encoding="utf-8"))
mapping = json.load(open(os.path.join(DATA, "espn_map.json"), encoding="utf-8"))

COLS = ["season","date","stage","home_team","away_team","score_home","score_away",
        "ht_score_home","ht_score_away","venue","possession_home","possession_away",
        "shots_home","shots_away","shots_on_target_home","shots_on_target_away",
        "corners_home","corners_away","fouls_home","fouls_away",
        "yellow_cards_home","yellow_cards_away","red_cards_home","red_cards_away",
        "xg_home","xg_away"]

def num(v):
    if v is None:
        return ""
    try:
        f = float(v)
    except Exception:
        return ""
    if f == int(f):
        return str(int(f))
    return f"{f:.1f}"

def integer(v):
    if v is None:
        return ""
    try:
        return str(int(round(float(v))))
    except Exception:
        return ""

rows = []
for r in core:
    eid = mapping[r["match_id"]]["espn_id"]
    p = json.load(open(os.path.join(DATA, "espn_parsed", f"{eid}.json"), encoding="utf-8"))
    st = p.get("stats") or {}
    ht_h, ht_a = p.get("ht_home"), p.get("ht_away")
    if ht_h is None or ht_a is None:
        # derive from UEFA goal phases (FIRST_HALF) counting by scoring team
        hh = aa = 0
        for g in r["goals"]:
            if g.get("phase") != "FIRST_HALF":
                continue
            tid = g.get("team_id")
            own = g.get("type") not in ("SCORED", None)
            if own:
                tid = r["away_id"] if tid == r["home_id"] else r["home_id"]
            if tid == r["home_id"]:
                hh += 1
            elif tid == r["away_id"]:
                aa += 1
        ht_h, ht_a = hh, aa
    # ESPN sometimes returns an all-zero placeholder when it has no data for a match
    no_stats = st.get("possession_home") in (None, 0, 0.0) and st.get("possession_away") in (None, 0, 0.0)
    def sval(v):
        return "" if no_stats else integer(v)
    rows.append([
        r["season"], r["date"], r["stage"], r["home_team"], r["away_team"],
        integer(r["score_home"]), integer(r["score_away"]),
        integer(ht_h), integer(ht_a), r["venue"],
        "" if no_stats else num(st.get("possession_home")), "" if no_stats else num(st.get("possession_away")),
        sval(st.get("shots_home")), sval(st.get("shots_away")),
        sval(st.get("sot_home")), sval(st.get("sot_away")),
        sval(st.get("corners_home")), sval(st.get("corners_away")),
        sval(st.get("fouls_home")), sval(st.get("fouls_away")),
        sval(st.get("yellow_home")), sval(st.get("yellow_away")),
        sval(st.get("red_home")), sval(st.get("red_away")),
        "", "",
    ])

rows.sort(key=lambda x: (x[0], x[1], ["group","league","ko_playoff","r16","qf","sf","final"].index(x[2])))

out = os.path.join(ROOT, "ucl_matches_2019_2026.csv")
with open(out, "w", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(COLS)
    w.writerows(rows)
print("wrote", out, len(rows), "rows")

# per-season files
for season in sorted({r[0] for r in rows}):
    srows = [r for r in rows if r[0] == season]
    fn = os.path.join(ROOT, "ucl_" + season.replace("/", "_") + ".csv")
    with open(fn, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(COLS)
        w.writerows(srows)
    print(" wrote", fn, len(srows))
