import json, os, sys, unicodedata, difflib
from collections import defaultdict
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from canon import CANON, ESPN_ALIAS

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

DROP = {"fc", "cf", "afc", "ac", "sc", "sk", "sl", "ss", "fk", "kv", "as", "club", "de", "do", "da",
        "the", "1", "1907", "1909", "04", "29", "1899", "1893", "1859", "a", "s"}

def norm(s):
    if not s:
        return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.lower().replace("&", " and ")
    s = "".join(c if c.isalnum() else " " for c in s)
    toks = [t for t in s.split() if t not in DROP]
    return " ".join(toks)

# canonical forms for both sides via alias maps
def uefa_canon(name):
    return CANON.get(name, name)

def espn_canon(name):
    return ESPN_ALIAS.get(name, name)

core = json.load(open(os.path.join(DATA, "core_matches.json"), encoding="utf-8"))
events = json.load(open(os.path.join(DATA, "espn_events.json"), encoding="utf-8"))

by_date = defaultdict(list)
for e in events:
    by_date[e["date"]].append(e)

assigned = {}
low = []
unmatched = []
used = set()

# process per date
dates = defaultdict(list)
for r in core:
    dates[r["date"]].append(r)

for d, rows in dates.items():
    cand = by_date.get(d, [])
    if not cand:
        # +/- 1 day
        from datetime import date, timedelta
        dd = date.fromisoformat(d)
        for delta in (-1, 1):
            cand += by_date.get((dd + timedelta(days=delta)).isoformat(), [])
    pairs = []
    for r in rows:
        h = norm(uefa_canon(r["home_team"]))
        a = norm(uefa_canon(r["away_team"]))
        for e in cand:
            if e["id"] in used:
                continue
            eh = norm(espn_canon(e["home"]))
            ea = norm(espn_canon(e["away"]))
            s = (difflib.SequenceMatcher(None, h, eh).ratio() + difflib.SequenceMatcher(None, a, ea).ratio()) / 2
            pairs.append((s, r["match_id"], e["id"], r, e))
    pairs.sort(key=lambda x: -x[0])
    for s, mid, eid, r, e in pairs:
        if mid in assigned or eid in used:
            continue
        assigned[mid] = {"espn_id": eid, "score": round(s, 3)}
        used.add(eid)
        if s < 0.72:
            low.append((round(s, 3), r["date"], r["home_team"], r["away_team"], "||", e["home"], e["away"]))
    for r in rows:
        if r["match_id"] not in assigned:
            unmatched.append((r["date"], r["home_team"], r["away_team"]))

print("assigned", len(assigned), "of", len(core))
print("unmatched", len(unmatched))
for u in unmatched[:30]:
    print("  UNMATCHED", u)
print("low-confidence", len(low))
for l in low[:40]:
    print("  LOW", l)

json.dump(assigned, open(os.path.join(DATA, "espn_map.json"), "w", encoding="utf-8"), indent=1)
