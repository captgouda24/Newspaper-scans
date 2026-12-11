"""Sanborn fire insurance maps (Library of Congress): one row per online sheet, per state, from LoC's own bulk data.

  python3 -I scripts/sanborn/build_manifest.py                   # the five focus states, then every other state
  python3 -I scripts/sanborn/build_manifest.py --states Kansas Iowa
  python3 -I scripts/sanborn/build_manifest.py --market-towns    # (re)build data/sanborn/market_towns.csv first

Source: the LoC Labs "Sanborn Maps data package" (https://data.labs.loc.gov/sanborn/), a public S3 bucket
(s3://loc-sanborn-maps, https://loc-sanborn-maps.s3.amazonaws.com/). Per state it has metadata.json (one record per
atlas: date, place, sheet count, IIIF preview of sheet 1) and manifest.txt (one line per sheet image in the bucket:
<item>_<n>.jpg, item URL, md5, bytes). Those bucket JPGs are a quarter of full resolution (1613x1913 for a 6450x7650
sheet): too coarse for small labels, so scripts/sanborn/stage_images.py stages images from LoC's JPEG 2000 masters
instead. S3 is not a loc.gov service and not rate limited by LoC; www.loc.gov's JSON API (20 requests a minute) answers
this environment with a Cloudflare challenge, so the manifest is built from the bulk package, the route LoC offers for
bulk use. It is the package of 2024 (35,119 digitized atlases; loc.gov listed 35,167 online on 2026-12-10).

Output: data/sanborn/manifest/manifest_<state slug>.csv.gz, one row per sheet, columns COLS:
  state, county, city, place_subjects (LoC location terms, " | "), date (YYYY-MM as LoC gives it), year,
  title, item_id (sanbornNNNNN_NNN), item_url, sheet (position 1..n_sheets in LoC's sequence), n_sheets,
  iiif_service (IIIF Image API service URL; info.json and full/... hang off it), jp2_url, id_source ("derived":
  built from sheet 1's IIIF id plus the position; stage_images.py replaces it by the item record's exact file list and
  records exact width/height), width, height (empty here: the bulk package has no per-sheet size; the staged index
  has them), s3_jpg, s3_bytes, s3_md5, lat, lon, market_issues (market_local issues of newspapers published in the town,
  data/sanborn/market_towns.csv), order (claim order, see order_key).
Plus data/sanborn/manifest/SUMMARY.csv: per state items, towns, sheets, first and last year.

The repository keeps the five focus states; all 59 states and regions live on the Hugging Face dataset
captgouda24/sanborn-maps under manifest/ (manifest_<state>.csv.gz, SUMMARY.csv, and manifest/sheets.parquet, every
state in one table with typed columns). --upload sends the states built in this run there and rebuilds sheets.parquet
(states not built in this run are read from HF):
  python3 -I scripts/sanborn/build_manifest.py --states Kansas --upload
"""
import argparse, collections, csv, gzip, io, json, os, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
S3 = "https://loc-sanborn-maps.s3.amazonaws.com/"
OUT = ROOT / "data" / "sanborn" / "manifest"
MARKET = ROOT / "data" / "sanborn" / "market_towns.csv"
FOCUS = ["Kansas", "Nebraska", "Iowa", "Ohio", "Michigan"]
UA = "newspaper-scans-research (Sanborn manifest; github.com/captgouda24/Newspaper-scans)"
COLS = ["state", "county", "city", "place_subjects", "date", "year", "title", "item_id", "item_url", "sheet",
        "n_sheets", "iiif_service", "jp2_url", "id_source", "width", "height", "s3_jpg", "s3_bytes", "s3_md5", "lat",
        "lon", "market_issues", "order"]
HF_REPO = "captgouda24/sanborn-maps"
INT_COLS = {"year", "sheet", "n_sheets", "width", "height", "s3_bytes", "market_issues", "order"}
FLOAT_COLS = {"lat", "lon"}
IIIF = "https://tile.loc.gov/image-services/iiif/"
STORAGE = "https://tile.loc.gov/storage-services/service/"


