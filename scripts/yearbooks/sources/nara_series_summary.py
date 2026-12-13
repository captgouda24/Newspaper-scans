"""Summarize NARA catalog series: description + how many file units/items are online.

For each series NAID: the series record (title, extent, scope note, arrangement, finding aids), the count
of descendant descriptions, the count flagged availableOnline, and one sample descendant with its
digital-object count. Metadata only; 2 s between requests.
usage: python3 nara_series_summary.py NAID [NAID ...]
"""
import json, sys, time, urllib.request

BASE = "https://catalog.archives.gov/proxy/records/search?limit=1&"


def get(q):
    time.sleep(2)
    with urllib.request.urlopen(urllib.request.Request(BASE + q, headers={"User-Agent": "research-feasibility-probe"}), timeout=120) as r:
        return json.loads(r.read())


for naid in sys.argv[1:]:
    s = get("naId=" + naid)["body"]["hits"]["hits"][0]["_source"]["record"]
    out = {"naId": naid, "title": s.get("title"),
           "coverage": [(s.get("coverageStartDate") or {}).get("logicalDate"), (s.get("coverageEndDate") or {}).get("logicalDate")],
           "fileUnitCount": s.get("fileUnitCount"), "itemCount": s.get("itemCount"),
           "extent": [p.get("extent") for p in s.get("physicalOccurrences") or []],
           "unit": [(p.get("referenceUnits") or [{}])[0].get("name") for p in s.get("physicalOccurrences") or []],
           "scope": (s.get("scopeAndContentNote") or "")[:1500], "arrangement": s.get("arrangement"),
           "findingAids": s.get("findingAids"), "onlineResources": s.get("onlineResources"),
           "microform": s.get("microformPublications")}
    d = get("ancestorNaId=" + naid)
    b = d["body"]
    out["descendants"] = b["hits"]["total"]["value"]
    agg = b.get("aggregations") or {}
    out["availableOnline"] = (agg.get("availableOnline") or {}).get("doc_count")
    out["levels"] = (agg.get("levelOfDescription") or {}).get("buckets")
    out["objectTypes"] = (agg.get("objectType") or {}).get("buckets")
    if b["hits"]["hits"]:
        r = b["hits"]["hits"][0]["_source"]["record"]
        objs = r.get("digitalObjects") or []
        out["sample"] = {"naId": r.get("naId"), "title": r.get("title"), "level": r.get("levelOfDescription"),
                         "nObjects": len(objs), "objFiles": [o.get("objectFilename") for o in objs[:6]],
                         "objUrl0": objs[0].get("objectUrl") if objs else None,
                         "scope": (r.get("scopeAndContentNote") or "")[:600],
                         "dates": [(r.get(k) or {}).get("logicalDate") for k in ("coverageStartDate", "coverageEndDate", "inclusiveStartDate", "inclusiveEndDate")]}
    print(json.dumps(out), flush=True)
