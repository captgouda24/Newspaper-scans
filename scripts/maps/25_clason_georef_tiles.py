"""National Clason 1926: OCR + automatic georeference + tile grid for each state sheet.
For sheet <slug> (see work/maps/clason1926_sheets.csv): OCR labels (04), georeference against the GNIS
gazetteer restricted to the sheet's own states (05), then cut a 1300x1000 px grid (step 1200x900) and keep
only tiles whose footprint intersects the sheet's own state polygon(s) (so border areas shown on two sheets
are read once, on the sheet for their state). Writes work/maps/georef/clason1926_<slug>_{gcps.csv,transform.json}
and work/maps/georef/c26_<slug>_tiles.csv.
Usage: python scripts/maps/25_clason_georef_tiles.py IMG_DIR STATES_SHP OCR_DIR slug [slug ...]"""
import sys, os, subprocess, json, pandas as pd, geopandas as gpd
from shapely.geometry import Polygon
from PIL import Image
sys.path.insert(0, "scripts/maps"); from georef_apply import Georef
Image.MAX_IMAGE_PIXELS = None
D, SHP, OCR = sys.argv[1:4]; slugs = sys.argv[4:]
ST = {"newyork": ["NY"], "massachusetts_connecticut_rhodeisland": ["MA", "CT", "RI"], "maine": ["ME"],
      "newhampshire_vermont": ["NH", "VT"], "newjersey_easternpennsylvania": ["NJ"], "maryland_delaware": ["MD", "DE", "DC"],
      "virginia": ["VA"], "westvirginia": ["WV"], "northcarolina": ["NC"], "southcarolina": ["SC"], "georgia": ["GA"],
      "florida": ["FL"], "pa": ["PA"], "ohio": ["OH"], "michigan": ["MI"], "indiana": ["IN"], "illinois": ["IL"],
      "wisconsin": ["WI"], "minnesota": ["MN"], "iowa": ["IA"], "missouri": ["MO"], "arkansas": ["AR"], "kentucky": ["KY"],
      "tennessee": ["TN"], "alabama": ["AL"], "mississippi": ["MS"], "louisiana": ["LA"], "texas": ["TX"], "oklahoma": ["OK"],
      "kansas": ["KS"], "nebraska": ["NE"], "colorado": ["CO"], "southdakota": ["SD"], "northdakota": ["ND"], "montana": ["MT"],
      "idaho": ["ID"], "wyoming": ["WY"], "utah": ["UT"], "newmexico": ["NM"], "arizona": ["AZ"], "california_nevada": ["CA", "NV"],
      "oregon": ["OR"], "washington": ["WA"]}
gaz = pd.read_csv("data/national/gazetteer_gnis_us.csv.gz", dtype={"county_fips5": str})
states = gpd.read_file(SHP).to_crs(4326)
os.makedirs(OCR, exist_ok=True)
for slug in slugs:
    img = f"{D}/clason1926_{slug}.jpg"; sts = ST[slug]; pre = f"work/maps/georef/clason1926_{slug}"
    ocr = f"{OCR}/clason1926_{slug}_words.csv"
    if not os.path.exists(ocr):
        subprocess.run([sys.executable, "-I", "scripts/maps/04_ocr_labels.py", img, ocr], check=True)
    gf = f"{OCR}/gaz_{slug}.csv"; gaz[gaz.state.isin(sts)].to_csv(gf, index=False)
    if not os.path.exists(pre + "_transform.json"):
        r = subprocess.run([sys.executable, "scripts/maps/05_georef.py", img, ocr, gf, pre, "10"], capture_output=True, text=True)
        print(slug, r.stdout[-600:], r.stderr[-400:], flush=True)
        if r.returncode: continue
    g = Georef(pre + "_transform.json"); W, H = Image.open(img).size
    poly = states[states.STUSPS.isin(sts)].to_crs(5070).buffer(3000).to_crs(4326).union_all()
    rows = []
    for r_, y in enumerate(range(0, max(1, H - 1000) + 1, 900)):
        for c, x in enumerate(range(0, max(1, W - 1300) + 1, 1200)):
            xs = [x, x + 1300, x + 1300, x]; ys = [y, y, y + 1000, y + 1000]
            lon, lat = g.pix2ll(xs, ys)
            fp = Polygon(zip(lon, lat))
            if not fp.is_valid or not fp.intersects(poly): continue
            share = fp.intersection(poly).area / fp.area
            if share < 0.05: continue
            rows.append(dict(tile_id=f"c26_{slug}_r{r_}c{c}", map_id=f"clason1926_{slug}", x0=x, y0=y, x1=x + 1300, y1=y + 1000,
                             lon_min=min(lon), lon_max=max(lon), lat_min=min(lat), lat_max=max(lat), own_state_share=round(share, 2)))
    pd.DataFrame(rows).to_csv(f"work/maps/georef/c26_{slug}_tiles.csv", index=False)
    print(slug, W, H, "tiles kept", len(rows), flush=True)
