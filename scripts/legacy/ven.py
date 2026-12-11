import json, os, sys, collections
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

def variants(s):
    tr = (s or {}).get("translations") or {}
    out = {}
    for k in ("sponsorName", "officialName", "name", "mediaName"):
        v = (tr.get(k) or {}).get("EN")
        if v:
            out[k] = v.strip()
    return out

agg = {}
for y in range(2020, 2028):
    arr = json.load(open(os.path.join(DATA, f"uefa_{y}.json"), encoding="utf-8"))
    for m in arr:
        if m.get("round", {}).get("phase") != "TOURNAMENT" or m.get("status") != "FINISHED":
            continue
        s = m.get("stadium") or {}
        tr = s.get("translations") or {}
        chosen = None
        for k in ("sponsorName", "officialName", "name", "mediaName"):
            v = (tr.get(k) or {}).get("EN")
            if v:
                chosen = v.strip(); break
        key = chosen or "(none)"
        e = agg.setdefault(key, {"count": 0, "variants": collections.Counter(), "countries": collections.Counter()})
        e["count"] += 1
        e["countries"][s.get("countryCode")] += 1
        for k, v in variants(s).items():
            e["variants"][f"{k}: {v}"] += 1

for k in sorted(agg, key=lambda x: -agg[x]["count"]):
    e = agg[k]
    print(f"### {k}  [{e['count']}]  countries={dict(e['countries'])}")
    for v, c in e["variants"].most_common():
        print("     ", v)
