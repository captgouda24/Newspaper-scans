"""Rail-arrival candidate sentences from every English Wikipedia article about a US place, read from the
Wikimedia dump on Hugging Face (dataset wikimedia/wikipedia, config 20231101.en; CC BY-SA 4.0 / GFDL).
The live Wikipedia APIs throttle generic User-Agents (HTTP 429), so the dump is used instead.

Keeps articles whose title is "<Name>, <US state>" (the US place-article convention). For each, writes the title,
URL, wiki page id and the sentences that mention a railroad and a year 1826-1925 (see wiki_rail_years.candidates).
Shards are downloaded one at a time and deleted after use (11.6 GB in all).

Usage: python scripts/rail/wiki_dump_rail_sentences.py <scratch dir> <out.jsonl.gz>
"""
import sys, os, re, json, gzip
import pyarrow.parquet as pq
from huggingface_hub import HfApi, hf_hub_download
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from wiki_rail_years import ST, candidates

scratch, outp = sys.argv[1:3]
PAT = re.compile(r"^(.+), (" + "|".join(map(re.escape, ST.values())) + r")$")
api = HfApi(token="dummy")
files = sorted(f.path for f in api.list_repo_tree("wikimedia/wikipedia", repo_type="dataset", path_in_repo="20231101.en"))
done = set()
if os.path.exists(outp + ".shards"): done = set(open(outp + ".shards").read().split())
for fp in files:
    if fp in done: continue
    loc = hf_hub_download("wikimedia/wikipedia", fp, repo_type="dataset", local_dir=scratch, token="dummy")
    t = pq.read_table(loc, columns=["id", "url", "title", "text"])
    n = 0
    with gzip.open(outp, "at") as f:
        for b in t.to_batches():
            for i, u, ti, tx in zip(*[c.to_pylist() for c in b.columns]):
                if not PAT.match(ti): continue
                c = candidates(tx)
                f.write(json.dumps(dict(page_id=int(i), title=ti, url=u, n_chars=len(tx), candidates=c)) + "\n"); n += 1
    os.remove(loc); open(outp + ".shards", "a").write(fp + "\n")
    print(fp, n, flush=True)
