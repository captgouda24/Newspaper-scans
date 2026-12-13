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
s = s.replace("{{TITLE}}", cfg.get("title", f"{cfg['name']} newspapers: local prices by town and year"))
s = s.replace("{{SEARCH_EXTRA}}", cfg.get("search_extra", "")).replace("{{LEDE}}", cfg.get("lede", "Every {{STATE}} paper Chronicling America holds for 1870–1922, pinned to its town. Move the year to see which papers exist, which we have read, and where a local market report turned up; pick a town for its price history."))
pp = [p for p in D["papers"] if p.get("src")]
portal = ""
if pp:
    n = lambda k: sum(1 for p in pp if p["src"] == k)
    iss = lambda j: sum(v[j] for p in pp for v in p["y"] if v)
    portal = (f"<p>Papers from other newspaper sites: {len(pp)} {cfg['name']} titles read from the Advantage Archives "
              f"county sites ({n('adv')}) and UNL Nebraska Newspapers ({n('unl')}), placed at the town in "
              f"data/portal/reading_titles.csv and labelled by site in the town panel. For them “issues held” counts the "
              f"issues downloaded and queued for reading (the portal index: issues whose page text shows a market column), "
              f"{iss(0):,} in 1870–1922; {iss(1):,} have been read and {iss(2):,} had a home-town market report. A "
              f"directory title in the same town with a similar title and overlapping years is counted as that held "
              f"paper, not as a paper missing from Chronicling America "
              f"({sum(D.get('ncstats', {}).get('held_portal', {}).values())} titles).</p>")
s = s.replace("{{PORTAL_NOTE}}", portal)
s = s.replace("{{OV_NOTE}}", cfg.get("ov_note", "") if D.get("ov") else "")
s = s.replace("{{STATE}}", cfg["name"]).replace("{{NC_NOTE}}", html.escape(cfg["nc_note"], quote=False)).replace("{{NC_FILM}}", film)
assert "{{" not in s
open(S + "/site/index.html", "w", encoding="utf-8").write(s)
print("wrote", S + "/site/index.html", len(s))