def slug(state):
    return re.sub(r"[^a-z0-9]+", "_", state.lower()).strip("_")


def get(url, tries=5):
    import requests
    for k in range(tries):
        try:
            r = requests.get(url, headers={"User-Agent": UA}, timeout=300)
            if r.status_code == 200:
                return r.content
            if r.status_code == 404:
                return None
            raise RuntimeError(f"HTTP {r.status_code}")
        except Exception as e:
            if k == tries - 1:
                raise
            print(f"{url}: {e}; retry", flush=True)
            time.sleep(10 * 2 ** k)


def s3_states():
    """State or region folder names under maps-by-state/ in the bucket."""
    x = get(S3 + "?list-type=2&delimiter=/&prefix=maps-by-state/").decode()
    return sorted(m for m in re.findall(r"<Prefix>maps-by-state/([^<]+)/</Prefix>", x))


def item_key(url):
    """'http://www.loc.gov/item/sanborn02881_004/' -> 'sanborn02881_004'."""
    m = re.search(r"/item/([^/]+)/?$", url or "")
    return m.group(1) if m else None


def iiif_base(preview_urls):
    """(service prefix without the trailing 4 digits, first sheet number) from an atlas's Preview_url list, e.g.
    ('service:gmd:...:g4204am_g028811905:02881_1905-', 1); None if no IIIF preview."""
    for u in preview_urls or []:
        m = re.search(r"/iiif/(service:[^/]+?)(\d{4})/full/", u)
        if m:
            return m.group(1), int(m.group(2))
    return None


def sheet_ids(base, position):
    """(iiif_service URL, jp2 URL) of the sheet at 1-based position, derived from the sheet-1 id."""
    prefix, first = base
    sid = f"{prefix}{first + position - 1:04d}"
    path = "/".join(sid.split(":")[1:])
    return IIIF + sid, STORAGE + path + ".jp2"


def norm_town(s):
    s = (s or "").lower().strip()
    s = re.sub(r"\bsaint\b", "st", s)
    s = re.sub(r"\bst\.", "st", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def load_market():
    """{(state, normalized town): market_local issues}."""
    out = {}
    if MARKET.exists():
        for r in csv.DictReader(open(MARKET)):
            out[(r["state"], norm_town(r["city"]))] = int(r["market_issues"])
    return out


def build_market_towns(index=None):
    """data/sanborn/market_towns.csv: per (state, town) the number of issues in the market_local index (newspapers whose
    market prices the reading run collects), from queue-state's index and the paper places in ca_titles.json."""
    titles = json.load(open(ROOT / "data" / "ads" / "issue_index" / "ca_titles.json"))
    if index:
        data = open(index, "rb").read()
    else:
        subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "queue-state"], check=False)
        data = subprocess.run(["git", "-C", str(ROOT), "show",
                               "origin/queue-state:tasks/sources/index_markets_local.tsv.gz"],
                              capture_output=True, check=True).stdout
    n = collections.Counter()
    with gzip.open(io.BytesIO(data), "rt") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            t = titles.get(r["lccn"])
            if t and t.get("city"):
                n[(t["state"], t["city"])] += 1
    MARKET.parent.mkdir(parents=True, exist_ok=True)
    with open(MARKET, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["state", "city", "market_issues"])
        for (s, c), k in sorted(n.items(), key=lambda kv: (kv[0][0], -kv[1], kv[0][1])):
            w.writerow([s, c, k])
    print(f"{MARKET}: {len(n)} towns", flush=True)


def first(v):
    if isinstance(v, list):
        return v[0] if v else ""
    return v or ""


