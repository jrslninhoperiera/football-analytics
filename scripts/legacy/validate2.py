import json, os, sys, unicodedata, difflib
sys.stdout.reconfigure(encoding="utf-8")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
core = json.load(open(os.path.join(DATA, "core_matches.json"), encoding="utf-8"))
mapping = json.load(open(os.path.join(DATA, "espn_map.json"), encoding="utf-8"))

DROP = {"fc","cf","afc","ac","sc","sk","sl","ss","fk","kv","as","club","de","do","da","the","1","1907","1909","04","29","1899","1893","1859","a","s"}
def norm(s):
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower().replace("&"," and ")
    s = "".join(c if c.isalnum() else " " for c in s)
    return " ".join(t for t in s.split() if t not in DROP)

def ratio(a,b): return difflib.SequenceMatcher(None,norm(a),norm(b)).ratio()

swaps=[]; score_bad=[]; lowsim=[]
for r in core:
    eid = mapping[r["match_id"]]["espn_id"]
    p = json.load(open(os.path.join(DATA,"espn_parsed",f"{eid}.json"),encoding="utf-8"))
    direct = ratio(r["home_team"],p["home"])+ratio(r["away_team"],p["away"])
    swap = ratio(r["home_team"],p["away"])+ratio(r["away_team"],p["home"])
    if swap > direct + 0.15:
        swaps.append((r["season"],r["date"],r["home_team"],r["away_team"],p["home"],p["away"]))
    if max(direct,swap) < 1.2:
        lowsim.append((round(max(direct,swap),2),r["season"],r["date"],r["home_team"],r["away_team"],p["home"],p["away"]))

print("possible swaps:",len(swaps))
for s in swaps[:20]: print("  ",s)
print("low similarity:",len(lowsim))
for s in lowsim[:30]: print("  ",s)
