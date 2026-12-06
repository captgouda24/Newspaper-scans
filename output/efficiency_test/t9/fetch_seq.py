import csv, os, sys, time, urllib.request, urllib.error
src, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
UA = {"User-Agent": "newspaper-scans-research"}
rows = []
for r in csv.DictReader(open(src)):
    for s in range(1, 60):
        pid = f"{r['lccn']}_{r['dateed']}_s{s:02d}"; p = os.path.join(out, pid + ".xml")
        if not os.path.exists(p):
            u = f"https://chroniclingamerica.loc.gov/lccn/{r['lccn']}/{r['pub_date']}/ed-{int(r['dateed'][-2:])}/seq-{s}/ocr.xml"
            ok = False
            for k in range(3):
                try:
                    b = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=90).read()
                    if b.lstrip().startswith(b"<?xml") or b"<alto" in b[:2000]: open(p, "wb").write(b); ok = True
                    break
                except urllib.error.HTTPError as e:
                    if e.code == 404: break
                    time.sleep(4 * (k + 1))
                except Exception: time.sleep(4 * (k + 1))
            time.sleep(0.4)
            if not ok: break
        rows.append([pid, r["lccn"], r["dateed"], s, p])
    print(r["lccn"], r["pub_date"], "pages", sum(1 for x in rows if x[2] == r["dateed"] and x[1] == r["lccn"]), flush=True)
w = csv.writer(open(os.path.join(out, "pages.csv"), "w", newline="")); w.writerow(["page_id", "lccn", "dateed", "seq", "path"]); w.writerows(rows)