def parse_state(state, metadata, manifest_txt, market):
    """Rows (dicts with COLS but 'order') of one state from its metadata.json records and manifest.txt text."""
    sheets = collections.defaultdict(dict)          # item -> {position: (jpg, bytes, md5)}
    for line in manifest_txt.splitlines():
        p = line.split("\t")
        if len(p) < 4:
            continue
        m = re.match(r"(.+)_(\d+)\.jpg$", p[0])
        if not m:
            continue
        sheets[m.group(1)][int(m.group(2))] = (p[0], p[3], p[2])
    rows = []
    for rec in metadata:
        if not rec.get("Digitized"):
            continue
        item = item_key(rec.get("Id"))
        if not item:
            continue
        base = iiif_base(rec.get("Preview_url"))
        have = sheets.get(item, {})
        n = max([int(rec.get("Number_of_files") or 0)] + list(have))
        city, county = first(rec.get("City_text")), first(rec.get("County_text"))
        subj = list(rec.get("Location_text") or []) + list(rec.get("Subject_headings") or [])
        loc = (rec.get("Location") or [{}])[0] or {}
        lat, lon = (loc.get("Coordinates") or ["", ""])[:2] if loc.get("Coordinates") else ("", "")
        date = rec.get("Date") or ""
        mi = market.get((state, norm_town(city)), 0)
        for pos in range(1, n + 1):
            svc, jp2 = sheet_ids(base, pos) if base else ("", "")
            jpg, nb, md5 = have.get(pos, ("", "", ""))
            rows.append({"state": state, "county": county, "city": city, "place_subjects": " | ".join(subj),
                         "date": date, "year": date[:4], "title": rec.get("Title") or "", "item_id": item,
                         "item_url": rec.get("Id"), "sheet": pos, "n_sheets": n, "iiif_service": svc, "jp2_url": jp2,
                         "id_source": "derived" if base else "", "width": "", "height": "", "s3_jpg": jpg,
                         "s3_bytes": nb, "s3_md5": md5, "lat": lat, "lon": lon, "market_issues": mi})
    return rows


def order_key(r):
    """Claim order: focus states in FOCUS order, then the rest alphabetically; within a state, editions of 1930 or
    earlier (the research window, and public domain by term as well as by LoC's statement) before later ones; then towns
    whose newspapers are in the market-price reading (most issues first), then the other towns; within a town,
    editions oldest first."""
    fs = FOCUS.index(r["state"]) if r["state"] in FOCUS else len(FOCUS)
    late = not (str(r["year"])[:4].isdigit() and int(str(r["year"])[:4]) <= 1930)
    return (fs, r["state"] if fs == len(FOCUS) else "", late, -int(r["market_issues"]), r["city"], r["date"],
            r["item_id"], int(r["sheet"]))


def write_state(state, rows):
    rows.sort(key=order_key)
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"manifest_{slug(state)}.csv.gz"
    with gzip.GzipFile(p, "wb", mtime=0) as gz:       # mtime 0: same content, same bytes
        f = io.TextIOWrapper(gz, newline="")
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        for i, r in enumerate(rows):
            w.writerow(dict(r, order=i))
        f.flush(); f.detach()
    return p


def summarize(state, rows):
    yrs = [int(r["year"]) for r in rows if r["year"][:4].isdigit()]
    return {"state": state, "items": len({r["item_id"] for r in rows}),
            "towns": len({(r["county"], r["city"]) for r in rows}), "sheets": len(rows),
            "sheets_1870_1925": sum(1 for y in yrs if 1870 <= y <= 1925),
            "market_towns": len({r["city"] for r in rows if int(r["market_issues"]) > 0}),
            "sheets_market_towns": sum(1 for r in rows if int(r["market_issues"]) > 0),
            "first_year": min(yrs) if yrs else "", "last_year": max(yrs) if yrs else ""}


