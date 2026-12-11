import json, os, sys, time, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor, as_completed
sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "espn")
os.makedirs(CACHE, exist_ok=True)

core = json.load(open(os.path.join(DATA, "core_matches.json"), encoding="utf-8"))
dates = sorted({r["date"].replace("-", "") for r in core})
print("unique dates:", len(dates))

URL = "https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard?dates={}"

def fetch(d):
    path = os.path.join(CACHE, f"sb_{d}.json")
    if os.path.exists(path) and os.path.getsize(path) > 100:
        return d, "cached"
    last = None
    for attempt in range(4):
        try:
            req = urllib.request.Request(URL.format(d), headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                raw = r.read()
            json.loads(raw.decode("utf-8"))
            with open(path, "wb") as f:
                f.write(raw)
            return d, "ok"
        except Exception as e:
            last = str(e)
            time.sleep(1.5 * (attempt + 1))
    return d, "FAIL " + str(last)

with ThreadPoolExecutor(max_workers=5) as ex:
    futs = [ex.submit(fetch, d) for d in dates]
    done = 0
    for f in as_completed(futs):
        d, st = f.result()
        done += 1
        if st.startswith("FAIL") or done % 50 == 0:
            print(done, d, st)

# build index
events = []
bad = 0
for d in dates:
    p = os.path.join(CACHE, f"sb_{d}.json")
    if not os.path.exists(p):
        continue
    try:
        j = json.load(open(p, encoding="utf-8"))
    except Exception:
        bad += 1
        continue
    for e in j.get("events", []):
        comp = (e.get("competitions") or [{}])[0]
        home = away = None
        for c in comp.get("competitors", []):
            nm = (c.get("team") or {}).get("displayName")
            if c.get("homeAway") == "home":
                home = nm
            elif c.get("homeAway") == "away":
                away = nm
        events.append({
            "id": e.get("id"),
            "date": (e.get("date") or "")[:10],
            "name": e.get("name"),
            "home": home,
            "away": away,
            "status": ((e.get("status") or {}).get("type") or {}).get("name"),
        })
json.dump(events, open(os.path.join(DATA, "espn_events.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("events indexed:", len(events), "bad files:", bad)
print("statuses:", {s: sum(1 for e in events if e["status"] == s) for s in {e["status"] for e in events}})
