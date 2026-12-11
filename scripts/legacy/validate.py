import json, os, sys, unicodedata
from collections import Counter, defaultdict
sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

core = json.load(open(os.path.join(DATA, "core_matches.json"), encoding="utf-8"))
mapping = json.load(open(os.path.join(DATA, "espn_map.json"), encoding="utf-8"))

def norm(s):
    if not s: return ""
    s = unicodedata.normalize("NFKD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return "".join(c if c.isalnum() else " " for c in s.lower()).split()

issues = []
stat_cov = Counter()
tot = 0
for r in core:
    mid = r["match_id"]
    eid = mapping[mid]["espn_id"]
    p = json.load(open(os.path.join(DATA, "espn_parsed", f"{eid}.json"), encoding="utf-8"))
    tot += 1
    # name check
    for side in ("home", "away"):
        want = norm(r[f"{side}_team"])
        got = norm(p.get(side) or "")
        # at least first significant token overlap
        if not got or (want and got[0] != want[0] and want[0] not in got and got[0] not in want):
            issues.append(("name", r["season"], r["date"], r[f"{side}_team"], p.get(side)))
    # stats coverage
    for k in ["possession_home", "shots_home", "sot_home", "corners_home", "fouls_home", "yellow_home", "red_home"]:
        if p["stats"].get(k) is not None:
            stat_cov[k] += 1
    # score check from linescores would need raw; skip here

print("matches", tot)
print("issues", len(issues))
for i in issues[:20]:
    print(i)
print("stat coverage (home):")
for k, v in stat_cov.items():
    print(f"  {k}: {v} ({v/tot*100:.1f}%)")

# HT coverage
ht_cov = sum(1 for r in core if json.load(open(os.path.join(DATA,'espn_parsed',f"{mapping[r['match_id']]['espn_id']}.json"),encoding='utf-8'))['ht_home'] is not None)
print("HT coverage", ht_cov)
