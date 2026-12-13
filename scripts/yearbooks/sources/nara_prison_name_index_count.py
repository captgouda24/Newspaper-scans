"""Count rows in NARA's HTML name indexes to the Leavenworth and Atlanta penitentiary inmate case files.

Fetches the ~25 small HTML pages (2 s apart), parses each <tr> into cells, reports row counts, column
headers and the inmate-number range. Writes nothing unless OUT_TSV is given as argv[1].
"""
import re, sys, time, urllib.request

SITES = {
    "leavenworth": ("https://www.archives.gov/kansas-city/finding-aids/leavenworth-penitentiary",
                    ["", "/inmates-b.html", "/inmates-c.html", "/inmates-d-e.html", "/inmates-f-g.html", "/inmates-h.html",
                     "/inmates-i-j-k.html", "/inmates-l.html", "/inmates-m.html", "/inmates-n-o-p.html", "/inmates-q-r.html",
                     "/inmates-s.html", "/inmates-t-u-v.html", "/inmates-w-y-z.html"]),
    "atlanta": ("https://www.archives.gov/atlanta/finding-aids/atlanta-penitentiary",
                ["/index.html", "/inmates-c-d.html", "/inmates-e-f-g.html", "/inmates-h-i-j.html", "/inmates-k-l.html",
                 "/inmates-m-n.html", "/inmates-o-p-q.html", "/inmates-r-s.html", "/inmates-t-z.html"]),
}
out = open(sys.argv[1], "w") if len(sys.argv) > 1 else None
for site, (base, pages) in SITES.items():
    rows, header = [], None
    for p in pages:
        time.sleep(2)
        html = urllib.request.urlopen(urllib.request.Request(base + p, headers={"User-Agent": "research-feasibility-probe"}), timeout=60).read().decode("utf-8", "replace")
        for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S | re.I):
            cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", c)).strip() for c in re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", tr, re.S | re.I)]
            if not cells:
                continue
            if any(c.lower().startswith(("inmate number", "last name")) for c in cells):
                header = header or cells
                continue
            rows.append(cells)
            if out:
                out.write(site + "\t" + "\t".join(cells) + "\n")
    nums = []
    for r in rows:
        for c in r:
            if re.fullmatch(r"\d{1,6}", c):
                nums.append(int(c)); break
    print(site, "rows", len(rows), "header", header, "num range", (min(nums), max(nums)) if nums else None, "distinct nums", len(set(nums)))
    print("  sample", rows[:2], rows[-1:])
