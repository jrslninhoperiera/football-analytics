import csv, sys, collections, os
sys.stdout.reconfigure(encoding="utf-8")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
path = os.path.join(ROOT, "ucl_matches_2019_2026.csv")
rows = list(csv.DictReader(open(path, encoding="utf-8")))
print("rows", len(rows))
print("columns", list(rows[0].keys()))

COLS = list(rows[0].keys())
fill = {c: sum(1 for r in rows if r[c].strip() != "") for c in COLS}
print("\nfill rates:")
for c in COLS:
    print(f"  {c:24s} {fill[c]:4d}  {fill[c]/len(rows)*100:5.1f}%")

by_season = collections.Counter(r["season"] for r in rows)
print("\nby season", dict(sorted(by_season.items())))
print("by stage", collections.Counter(r["stage"] for r in rows))

dups = [k for k, v in collections.Counter((r["season"], r["date"], r["home_team"], r["away_team"]) for r in rows).items() if v > 1]
print("\nduplicates", len(dups), dups[:5])

teams = sorted({r["home_team"] for r in rows} | {r["away_team"] for r in rows})
print("distinct teams", len(teams))
bad_names = [t for t in teams if t != t.strip() or "  " in t]
print("bad names", bad_names)

badht = [r for r in rows if r["ht_score_home"] and int(r["ht_score_home"]) > int(r["score_home"])]
badht += [r for r in rows if r["ht_score_away"] and int(r["ht_score_away"]) > int(r["score_away"])]
print("ht>ft violations", len(badht))

# structural: group season each team 6 matches; league 8 for completed seasons
for season in ["2019/20","2020/21","2021/22","2022/23","2023/24","2024/25","2025/26"]:
    sr = [r for r in rows if r["season"] == season]
    if season <= "2023/24":
        cnt = collections.Counter()
        for r in sr:
            if r["stage"] == "group":
                cnt[r["home_team"]] += 1; cnt[r["away_team"]] += 1
        print(season, "group teams", len(cnt), "min/max matches", min(cnt.values()), max(cnt.values()))
    else:
        cnt = collections.Counter()
        for r in sr:
            if r["stage"] == "league":
                cnt[r["home_team"]] += 1; cnt[r["away_team"]] += 1
        print(season, "league teams", len(cnt), "min/max matches", min(cnt.values()), max(cnt.values()))

# date range per season
for s in sorted(by_season):
    ds = sorted(r["date"] for r in rows if r["season"] == s)
    print(s, ds[0], ds[-1])

# 2026/27 spot checks
print("\n2026/27 December matches:")
for r in rows:
    if r["season"] == "2026/27" and r["date"] >= "2026-12-08":
        print("  ", r["date"], r["home_team"], r["score_home"], "-", r["score_away"], r["away_team"], r["venue"])