def sheets_parquet(paths):
    """Parquet bytes of all manifests (paths of manifest_<state>.csv.gz) in one table, rows in file order, typed:
    INT_COLS int64, FLOAT_COLS float64 (empty -> null), the rest strings."""
    import pyarrow as pa, pyarrow.csv as pc, pyarrow.parquet as pq
    types = {c: pa.int64() if c in INT_COLS else pa.float64() if c in FLOAT_COLS else pa.string() for c in COLS}
    tables = [pc.read_csv(p, convert_options=pc.ConvertOptions(column_types=types, strings_can_be_null=False,
                                                               null_values=[""], include_columns=COLS))
              for p in sorted(paths)]
    t = pa.concat_tables(tables)
    b = io.BytesIO()
    pq.write_table(t, b, compression="zstd", row_group_size=100_000)
    return b.getvalue()


def upload(states):
    """Send manifest_<state>.csv.gz of the given states and SUMMARY.csv to HF_REPO manifest/, with sheets.parquet
    rebuilt from every state listed in SUMMARY.csv (local file if present, else the copy on HF). One commit."""
    import tempfile
    from huggingface_hub import HfApi, CommitOperationAdd, hf_hub_download
    api = HfApi()
    summ = [r["state"] for r in csv.DictReader(open(OUT / "SUMMARY.csv"))]
    paths, tmp = [], Path(tempfile.mkdtemp(prefix="sanborn_manifest_"))
    for st in summ:
        p = OUT / f"manifest_{slug(st)}.csv.gz"
        if not p.exists():
            p = Path(hf_hub_download(HF_REPO, f"manifest/{p.name}", repo_type="dataset", local_dir=str(tmp)))
        paths.append(p)
    ops = [CommitOperationAdd(f"manifest/manifest_{slug(st)}.csv.gz", str(OUT / f"manifest_{slug(st)}.csv.gz"))
           for st in states]
    ops += [CommitOperationAdd("manifest/SUMMARY.csv", str(OUT / "SUMMARY.csv")),
            CommitOperationAdd("manifest/sheets.parquet", sheets_parquet(paths))]
    api.create_commit(HF_REPO, ops, commit_message=f"manifest: {len(states)} states rebuilt", repo_type="dataset")
    print(f"uploaded {len(states)} manifests, SUMMARY.csv and sheets.parquet ({len(paths)} states) to {HF_REPO}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--states", nargs="*", help="only these (S3 folder names); default: focus states, then all")
    ap.add_argument("--market-towns", action="store_true", help="rebuild data/sanborn/market_towns.csv first")
    ap.add_argument("--index", help="market_local index (.tsv.gz) for --market-towns; default branch queue-state")
    ap.add_argument("--upload", action="store_true", help=f"send the manifests built to HF {HF_REPO} manifest/")
    a = ap.parse_args()
    if a.market_towns or not MARKET.exists():
        build_market_towns(a.index)
    market = load_market()
    states = a.states or (FOCUS + [s for s in s3_states() if s not in FOCUS])
    summ_p = OUT / "SUMMARY.csv"
    summ = {r["state"]: r for r in csv.DictReader(open(summ_p))} if summ_p.exists() else {}
    for st in states:
        base = S3 + "maps-by-state/" + st.replace(" ", "%20") + "/"
        meta = json.loads(get(base + "metadata.json"))
        man = get(base + "manifest.txt").decode()
        rows = parse_state(st, meta, man, market)
        p = write_state(st, rows)
        summ[st] = summarize(st, rows)
        print(f"{st}: {summ[st]} -> {p.relative_to(ROOT)} ({p.stat().st_size / 1e6:.1f} MB)", flush=True)
        OUT.mkdir(parents=True, exist_ok=True)
        with open(summ_p, "w", newline="") as f:
            keys = list(next(iter(summ.values())).keys())
            w = csv.DictWriter(f, keys)
            w.writeheader()
            for s in sorted(summ, key=lambda s: (s not in FOCUS, FOCUS.index(s) if s in FOCUS else 0, s)):
                w.writerow(summ[s])
    if a.upload:
        upload(states)


if __name__ == "__main__":
    main()
