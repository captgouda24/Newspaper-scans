"""Render index.html (the page template next to this script) into <work>/site/index.html for one state.
Run last, after nonca.py. Usage: page.py --state NE"""
import json, os, sys, html
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from states import parse
cfg = parse(__doc__); S = cfg["S"]
D = json.load(open(S + "/site/data.json"))
s = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "index.html"), encoding="utf-8").read()
film = ""
if D.get("ncstats", {}).get("film_added"):
    film = (f"; the directory's {cfg['name']} records are mostly catalogued from microfilm, so the "
            f"{D['ncstats']['film_added']:,} microfilm records that do not repeat a print or Chronicling America title "
            f"(same title and town) are counted as papers, and {D['ncstats']['film_dup']:,} that do are left out")
s = s.replace("{{STATE}}", cfg["name"]).replace("{{NC_NOTE}}", html.escape(cfg["nc_note"], quote=False)).replace("{{NC_FILM}}", film)
assert "{{" not in s
open(S + "/site/index.html", "w", encoding="utf-8").write(s)
print("wrote", S + "/site/index.html", len(s))
