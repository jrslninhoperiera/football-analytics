import json, os, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(DATA, "espn_parsed")
os.makedirs(OUT, exist_ok=True)

core = json.load(open(os.path.join(DATA, "core_matches.json"), encoding="utf-8"))
mapping = json.load(open(os.path.join(DATA, "espn_map.json"), encoding="utf-8"))
by_id = {r["match_id"]: r for r in core}

ALT = {
    "possession": ["possessionPct"],
    "shots": ["totalShots", "shots"],
    "sot": ["shotsOnTarget", "shotsOnGoal"],
    "corners": ["wonCorners", "cornerKicks"],
    "fouls": ["foulsCommitted", "fouls"],
    "yellow": ["yellowCards"],
    "red": ["redCards"],
}

def pick(stats, names):
    for n in names:
        for s in stats:
            if s.get("name") == n:
                v = s.get("displayValue")
                try:
                    return float(str(v).replace("%", ""))
                except Exception:
                    return None
    return None

def parse(j):
    comp = (j.get("header", {}).get("competitions") or [{}])[0]
    sides = {}
    for c in comp.get("competitors", []):
        ha = c.get("homeAway")
        ls = [x.get("displayValue") for x in (c.get("linescores") or [])]
        sides[ha] = {"ls": ls, "score": c.get("score"), "team": (c.get("team") or {}).get("displayName")}
    st = j.get("statistics")
    if not st:
        st = (j.get("boxscore") or {}).get("teams") or []
    res = {"ht_home": None, "ht_away": None, "stats": {}, "home": sides.get("home", {}).get("team"), "away": sides.get("away", {}).get("team")}
    for ha in ("home", "away"):
        ls = sides.get(ha, {}).get("ls") or []
        if ls:
            try:
                res["ht_" + ha] = int(float(ls[0]))
            except Exception:
                pass
    for t in st:
        ha = t.get("homeAway")
        if ha not in ("home", "away"):
            team = (t.get("team") or {})
            # try to infer by name
            ha = "home" if team.get("displayName") == res["home"] else "away"
        stats = t.get("statistics") or []
        for key, names in ALT.items():
            res["stats"][key + "_" + ha] = pick(stats, names)
    return res

def fetch(item):
    mid, info = item
    eid = info["espn_id"]
    path = os.path.join(OUT, f"{eid}.json")
    if os.path.exists(path):
        return eid, "cached"
    url = f"https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/summary?event={eid}"
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=45) as r:
                raw = r.read()
            j = json.loads(raw.decode("utf-8"))
            res = parse(j)
            res["espn_id"] = eid
            res["match_id"] = mid
            json.dump(res, open(path, "w", encoding="utf-8"), ensure_ascii=False)
            return eid, "ok"
        except Exception as e:
            last = str(e)
            time.sleep(1.5 * (attempt + 1))
    return eid, "FAIL " + str(last)

items = list(mapping.items())
print("to fetch", len(items))
fails = []
with ThreadPoolExecutor(max_workers=6) as ex:
    futs = [ex.submit(fetch, it) for it in items]
    done = 0
    for f in as_completed(futs):
        eid, st = f.result()
        done += 1
        if st.startswith("FAIL"):
            fails.append((eid, st))
        if done % 100 == 0:
            print(done, "done", len(fails), "fails")

print("fails", len(fails))
for x in fails[:10]:
    print(x)
