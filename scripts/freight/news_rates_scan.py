"""Scan American Stories (article-level OCR of Chronicling America, HF dataset
biglam/AmericanStories-parquet) for freight-rate mentions, 1900-1925.

For each year: download each parquet shard to scratch, prefilter articles in
DuckDB, extract text windows around rate anchors that also contain a commodity
word, a number with a money/weight unit, and a rail word. Writes per year
  data/freight/news/snippets_<year>.csv.gz   (one row per window)
  data/freight/news/denoms_<year>.csv.gz     (articles and issue-days per lccn)
then deletes the shard, and commits and pushes (unless --no-git).
Resumable: years with both outputs present are skipped.

Usage: python3 -I scripts/freight/news_rates_scan.py SCRATCH_DIR [years...] [--no-git] [--class]
  --class: second pass keeping windows with class-rate words and no commodity word -> classsnip_<year>.csv.gz
"""
import csv, gzip, os, re, subprocess, sys
import duckdb
from huggingface_hub import HfApi, hf_hub_download

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, 'data/freight/news')
args = [a for a in sys.argv[1:] if not a.startswith('--')]
SCR, years = args[0], [int(y) for y in args[1:]] or list(range(1900, 1926))
GIT = '--no-git' not in sys.argv
CLASS = '--class' in sys.argv  # second pass: class-rate items (first class, second class...) with no commodity word
REPO = 'biglam/AmericanStories-parquet'

ANCHOR = re.compile(r"freight|tariff|\brates? (?:on|from|to|of|for)\b|per (?:100|hundred|cwt|car\b|carload|ton)|car ?load rate|\bhaul", re.I)
COMMOD = re.compile(r"\b(wheat|corn|oats|rye|barley|grain|flour|meal|hay|cattle|hogs|sheep|live ?stock|cotton|cotton ?seed|tobacco|potatoes|apples|peaches|melons|fruit|vegetables|butter|eggs|poultry|fertili[sz]ers?|guano|coal|lumber|cement|lime|salt|sugar)\b", re.I)
NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?\s*(?:½|¼|¾|1/2|1/4|3/4)?\s*(?:c\b|c\.|cts?\b\.?|cents?\b|¢))|(\$\s?\d[\d,]*(?:\.\d\d)?)|(\d+(?:\.\d+)?\s*(?:cents?\s+)?(?:a|per)\s+(?:hundred|100|cwt|bushel|bu\b|ton|car))", re.I)
RAIL = re.compile(r"freight|rail ?road|railway|r\.\s?r\.|tariff|car ?load|shipp|haul|interstate commerce|commission", re.I)
W = 350

CLASSW = re.compile(r"\b(first|second|third|fourth|fifth|sixth|1st|2d|2nd|3d|3rd|4th|5th|6th)[- ]class\b|class rates?|merchandise|less than car ?load|l\.\s?c\.\s?l", re.I)

def windows(text):
    spans = []
    for m in ANCHOR.finditer(text):
        a, b = max(0, m.start() - W), min(len(text), m.end() + W)
        if spans and a <= spans[-1][1]:
            spans[-1][1] = b
        else:
            spans.append([a, b])
    for a, b in spans:
        s = text[a:b]
        if CLASS:
            c = [m.group(0) for m in CLASSW.finditer(s)]
            if c and not COMMOD.search(s) and NUM.search(s) and RAIL.search(s):
                yield s, sorted({x.lower() for x in c})
            continue
        c = COMMOD.findall(s)
        if c and NUM.search(s) and RAIL.search(s):
            yield s, sorted({x.lower() for x in c})

api = HfApi(token='dummy')
files = sorted(f.path for f in api.list_repo_tree(REPO, repo_type='dataset', recursive=True)
               if getattr(f, 'path', '').endswith('.parquet'))
for y in years:
    pre = 'classsnip' if CLASS else 'snippets'
    sp, dp = os.path.join(OUT, f'{pre}_{y}.csv.gz'), os.path.join(OUT, f'denoms_{y}.csv.gz')
    if os.path.exists(sp) and (CLASS or os.path.exists(dp)):
        print(y, 'done already'); continue
    shards = [f for f in files if f.startswith(f'{y}/')]
    den, nsn = {}, 0
    tmp = sp + '.part'
    with gzip.open(tmp, 'wt', newline='') as fo:
        w = csv.writer(fo)
        w.writerow(['article_id', 'lccn', 'date', 'newspaper_name', 'page', 'headline', 'commodities', 'snippet'])
        for sh in shards:
            p = hf_hub_download(REPO, sh, repo_type='dataset', token='dummy', local_dir=SCR)
            con = duckdb.connect()
            for lccn, n, d in con.execute(f"""
                select regexp_extract(article_id, '_(sn\\d+|\\d{{8,10}})_', 1) l, count(*), count(distinct date)
                from read_parquet('{p}') group by l""").fetchall():
                a = den.setdefault(lccn, [0, 0]); a[0] += n; a[1] = max(a[1], d)
            rows = con.execute(f"""
                select article_id, regexp_extract(article_id, '_(sn\\d+|\\d{{8,10}})_', 1), date, newspaper_name, page, headline, article
                from read_parquet('{p}')
                where regexp_matches(article, '(?i)(freight|tariff|rates? (on|from|to)|per (100|hundred|cwt))')""").fetchall()
            con.close()
            for aid, lccn, date, name, page, head, art in rows:
                for s, c in windows(art or ''):
                    w.writerow([aid, lccn, date, name, page, (head or '').replace('\n', ' ')[:120], ';'.join(c), s.replace('\n', ' ')])
                    nsn += 1
            os.remove(p)
            print(y, sh, 'candidates', len(rows), 'snippets so far', nsn, flush=True)
    os.replace(tmp, sp)
    if not CLASS:
        with gzip.open(dp, 'wt', newline='') as fo:
            w = csv.writer(fo); w.writerow(['lccn', 'year', 'articles', 'issue_days_max_shard'])
            for l, (n, d) in sorted(den.items()):
                w.writerow([l, y, n, d])
    print(y, 'snippets', nsn, flush=True)
    if GIT:
        subprocess.run(['git', '-C', ROOT, 'add', sp] + ([] if CLASS else [dp]), check=True)
        subprocess.run(['git', '-C', ROOT, 'commit', '-q', '-m', f'Freight news scan{" (class pass)" if CLASS else ""}: {y} snippets\n\nCo-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>\nClaude-Session: https://claude.ai/code/session_017NT9s5F7fzbXiiKzyxk8ik'], check=True)
        for i in range(4):
            if subprocess.run(['git', '-C', ROOT, 'push', '-q', 'origin', 'claude/freight-rates']).returncode == 0:
                break
