"""Проверка дашборда: сверка JS-математики с Python и статическая проверка DOM."""
import json
import re
import sys

sys.path.insert(0, '.')

from app import data, leagues, model, report

SLUG = "ucl"
df = data.load_league(SLUG)
payload = model.load_model(leagues.model_path(SLUG))
m = payload["model"]
elo = payload["elo"]["ratings"]

# --- 1. пары для сверки
pairs = [
    ("Real Madrid", "Bayern Munich", False),
    ("Arsenal", "Paris Saint-Germain", True),
    ("Liverpool", "Barcelona", False),
    ("Slovan Bratislava", "Manchester City", False),
    ("Inter", "AC Milan", False),
]
expected = []
for home, away, neutral in pairs:
    p = model.predict(m, elo, home, away, neutral)
    expected.append({
        "home": home, "away": away, "neutral": neutral,
        "lamH": p["lambda_home"], "lamA": p["lambda_away"],
        "ph": p["prob"]["H"], "pd": p["prob"]["D"], "pa": p["prob"]["A"],
        "o25": p["markets"]["totals"]["over_2.5"],
        "btts": p["markets"]["btts"]["yes"],
        "top": p["top_scores"][:3],
    })

payload_out = {
    "model": {
        "mu": m["mu"], "home_adv": m["home_adv"], "rho": m["rho"],
        "elo_weight": m.get("elo_weight", 0.75), "att": m["att"], "dfn": m["dfn"],
    },
    "elo": elo,
    "pairs": expected,
}
with open("build/_payload.json", "w", encoding="utf-8") as f:
    json.dump(payload_out, f, ensure_ascii=False)
print("payload for JS check:", len(expected), "pairs")

# --- 2. статическая проверка DOM-идентификаторов
html = open(f"dist/{SLUG}.html", encoding="utf-8").read()
js = re.search(r"<script>(.*)</script>", html, re.S).group(1)
ids_in_html = set(re.findall(r'id="([^"]+)"', html))
ids_in_js = set(re.findall(r"\$\('#([A-Za-z0-9_-]+)'", js)) | set(re.findall(r"getElementById\('([^']+)'", js))
missing = sorted(ids_in_js - ids_in_html)
print("IDs used in JS:", len(ids_in_js), "| missing in HTML:", missing or "нет")
if missing:
    print("!!! MISSING:", missing)

# --- 3. проверка что встроенный payload валиден
m_json = re.search(r"window\.__DATA__ = (\{.*?\});\n", html, re.S)
print("payload embedded:", bool(m_json))
