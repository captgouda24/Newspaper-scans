"""Summarize HathiTrust holdings for the shipments/terminal/freight series from a filtered hathifile
(hathi_full_20261201.txt.gz streamed through grep; see notes/shipments_terminal.md). Output: one row per
(series, HT bib record): number of items, full-view items, enumeration sample."""
import csv, re, sys, collections
SRC = sys.argv[1]; OUT = sys.argv[2]
SERIES = [
 ("IA RR commissioners", r"board of railroad commissioners", r"iowa|des moines"),
 ("KS RR commissioners", r"board of railroad commissioners|railroad commissioners", r"kansas|topeka"),
 ("NE Board of Transportation", r"board of transportation|state railway commission", r"nebraska|lincoln"),
 ("MN RR commissioner / RR & Warehouse Comm.", r"railroad commissioner|railroad and warehouse|railroad & warehouse", r"minnesota|st\.? paul|minneapolis"),
 ("IL RR & Warehouse Comm.", r"railroad and warehouse|railroad & warehouse", r"illinois|springfield"),
 ("MI Commissioner of Railroads", r"commissioner of railroads|railroad commissioner", r"michigan|lansing"),
 ("OH Commissioner of Railroads and Telegraphs", r"commissioner of railroads", r"ohio|columbus"),
 ("WI RR commissioner", r"railroad commission", r"wisconsin|madison"),
 ("ND/SD/Dakota RR commissioners", r"railroad commission", r"dakota|bismarck|pierre"),
 ("MO RR & Warehouse / Bureau of Labor Statistics", r"railroad and warehouse|bureau of labor statistics", r"missouri|jefferson city"),
 ("CO RR commissioner", r"railroad commissioner", r"colorado|denver"),
 ("Chicago Board of Trade annual report", r"trade and commerce of chicago|board of trade of the city of chicago", r""),
 ("Minneapolis Chamber of Commerce", r"chamber of commerce", r"minneapolis"),
 ("Duluth Board of Trade", r"board of trade", r"duluth"),
 ("Milwaukee Chamber of Commerce", r"chamber of commerce", r"milwaukee"),
 ("St. Louis Merchants' Exchange", r"merchants.? exchange|trade and commerce of (saint|st\.?) louis", r""),
 ("Kansas City Board of Trade", r"board of trade|trade and commerce of kansas city", r"kansas city"),
 ("Omaha Grain Exchange / Board of Trade", r"grain exchange|board of trade", r"omaha"),
 ("Toledo Produce Exchange", r"produce exchange", r"toledo"),
 ("Detroit Board of Trade", r"board of trade", r"detroit"),
 ("Cincinnati Chamber of Commerce", r"chamber of commerce", r"cincinnati"),
 ("New York Produce Exchange", r"produce exchange", r"new york|n\.y\."),
 ("Buffalo Merchants' Exchange / Board of Trade", r"merchants.? exchange|board of trade", r"buffalo"),
 ("Internal commerce of the US (Nimmo et al.)", r"internal commerce of the united states", r""),
 ("Monthly summary of commerce and finance", r"commerce and finance", r"monthly summary|bureau of statistics"),
 ("ICC Statistics of Railways", r"statistics of railways", r""),
 ("Aldrich report", r"wholesale prices, wages, and transportation", r""),
 ("BLS wholesale prices bulletins", r"wholesale prices", r"bureau of labor|labor statistics|bulletin"),
 ("Census of Iowa", r"census of iowa", r""),
 ("Illinois Central RR annual report", r"illinois central", r"annual report|report of the"),
 ("CB&Q annual report", r"chicago, burlington|chicago burlington", r"annual report|report of the"),
 ("Chicago & North Western annual report", r"chicago (and|&) north.?western", r"annual report|report of the"),
 ("CRI&P annual report", r"rock island", r"annual report|report of the"),
 ("CM&StP annual report", r"chicago, milwaukee", r"annual report|report of the"),
 ("Union Stock Yards / live stock exchange", r"union stock yards|live stock exchange|stock yards", r"chicago|kansas city|omaha|st\.? louis|annual"),
]
agg = collections.OrderedDict()
for line in open(SRC, encoding="utf-8", errors="replace"):
    f = line.rstrip("\n").split("\t")
    if len(f) < 17: continue
    htid, access, rights, bib, desc, title, imprint = f[0], f[1], f[2], f[3], f[4], f[11], f[12]
    t = (title + " " + imprint).lower()
    for name, a, b in SERIES:
        if re.search(a, t) and (not b or re.search(b, t)):
            k = (name, bib)
            r = agg.setdefault(k, dict(series=name, ht_bib=bib, title=title[:150], imprint=imprint[:80], items=0, full_view=0, enum=[]))
            r["items"] += 1; r["full_view"] += access == "allow"
            if desc: r["enum"].append(desc)
            break
rows = []
for r in agg.values():
    e = r.pop("enum"); r["enum_sample"] = "; ".join(sorted(set(e))[:6]) + (f" ... ({len(set(e))} distinct)" if len(set(e)) > 6 else "")
    r["catalog_url"] = f"https://catalog.hathitrust.org/Record/{r['ht_bib']}"
    rows.append(r)
rows.sort(key=lambda r: (r["series"], -r["items"]))
with open(OUT, "w", newline="") as fo:
    w = csv.DictWriter(fo, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
c = collections.Counter(r["series"] for r in rows)
for s, _, _ in SERIES: print(f"{s}: {c.get(s,0)} records, {sum(r['items'] for r in rows if r['series']==s)} items, {sum(r['full_view'] for r in rows if r['series']==s)} full view")
