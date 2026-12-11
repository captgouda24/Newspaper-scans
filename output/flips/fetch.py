import sys, time, os, subprocess, json
UA = "newspaper-scans research (audit of market-report misses, paced <=15 req/min; github.com/captgouda24/Newspaper-scans)"
STAMP = "/tmp/claude-0/s/436876487249/scratchpad/flips/.last_fetch"
GAP = 4.5
def fetch(url, out):
    if os.path.exists(out) and os.path.getsize(out) > 0: return 200
    try: last = float(open(STAMP).read())
    except Exception: last = 0
    w = last + GAP - time.time()
    if w > 0: time.sleep(w)
    r = subprocess.run(["curl", "-sS", "-A", UA, "--max-time", "120", "-o", out, "-w", "%{http_code}", url], capture_output=True, text=True)
    open(STAMP, "w").write(str(time.time()))
    code = int(r.stdout or 0)
    if code != 200 and os.path.exists(out): os.remove(out)
    if code in (403, 429): time.sleep(60)
    return code
if __name__ == "__main__":
    print(fetch(sys.argv[1], sys.argv[2]))
