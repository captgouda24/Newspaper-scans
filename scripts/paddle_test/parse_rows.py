"""Turn OCR text (Paddle or LoC) of an issue's market crops into price rows with a cheap text model (Claude Haiku).

python3 scripts/paddle_test/parse_rows.py SAMPLE.json PARAMS_DIR TEXT.jsonl OUT.jsonl [--workers 4] [--pages]
One `claude -p --model haiku` call per issue (all its crops' text together; --pages: its full-page texts instead).
OUT: {"issue", "rows": [{"commodity","grade","price","per","local"}], "cost_usd", "secs", "raw"}
"""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor

PROMPT = """Below is OCR text from part of one issue of a small-town American newspaper: {paper}, {date}.
Your job: list every LOCAL market price in it, one per line, as tab-separated fields:
commodity<TAB>grade or variety (or -)<TAB>price exactly as printed<TAB>unit (or -)<TAB>L or D

- L = local: prices in the paper's own town or nearby ("Local Markets", "{town} Markets", "Corrected weekly by...",
  "Prices paid for produce", a dealer's buying list). D = a distant big-city market (Chicago, Kansas City, Omaha,
  St. Louis, New York, Toledo, Liverpool, ...): list those lines too but mark them D.
- Farm produce, grain, live stock, hay, wood, hides, wool, poultry, dairy, and groceries in a local price list.
- Skip store advertisements, crop statistics and prose without a price list.
- Copy the price as printed (e.g. 60@65, $1.25, 12½, 3 50@3 75, 20c). One line per printed price; buying and
  selling columns are separate lines. Never invent a price the text does not show; if the OCR is garbled, give
  your best reading of the digits.
- Output only the lines, no header, no commentary. If there are no prices, output the single word NONE.

OCR TEXT:
{text}
"""


def run(item):
    iid, prm, text = item
    p0 = prm["pages"][0]
    pr = PROMPT.format(paper=p0.get("paper", ""), date=p0.get("pub_date", ""), town=(p0.get("place") or "").title(), text=text)
    t0 = time.time()
    for k in range(3):
        r = subprocess.run(["claude", "-p", "--model", "haiku", "--output-format", "json", "--tools", ""],
                           input=pr, capture_output=True, text=True, timeout=600)
        try:
            j = json.loads(r.stdout); break
        except Exception:
            time.sleep(10)
    else:
        return dict(issue=iid, rows=[], error=r.stderr[-500:])
    raw = j.get("result", "")
    rows = []
    for ln in raw.splitlines():
        f = [x.strip() for x in ln.split("\t")]
        if len(f) >= 5 and f[2]:
            rows.append(dict(commodity=f[0], grade=None if f[1] == "-" else f[1], price=f[2], per=None if f[3] == "-" else f[3],
                             local=f[4].upper().startswith("L")))
    return dict(issue=iid, rows=rows, cost_usd=j.get("total_cost_usd"), secs=round(time.time() - t0, 1), raw=raw,
                usage=j.get("usage"))


def main():
    S = json.load(open(sys.argv[1])); PD = sys.argv[2]; T = {}
    for l in open(sys.argv[3]):
        d = json.loads(l); T[d["img"]] = d["text"]
    out = sys.argv[4]; W = int(sys.argv[sys.argv.index("--workers") + 1]) if "--workers" in sys.argv else 4
    pages = "--pages" in sys.argv
    done = {json.loads(l)["issue"] for l in open(out)} if os.path.exists(out) else set()
    items = []
    for s in S:
        if s["issue"] in done:
            continue
        if pages:
            imgs = [os.path.join(os.path.dirname(sys.argv[3]) or ".", "data", s["issue"], f"page_s{q:02d}.jpg") for q in s.get("pages", [])]
            imgs = [i for i in T if any(i.startswith(x[:-4].replace("./", "")) for x in imgs)]
            imgs = sorted(i for i in T if f"/{s['issue']}/page_s" in i)
        else:
            imgs = [i for i in T if f"/{s['issue']}/" in i and "/page_s" not in i]
        if not imgs:
            continue
        text = "\n\n".join(f"--- crop {k + 1} ---\n{T[i]}" for k, i in enumerate(sorted(imgs)))
        items.append((s["issue"], json.load(open(os.path.join(PD, s["issue"] + ".json"))), text))
    with ThreadPoolExecutor(W) as ex, open(out, "a") as f:
        for res in ex.map(run, items):
            f.write(json.dumps(res) + "\n"); f.flush()
            print(res["issue"], len(res["rows"]), res.get("cost_usd"), flush=True)


if __name__ == "__main__":
    main()
