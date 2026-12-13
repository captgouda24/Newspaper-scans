import csv, json, sys, urllib.parse, urllib.request
out = sys.argv[1]
queries = [
 ("bureau_of_education_annual_report", 'title:("report of the commissioner of education") AND date:[1870-01-01 TO 1919-12-31] AND NOT title:(porto rico)'),
 ("accredited_secondary_schools_list", 'title:("accredited secondary schools") AND date:[1910-01-01 TO 1945-12-31]'),
 ("pattersons_directory", 'title:("patterson\'s american") AND date:[1900-01-01 TO 1930-12-31]'),
]
rows = []
for role, q in queries:
    url = "https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(
        [("q", q), ("fl[]", "identifier"), ("fl[]", "title"), ("fl[]", "date"), ("fl[]", "volume"), ("rows", "500"), ("output", "json")])
    d = json.load(urllib.request.urlopen(url, timeout=90))["response"]["docs"]
    for x in d:
        rows.append({"role": role, "ia_publication_date": str(x.get("date", ""))[:10], "ia_identifier": x["identifier"],
                     "title": " ".join(str(x.get("title", "")).split())[:200], "volume": x.get("volume", ""),
                     "url": "https://archive.org/details/" + x["identifier"]})
rows.sort(key=lambda r: (r["role"], r["ia_publication_date"], r["ia_identifier"]))
with open(out, "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
print(len(rows), {r: sum(1 for x in rows if x["role"] == r) for r in set(x["role"] for x in rows)})
