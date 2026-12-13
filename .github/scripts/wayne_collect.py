"""Collect the 1870-1922 issues of the City of Wayne, Nebraska newspaper archive.

Archive: https://newspapers.cityofwayne.org:8443, a PHP directory lister behind Cloudflare (`/?dir=<path>` lists a
folder; `/<Title (years)>/<decade>/<year>/<YYYY-MM-DD>.pdf` serves one whole-issue PDF with a text layer). Port 8443
is not reachable from cloud sessions, so this runs on GitHub Actions (.github/workflows/wayne_archive.yml).
Owner decision 2026-12-13; terms (https://www.cityofwayne.org/629/Newspapers) accepted by the owner; robots.txt has no
rules. Files go to the PRIVATE Hugging Face dataset captgouda24/newspaper-scans-data under wayne/<title>/<year>/.

Politeness: one request at a time, at least DELAY s from the end of one request to the start of the next, honest
User-Agent; stops (exit 75) after 3 refusals in a row (403/429/5xx or a Cloudflare challenge).
Resumable: the inventory (data/sources/wayne_inventory.tsv) and the done list (data/sources/wayne_files.csv) are
committed to branch claude/wayne-archive after every batch; a new run skips what is in wayne_files.csv.

  python3 -I .github/scripts/wayne_collect.py inventory          # walk the listings (only folders that can hold 1870-1922)
  python3 -I .github/scripts/wayne_collect.py fetch --hours 5     # download, extract text, upload, record
"""
import argparse, csv, hashlib, html, os, re, shutil, signal, subprocess, sys, time, urllib.parse

import requests

BASE = "https://newspapers.cityofwayne.org:8443"
UA = "newspaper-scans research collector (https://github.com/captgouda24/Newspaper-scans)"
DELAY = float(os.environ.get("WAYNE_DELAY", "4"))
Y0, Y1 = 1870, 1922
INV = "data/sources/wayne_inventory.tsv"
FILES = "data/sources/wayne_files.csv"
ERRS = "data/sources/wayne_errors.tsv"
WORK = "work/wayne"
HF_REPO = "captgouda24/newspaper-scans-data"   # private; never the public newspaper-ads-data
FILE_COLS = ["title", "date", "url", "size", "sha256", "hf_path", "pages", "text_chars",
             "market_heading", "commodity_price_lines"]

s = requests.Session()
s.headers["User-Agent"] = UA
_last = [0.0]
_refusals = [0]


class Refused(Exception):
    pass


class FileTimeout(Exception):
    pass


FILE_SECS = 420     # wall-clock limit for one file's request + download (run 2 hung on a trickling download)


def _alarm(signum, frame):
    raise FileTimeout("no complete answer in %d s" % FILE_SECS)


def log(*a):
    msg = time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a)
    print(msg, flush=True)
    os.makedirs(WORK, exist_ok=True)
    with open(os.path.join(WORK, "log.txt"), "a") as f:
        f.write(msg + "\n")


def get(url, stream=False):
    """One polite GET. Returns the response (200) or None (404 etc.); raises Refused after 3 refusals in a row."""
    wait = _last[0] + DELAY - time.time()
    if wait > 0:
        time.sleep(wait)
    try:
        r = s.get(url, timeout=(30, 60), stream=stream)
    except requests.RequestException as e:
        _last[0] = time.time()
        log("ERR", url, type(e).__name__, str(e)[:200])
        _refusals[0] += 1
        if _refusals[0] >= 3:
            raise Refused("3 network errors in a row")
        return None
    challenge = r.headers.get("cf-mitigated") == "challenge"
    if r.status_code in (403, 429) or r.status_code >= 500 or challenge:
        _last[0] = time.time()
        r.close()
        _refusals[0] += 1
        log("REFUSED", r.status_code, "challenge" if challenge else "", url)
        if _refusals[0] >= 3:
            raise Refused("3 refusals in a row (last %s)" % r.status_code)
        time.sleep(60 * _refusals[0])
        return None
    _refusals[0] = 0
    if r.status_code != 200:
        _last[0] = time.time()
        log("HTTP", r.status_code, url)
        r.close()
        return None
    if not stream:
        _last[0] = time.time()
    return r


def years_in(name):
    return [int(y) for y in re.findall(r"(?<!\d)(1[89]\d\d|20\d\d)(?!\d)", name)]


def wanted_dir(name):
    ys = years_in(name)
    return not ys or (min(ys) <= Y1 and max(ys) >= Y0)


def listing(path):
    r = get(BASE + "/?dir=" + urllib.parse.quote(path, safe=""))
    if r is None:
        return None
    t = r.text
    dirs = [re.sub(r"^(\./)+", "", urllib.parse.unquote(m.group(1)).rstrip("/")) for m in re.finditer(r'href="/\?dir=([^"&]+)"\s+class="item dir"', t)]
    files = []
    for m in re.finditer(r'<a href="(/[^"]+)"[^>]*class="item _blank[^"]*"[^>]*>\s*(.*?)\s*</a>\s*</td>\s*'
                         r'<td[^>]*>\s*([^<]*)</td>', t, re.S):
        files.append((html.unescape(m.group(1)), html.unescape(m.group(2)).strip(), m.group(3).strip()))
    here = "" if path in ("./", ".") else path.rstrip("/")
    return [d for d in dirs if d and d != here and d.startswith(here) and len(d) > len(here)], files


