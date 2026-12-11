"""Создаёт копии дашборда, открывающиеся сразу на нужной вкладке (для скриншотов)."""
import re

html = open("dist/ucl.html", encoding="utf-8").read()
for tab in ["teams", "predict", "bets", "method", "matches"]:
    inject = ("<script>document.addEventListener('DOMContentLoaded',()=>setTimeout(()=>show('%s'),250));</script>"
              % tab)
    out = html.replace("</body>", inject + "</body>")
    open(f"build/_tab_{tab}.html", "w", encoding="utf-8").write(out)
    print("built", tab)
