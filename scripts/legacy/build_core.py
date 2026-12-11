import json, os, sys
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import CANON

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

STAGE_MAP = {
    "Group stage": "group",
    "League Phase": "league",
    "Knockout Phase Play-Offs": "ko_playoff",
    "Knock-out Play-off": "ko_playoff",
    "Round of 16": "r16",
    "Quarter-finals": "qf",
    "Semi-finals": "sf",
    "Final": "final",
}
JUNK = {"n/a", "no commercial name", "aucun", "none", "-", "stadion", ""}
CLEAN_VENUE = {
    "Stadio San Siro": "San Siro",
    "Estadio Santiago Bernabéu": "Santiago Bernabéu",
    "Riyadh Air Metropolitano": "Metropolitano",
    "Estadio Metropolitano": "Metropolitano",
    "Estádio do SL Benfica": "Estádio da Luz",
    "Arsenal Stadium": "Emirates Stadium",
    "Spotify Camp Nou": "Camp Nou",
    "Camp Nou": "Camp Nou",
    "Decathlon Arena Stade Pierre Mauroy": "Stade Pierre-Mauroy",
    "Stade Pierre Mauroy": "Stade Pierre-Mauroy",
    "Lluis Companys": "Estadi Olímpic Lluís Companys",
    "Estadi Olímpic Lluís Companys": "Estadi Olímpic Lluís Companys",
    "Stadion Feijenoord 'De Kuip'": "De Kuip",
    "Parken – Connected by 3": "Parken Stadium",
    "Parken": "Parken Stadium",
    "CEPAC Vélodrome": "Stade Vélodrome",
    "Stade Vélodrome": "Stade Vélodrome",
    "REALA ARENA": "Reale Arena",
    "Estadio de Anoeta": "Reale Arena",
    "28 Black Arena": "Wörthersee Stadion",
    "Wörthersee Stadion": "Wörthersee Stadion",
    "epet ARENA": "Stadion Letná",
    "Stadion Letná": "Stadion Letná",
    "The Marshall Józef Piłsudski's Municipal Stadium of Legia Warsaw": "Legia Warsaw Municipal Stadium",
    "Legia Warsaw Municipal Stadium": "Legia Warsaw Municipal Stadium",
    "Chobani Stadyumu Fenerbahçe Şükrü Saracoğlu Spor Kompleksi": "Fenerbahçe Şükrü Saracoğlu Stadium",
    "Fenerbahçe Şükrü Saracoğlu Spor Kompleksi": "Fenerbahçe Şükrü Saracoğlu Stadium",
    "Atatürk Olimpiyat Stadyumu": "Atatürk Olympic Stadium",
    "Atatürk Olympic Stadium": "Atatürk Olympic Stadium",
    "Malmö New Stadium": "Eleda Stadion",
    "NSC Olimpiyskiy": "Olimpiyskiy Stadium",
    "Estadio de San Mamés": "San Mamés",
    "San Mamés Stadium": "San Mamés",
    "Estadio de la Cerámica": "Estadio de la Cerámica",
    "Estádio Municipal de Braga": "Estádio Municipal de Braga",
    "Groupama Stadium": "Groupama Stadium",
    "Groupama Aréna": "Groupama Aréna",
    "Deutsche Bank Park": "Deutsche Bank Park",
    "MHP Arena": "MHPArena",
    "Arena Stuttgart": "MHPArena",
    "Veltins Arena": "Veltins-Arena",
    "Arena AufSchalke": "Veltins-Arena",
    "Stadion Rajko Mitić": "Rajko Mitić Stadium",
    "Başakşehir Fatih Terim Stadyumu": "Başakşehir Fatih Terim Stadium",
    "Başakşehir Fatih Terim": "Başakşehir Fatih Terim Stadium",
}

def season_str(y):
    return f"{y-1}/{str(y)[2:]}"

def team_name(t):
    tr = t.get("translations") or {}
    for key in ("displayOfficialName", "displayName"):
        v = tr.get(key) or {}
        if v.get("EN"):
            return CANON.get(v["EN"], v["EN"])
    return CANON.get(t.get("internationalName"), t.get("internationalName"))

def venue_pick(s):
    tr = (s or {}).get("translations") or {}
    def en(k):
        return ((tr.get(k) or {}).get("EN") or "").strip()
    sponsor = en("sponsorName")
    if sponsor and sponsor.lower() not in JUNK:
        raw = sponsor
    else:
        raw = en("officialName") or en("name") or en("mediaName") or ""
    return CLEAN_VENUE.get(raw, raw)

out = []
for y in range(2020, 2028):
    arr = json.load(open(os.path.join(DATA, f"uefa_{y}.json"), encoding="utf-8"))
    for m in arr:
        rnd = m.get("round") or {}
        if rnd.get("phase") != "TOURNAMENT" or m.get("status") != "FINISHED":
            continue
        stage = STAGE_MAP.get(rnd.get("metaData", {}).get("name"))
        if not stage:
            continue
        score = (m.get("score") or {}).get("regular") or {}
        home, away = m.get("homeTeam") or {}, m.get("awayTeam") or {}
        st = m.get("stadium") or {}
        neutral = (stage == "final") or (st.get("countryCode") and home.get("countryCode") and st["countryCode"] != home["countryCode"])
        goals = []
        for g in ((m.get("playerEvents") or {}).get("scorers") or []):
            goals.append({
                "team_id": (g.get("player") or {}).get("clubId"),
                "phase": g.get("phase"),
                "type": g.get("goalType"),
            })
        out.append({
            "season": season_str(y),
            "season_year": y,
            "match_id": m.get("id"),
            "date": (m.get("kickOffTime") or {}).get("date"),
            "stage": stage,
            "round_name": rnd.get("metaData", {}).get("name"),
            "home_team": team_name(home),
            "away_team": team_name(away),
            "home_id": home.get("id"),
            "away_id": away.get("id"),
            "home_country": home.get("countryCode"),
            "away_country": away.get("countryCode"),
            "score_home": score.get("home"),
            "score_away": score.get("away"),
            "venue": "neutral" if neutral else venue_pick(st),
            "stadium_name": venue_pick(st),
            "stadium_country": st.get("countryCode"),
            "attendance": m.get("matchAttendance"),
            "goals": goals,
        })

out.sort(key=lambda r: (r["season_year"], r["date"] or "", r["match_id"]))
json.dump(out, open(os.path.join(DATA, "core_matches.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("total", len(out))
from collections import Counter
for k, v in sorted(Counter(r["season"] for r in out).items()):
    print(k, v)
print("neutral", sum(1 for r in out if r["venue"] == "neutral"))
print("distinct venues", len({r["venue"] for r in out}))
for v, c in sorted(Counter(r["venue"] for r in out).items()):
    print(f"  {c:3d} {v}")