def inventory():
    os.makedirs(os.path.dirname(INV), exist_ok=True)
    root = listing("./")
    if root is None:
        sys.exit("front page listing failed")
    todo = [d for d in root[0] if wanted_dir(d)]
    rows = []
    while todo:
        d = todo.pop(0)
        res = listing(d)
        if res is None:
            log("listing failed", d)
            continue
        sub, files = res
        log("listed", d, len(sub), "dirs", len(files), "files")
        todo = [x for x in sub if wanted_dir(x.split("/")[-1])] + todo
        for href, name, size in files:
            title = href.strip("/").split("/")[0]
            m = re.match(r"((1[89]\d\d)-(\d\d)-(\d\d))", name)
            year = int(m.group(2)) if m else (years_in(d.split("/")[-1]) or [0])[-1]
            if Y0 <= year <= Y1:
                rows.append((title, year, m.group(1) if m else "", name, href, size))
    rows.sort()
    with open(INV, "w") as f:
        f.write("title\tyear\tdate\tname\thref\tlisted_size\n")
        for r in rows:
            f.write("\t".join(str(x) for x in r) + "\n")
    log("inventory:", len(rows), "files 1870-1922 ->", INV)


def slug(title):
    t = re.sub(r"\s*\([^)]*\)\s*", "", title).strip().lower()
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")


MKT_HEAD = re.compile(r"(?:^\W*(?:(?:wayne|local|home|the)\s+)?markets?\W*$|\bMARKETS?\b(?!\s+[a-z])|"
                      r"\bMARKET\s+REPORTS?\b|\bGRAIN\s+(?:AND|&)\s+(?:LIVE\s*)?STOCK\b|\bPRODUCE\s+MARKET\b)", re.M)
COMMOD = re.compile(r"\b(wheat|corn|oats|barley|rye|flax|hogs|cattle|steers|cows|butter|eggs|potatoes|hay|"
                    r"chickens|hens|lard|flour|sheep)\b", re.I)
PRICE = re.compile(r"(\$\s?\d|\d\s?(?:c|cts?|cents)\b|@\s*\$?\d|\d\.\d\d|\d+\s*[-@]\s*\d+|\b\d{1,2}[\u00bd\u00bc\u00be]|\d+\s*to\s*\d+)")


CPRICE = re.compile(COMMOD.pattern + r"[^\n]{0,30}?(?:\$\s?\d|\d+\s*@|@\s*\$?\d|\d\s?(?:c|cts?|cents)\b|\d\.\d\d|"
                    r"\b\d+\s*(?:to|-)\s*\d+\b|\b\d{1,2}[\u00bd\u00bc\u00be])", re.I)


def market_stats(text):
    """(market headings, commodity names followed within 30 characters by a price). Layout text: each line is split
    into its columns (runs of 3+ spaces) so multi-column lines are tested piece by piece; OCR is rough, so these are
    signals, not counts of quotations."""
    segs = [g.strip() for ln in text.splitlines() for g in re.split(r"\s{3,}", ln) if g.strip()]
    head = sum(1 for g in segs if MKT_HEAD.search(g))
    lines = sum(len(CPRICE.findall(g)) for g in segs)
    return head, lines


def git_sync(msg):
    subprocess.run(["git", "add", "-f", FILES, ERRS, INV], check=False)
    if subprocess.run(["git", "diff", "--cached", "--quiet"]).returncode == 0:
        return
    subprocess.run(["git", "commit", "-qm", msg], check=True)
    for k in range(5):
        if subprocess.run(["git", "pull", "-q", "--rebase", "origin", "claude/wayne-archive"]).returncode == 0 and \
           subprocess.run(["git", "push", "-q", "origin", "HEAD:claude/wayne-archive"]).returncode == 0:
            return
        time.sleep(20)
    log("git push failed")


