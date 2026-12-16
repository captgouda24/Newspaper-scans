"""Scan American Stories (article-level OCR of Chronicling America, HF biglam/AmericanStories-parquet) for co-operative
grain buyers in papers of the focus states (KS NE IA OH MI + MN ND SD). For each article whose text names a farmers'
/ co-operative / equity / farmers' union company, write one row with flags:
  coop_name   the matched name ("Farmers Elevator Co.", "Equity Exchange" ...)
  price       a grain word and a price-like number within 200 characters of the name (a quote or a buying ad)
  market_hdr  the article looks like a market report (headline or text "market", "corrected", "prices paid")
Also writes article counts per lccn and year (denominators). Shards are deleted after use.
usage: python3 -I as_coop_scan.py <scratch> <ca_titles.csv> <out_dir> [years...]"""
import csv, gzip, os, re, sys, collections
import duckdb
from huggingface_hub import HfApi, hf_hub_download
scr, titles, outd = sys.argv[1:4]
years = [int(y) for y in sys.argv[4:]] or list(range(1895, 1923))
FOCUS = {"Kansas", "Nebraska", "Iowa", "Ohio", "Michigan", "Minnesota", "North Dakota", "South Dakota"}
lccn_state = {r["lccn"]: (r["state"], r["city"]) for r in csv.DictReader(open(titles)) if r["state"] in FOCUS}
REPO = "biglam/AmericanStories-parquet"
NAME = re.compile(r"(farmers[’'`]?\s*(?:co-?\s?operative|co-?op\.?|union|elevator|elev\.|grain|equity|exchange|mercantile|shipping)[\w &.,'’-]{0,40}?(?:company|co\.|association|ass'?n|exchange|society|elevator)|(?:co-?\s?operative|equity)\s+(?:elevator|grain|exchange|association|company|co\.)|farmers[’'`]? elevator)", re.I)
GRAIN = re.compile(r"\b(wheat|corn|oats|barley|rye|flax|grain)\b", re.I)
PRICE = re.compile(r"(\d{1,3}\s*(?:c\b|c\.|cts?\b|cents?)|\$\s?\d\.\d\d|\b\d{2,3}\s*@\s*\d{2,3}\b|\b[1-9]\d\b\s*(?:to|-)\s*[1-9]\d\b|\.\d\d\b)", re.I)
MKT = re.compile(r"market|corrected|prices? paid|we pay|will pay|paying|highest (market )?price", re.I)
api = HfApi(token="dummy")
files = sorted(f.path for f in api.list_repo_tree(REPO, repo_type="dataset", recursive=True) if getattr(f, "path", "").endswith(".parquet"))
lc_sql = ",".join("'" + l + "'" for l in lccn_state)
for y in years:
    op = os.path.join(outd, f"as_coop_{y}.csv.gz"); dp = os.path.join(outd, f"as_denoms_{y}.csv.gz")
    if os.path.exists(op): print(y, "done"); continue
    den = collections.Counter(); n = 0
    with gzip.open(op + ".part", "wt", newline="") as fo:
        w = csv.writer(fo); w.writerow(["article_id", "lccn", "state", "city", "date", "page", "headline", "coop_name", "price", "market_hdr", "snippet"])
        for sh in [f for f in files if f.startswith(f"{y}/")]:
            p = hf_hub_download(REPO, sh, repo_type="dataset", token="dummy", local_dir=scr)
            con = duckdb.connect()
            q = f"""with t as (select *, regexp_extract(article_id, '_(sn\\d+|\\d{{8,10}})_', 1) l from read_parquet('{p}'))
                    select l, count(*) from t where l in ({lc_sql}) group by l"""
            for l, c in con.execute(q).fetchall(): den[l] += c
            q = f"""with t as (select *, regexp_extract(article_id, '_(sn\\d+|\\d{{8,10}})_', 1) l from read_parquet('{p}'))
                    select article_id, l, date, page, headline, article from t where l in ({lc_sql})
                    and regexp_matches(article, '(?i)(farmers.{{0,3}} ?(co-?op|union|elev|grain|equity|exchange|mercantile|shipping)|co-?operative (elev|grain|exch|ass|comp)|equity (elev|grain|exch|ass|comp))')"""
            for aid, l, date, page, head, art in con.execute(q).fetchall():
                art = art or ""; st, city = lccn_state[l]
                for m in NAME.finditer(art):
                    a, b = max(0, m.start() - 200), min(len(art), m.end() + 200)
                    win = art[a:b]
                    pr = int(bool(GRAIN.search(win) and PRICE.search(win)))
                    mk = int(bool(MKT.search((head or "") + " " + win)))
                    w.writerow([aid, l, st, city, date, page, (head or "").replace("\n", " ")[:100], m.group(0).replace("\n", " ")[:80], pr, mk, win.replace("\n", " ")])
                    n += 1
                    break   # one row per article (first name)
            con.close(); os.remove(p)
            print(y, sh, n, flush=True)
    os.replace(op + ".part", op)
    with gzip.open(dp, "wt", newline="") as fo:
        w = csv.writer(fo); w.writerow(["lccn", "year", "articles"])
        for l, c in sorted(den.items()): w.writerow([l, y, c])
    print(y, "rows", n, flush=True)
