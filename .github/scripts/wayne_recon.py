"""Recon of the City of Wayne, Nebraska newspaper archive (https://newspapers.cityofwayne.org:8443).

Runs on GitHub Actions (port 8443 is not reachable from cloud sessions). Fetches robots.txt, the front page and a
small breadth-first sample of same-host links (at most RECON_MAX pages, one request at a time, DELAY s apart), and
saves each response (HTML/text whole, binaries truncated) with an index.tsv under output/wayne_recon/.
Also checks Hugging Face write access to the private dataset captgouda24/newspaper-scans-data.
Usage: python3 -I .github/scripts/wayne_recon.py [extra start URLs...]
"""
import os, re, sys, time, urllib.parse
import requests

BASE = "https://newspapers.cityofwayne.org:8443"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
OUT = "output/wayne_recon"
MAX = int(os.environ.get("RECON_MAX", "40"))
DELAY = 3.5
os.makedirs(OUT, exist_ok=True)
s = requests.Session()
s.headers["User-Agent"] = UA
rows = []
last = [0.0]


def get(url):
    wait = last[0] + DELAY - time.time()
    if wait > 0:
        time.sleep(wait)
    last[0] = time.time()
    try:
        r = s.get(url, timeout=60, stream=True, allow_redirects=True)
    except Exception as e:
        rows.append((url, "ERR", "", "", "%s: %s" % (type(e).__name__, str(e)[:300])))
        return None, b""
    ct = r.headers.get("content-type", "")
    textlike = any(k in ct for k in ("html", "text", "json", "xml", "javascript"))
    body = b""
    for chunk in r.iter_content(65536):
        body += chunk
        if not textlike and len(body) >= 300_000:
            break
    r.close()
    sp = urllib.parse.urlsplit(r.url)
    name = "%03d_%s" % (len(rows), re.sub(r"[^A-Za-z0-9._-]+", "_", sp.path + "_" + sp.query)[:90])
    with open(os.path.join(OUT, name), "wb") as f:
        f.write(body[:5_000_000])
    with open(os.path.join(OUT, name + ".headers"), "w") as f:
        f.write("GET %s -> %s %s\n" % (url, r.status_code, r.url))
        for k, v in r.headers.items():
            f.write("%s: %s\n" % (k, v))
    rows.append((url, r.status_code, ct, r.headers.get("content-length", len(body)), name))
    return r, body


def links(base, body):
    out = []
    for m in re.finditer(rb'(?:href|src|action)\s*=\s*["\']([^"\'#]+)', body, re.I):
        u = urllib.parse.urljoin(base, m.group(1).decode("utf-8", "replace"))
        if urllib.parse.urlsplit(u).netloc == urllib.parse.urlsplit(BASE).netloc:
            out.append(u)
    return out


starts = [BASE + "/robots.txt", BASE + "/"] + sys.argv[1:]
queue, seen = list(starts), set()
fails = 0
while queue and len(seen) < MAX:
    u = queue.pop(0)
    if u in seen:
        continue
    seen.add(u)
    r, body = get(u)
    fails = fails + 1 if (r is None or r.status_code in (403, 429) or r.status_code >= 500) else 0
    if fails >= 3:
        rows.append(("STOP", "3 failures in a row", "", "", ""))
        break
    if r is not None and "html" in r.headers.get("content-type", ""):
        for l in links(r.url, body):
            if l not in seen and l not in queue and not l.lower().endswith(
                    (".css", ".png", ".gif", ".ico", ".jpg", ".woff", ".woff2", ".svg")):
                queue.append(l)
with open(os.path.join(OUT, "index.tsv"), "w") as f:
    f.write("url\tstatus\tcontent_type\tlength\tfile\n")
    for row in rows:
        f.write("\t".join(str(x) for x in row) + "\n")
with open(os.path.join(OUT, "unvisited.txt"), "w") as f:
    f.write("\n".join(q for q in queue if q not in seen) + "\n")

# Hugging Face write check (private dataset only; never the public newspaper-ads-data).
msg = []
try:
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    who = api.whoami()
    msg.append("whoami: %s; token role: %s" % (who.get("name"), ((who.get("auth") or {}).get("accessToken") or {}).get("role")))
    repo = "captgouda24/newspaper-scans-data"
    info = api.dataset_info(repo)
    msg.append("dataset private=%s" % info.private)
    if info.private:
        api.upload_file(
            path_or_fileobj=(b"City of Wayne, Nebraska newspaper archive (newspapers.cityofwayne.org:8443), 1870-1922 issues.\n"
                             b"Terms (https://www.cityofwayne.org/629/Newspapers): all material remains the property of the Wayne Herald;\n"
                             b"available for personal research. Private research copy; collected by .github/scripts/wayne_collect.py\n"
                             b"(github.com/captgouda24/Newspaper-scans, branch claude/wayne-archive).\n"),
            path_in_repo="wayne/README.txt", repo_id=repo, repo_type="dataset", commit_message="wayne: README (write check)")
        msg.append("upload wayne/README.txt: OK")
except Exception as e:
    msg.append("HF error: %s: %s" % (type(e).__name__, str(e)[:300]))
with open(os.path.join(OUT, "hf_check.txt"), "w") as f:
    f.write("\n".join(msg) + "\n")
print("\n".join(msg))
print("fetched", len(rows))