def fetch(hours, batch):
    from huggingface_hub import HfApi
    api = HfApi(token=os.environ.get("HF_TOKEN") or None)
    if not api.dataset_info(HF_REPO).private:
        sys.exit("refusing: %s is not private" % HF_REPO)
    t_end = time.time() + hours * 3600
    inv = list(csv.DictReader(open(INV), delimiter="\t"))
    done = set()
    if os.path.exists(FILES):
        done = {r["url"] for r in csv.DictReader(open(FILES))}
    else:
        with open(FILES, "w", newline="") as f:
            csv.writer(f).writerow(FILE_COLS)
    errs = {}
    if os.path.exists(ERRS):
        for ln in open(ERRS).read().splitlines()[1:]:
            u = ln.split("\t")[0]
            errs[u] = errs.get(u, 0) + 1
    else:
        with open(ERRS, "w") as f:
            f.write("url\twhen\terror\n")
    todo = [r for r in inv if BASE + urllib.parse.quote(r["href"]) not in done and errs.get(BASE + urllib.parse.quote(r["href"]), 0) < 2]
    log("inventory", len(inv), "done", len(done), "to do", len(todo))
    stage = os.path.join(WORK, "stage")
    pending, rc, t_batch = [], 0, time.time()

    def flush():
        if not pending:
            return
        api.upload_folder(folder_path=stage, path_in_repo="wayne", repo_id=HF_REPO, repo_type="dataset",
                          commit_message="wayne: %d files (Actions run %s)" % (len(pending), os.environ.get("GITHUB_RUN_ID", "local")))
        with open(FILES, "a", newline="") as f:
            csv.writer(f).writerows(pending)
        n = len(pending)
        pending.clear()
        shutil.rmtree(stage)
        git_sync("wayne: %d more issues on HF (run %s)" % (n, os.environ.get("GITHUB_RUN_ID", "local")))
        log("batch shipped:", n)

    try:
        for r in todo:
            if time.time() > t_end:
                break
            url = BASE + urllib.parse.quote(r["href"])
            sl, year = slug(r["title"]), r["year"]
            folder = r["href"].strip("/").split("/")[-2]
            if re.fullmatch(r"1[89]\d\d", folder):
                year = folder    # the archive's own year folder (one 1910 issue is filed as 1905-05-12.pdf)
            rel = "%s/%s/%s" % (sl, year, re.sub(r"[^A-Za-z0-9._-]+", "_", r["name"]))
            dst = os.path.join(stage, rel)
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            signal.signal(signal.SIGALRM, _alarm)
            signal.alarm(FILE_SECS)
            resp = None
            try:
                resp = get(url, stream=True)
                if resp is None:
                    with open(ERRS, "a") as f:
                        f.write("%s\t%s\t%s\n" % (url, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "no 200"))
                    continue
                h, n = hashlib.sha256(), 0
                with open(dst, "wb") as f:
                    for chunk in resp.iter_content(1 << 16):
                        f.write(chunk); h.update(chunk); n += len(chunk)
            except (requests.RequestException, FileTimeout) as e:
                signal.alarm(0)
                _last[0] = time.time()
                log("download error", url, type(e).__name__, e)
                if resp is not None:
                    resp.close()
                if os.path.exists(dst):
                    os.remove(dst)
                with open(ERRS, "a") as f:
                    f.write("%s\t%s\t%s\n" % (url, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), type(e).__name__))
                _refusals[0] += 1
                if _refusals[0] >= 3:
                    raise Refused("3 failed downloads in a row")
                continue
            finally:
                signal.alarm(0)
            _last[0] = time.time()
            ct = resp.headers.get("content-type", "")
            with open(dst, "rb") as f:
                magic = f.read(5)
            if magic != b"%PDF-":
                log("not a PDF", ct, url)
                os.remove(dst)
                _refusals[0] += 1
                if _refusals[0] >= 3:
                    raise Refused("3 non-PDF answers in a row (challenge page?)")
                with open(ERRS, "a") as f:
                    f.write("%s\t%s\t%s\n" % (url, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "not a PDF: " + ct))
                continue
            pages, text = "", ""
            try:
                info = subprocess.run(["pdfinfo", dst], capture_output=True, text=True, timeout=120).stdout
                m = re.search(r"^Pages:\s+(\d+)", info, re.M)
                pages = m.group(1) if m else ""
                text = subprocess.run(["pdftotext", "-layout", dst, "-"], capture_output=True, text=True,
                                      timeout=300, errors="replace").stdout
            except Exception as e:
                log("text extraction failed", url, e)
            if text.strip():
                with open(dst[:-4] + ".txt" if dst.lower().endswith(".pdf") else dst + ".txt", "w") as f:
                    f.write(text)
            head, lines = market_stats(text)
            pending.append([r["title"], r["date"], url, n, h.hexdigest(), "wayne/" + rel, pages,
                            len(text.strip()), head, lines])
            log("ok", rel, n, "bytes", pages, "pages", len(text), "chars", "mkt", head, lines)
            if len(pending) >= batch or time.time() - t_batch > 1200:
                flush()
                t_batch = time.time()
    except Refused as e:
        log("STOP:", e)
        rc = 75
    flush()
    done = {x["url"] for x in csv.DictReader(open(FILES))}
    rest = [r for r in inv if BASE + urllib.parse.quote(r["href"]) not in done]
    log("done", len(done), "of", len(inv), "remaining", len(rest))
    if not rest or all(errs.get(BASE + urllib.parse.quote(r["href"]), 0) >= 2 for r in rest):
        open(os.path.join(WORK, "ALL_DONE"), "w").close()
    return rc


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["inventory", "fetch"])
    ap.add_argument("--hours", type=float, default=5.0)
    ap.add_argument("--batch", type=int, default=40)
    a = ap.parse_args()
    if a.cmd == "inventory":
        inventory()
    else:
        sys.exit(fetch(a.hours, a.batch))
