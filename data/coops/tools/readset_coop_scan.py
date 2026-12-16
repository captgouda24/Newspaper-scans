"""Scan the archived market_local readings on queue-state (archive/results/market_local/*.jsonl.gz: lines of
'<path>\t<json string of file content>') plus loose results/market_local/*/issue.json, for co-operative names in
(a) each report's heading / source_text / note and (b) each flagged region's OCR hint (regions.json), which also
catches buying ads that the reader skipped. Reads git objects with `git show` only (no fetch).
usage: python3 -I readset_coop_scan.py <repo> <out_reports.csv> <out_counts.csv>"""
import subprocess, sys, json, gzip, io, re, csv, collections
repo, out_r, out_c = sys.argv[1:4]
REF = "origin/queue-state"
COOP = re.compile(r"(farmers[’'`]?\s*(co-?\s?op|union|elevator|elev\b|eltr|grain\s+(co\b|co\.|company|ass)|equity|exchange|mercantile|shipping)|co-?\s?operative\s+(elev|grain|ass|co\b|co\.|company|exch|soc|store|union)|\bequity\s+(elev|exch|co\b|co\.|company|union|grain|ass))", re.I)
ELEV = re.compile(r"elevator|elev\.|grain co|milling co|mill co|\bmills?\b", re.I)
def lines():
    names = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", REF, "archive/results/market_local/"],
                           capture_output=True, text=True).stdout.split()
    for n in names:
        b = subprocess.run(["git", "-C", repo, "show", f"{REF}:{n}"], capture_output=True).stdout
        for l in gzip.open(io.BytesIO(b), "rt", errors="replace"):
            p, _, c = l.rstrip("\n").partition("\t")
            yield p, c
    loose = subprocess.run(["git", "-C", repo, "ls-tree", "-r", "--name-only", REF, "results/market_local/"],
                           capture_output=True, text=True).stdout.split()
    for n in loose:
        if n.endswith(("issue.json", "regions.json")):
            yield n, json.dumps(subprocess.run(["git", "-C", repo, "show", f"{REF}:{n}"], capture_output=True, text=True).stdout)
cnt = collections.Counter(); rows = []
seen = set()
for p, c in lines():
    if not (p.endswith("/issue.json") or p.endswith("/regions.json")): continue
    tid = p.split("/")[2]
    m = re.match(r"ML_(.+)_(\d{4})(\d{2})(\d{2})e", tid)
    if not m: continue
    lccn, year = m.group(1), int(m.group(2))
    try:
        d = json.loads(json.loads(c))
    except Exception:
        continue
    if p.endswith("issue.json"):
        if (tid, "i") in seen: continue
        seen.add((tid, "i"))
        for k, r in enumerate(d.get("reports", []) or []):
            if r.get("distant") or r.get("report_type") == "securities": continue
            cnt[(lccn, year, "local_reports")] += 1
            st = r.get("source_text") or ""
            if st: cnt[(lccn, year, "with_source_text")] += 1
            txt = " | ".join(str(r.get(x) or "") for x in ("heading", "source_text", "note"))
            for row in r.get("rows", []) or []:
                txt += " | " + str(row.get("section") or "")
            if st and ELEV.search(st): cnt[(lccn, year, "source_elevator_or_mill")] += 1
            if COOP.search(txt):
                cnt[(lccn, year, "report_names_coop")] += 1
                rows.append([tid, lccn, year, "report", r.get("page_seq"), (r.get("heading") or "")[:80], st[:120], COOP.search(txt).group(0), len(r.get("rows") or [])])
    else:
        if (tid, "r") in seen: continue
        seen.add((tid, "r"))
        for g in d.get("regions", []) or []:
            h = g.get("ocr_hint") or ""
            cnt[(lccn, year, "regions")] += 1
            if COOP.search(h):
                cnt[(lccn, year, "region_hint_names_coop")] += 1
                rows.append([tid, lccn, year, "region_hint", g.get("page_seq"), "", h.replace("\n", " ")[:160], COOP.search(h).group(0), ""])
with open(out_r, "w", newline="") as f:
    w = csv.writer(f); w.writerow(["task_id", "lccn", "year", "kind", "page_seq", "heading", "source_text_or_hint", "match", "n_rows"]); w.writerows(rows)
keys = sorted({(a, b) for a, b, _ in cnt})
with open(out_c, "w", newline="") as f:
    w = csv.writer(f); K = ["local_reports", "with_source_text", "source_elevator_or_mill", "report_names_coop", "regions", "region_hint_names_coop"]
    w.writerow(["lccn", "year"] + K)
    for a, b in keys: w.writerow([a, b] + [cnt[(a, b, k)] for k in K])
print(len(rows), "coop rows;", len(keys), "lccn-years")
