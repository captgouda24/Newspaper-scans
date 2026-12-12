#!/usr/bin/env python3
"""Rule-only reading of local market tables from OCR text of market clippings (no language model).
Usage: market_rules.py <regions root> <ocr root> <out root> --titles ca_titles.json [--only ISSUE,...] [--dump]
<regions root>/<issue>/regions.json lists the clippings; <ocr root>/<issue>/r<k>.txt holds each clipping's OCR text, one
printed line per text line (GLM-OCR keeps table rows on one line). Writes <out root>/<issue>/issue.json (market_local/v1).

What it does: finds market headings, decides local or distant from the place named (big-city list, as the feeder does),
and for local reports turns each "commodity ..... price" line into a row. Tables with several towns side by side
become one report per town. Prices are copied from the OCR text, never changed.
What it does not do: price mentions in running prose, and reports with no recognisable heading."""
import argparse, json, re
from pathlib import Path

DIST = re.compile(r"chicago|kansas city|omaha|st\.? ?louis|new[- ]?york|toledo|detroit|buffalo|liverpool|minneapolis|duluth|milwaukee|cincinnati|"
                  r"pittsburg|philadelphia|baltimore|boston|elgin|peoria|st\.? ?joseph|denver|cleveland|indianapolis|louisville|london|new orleans|"
                  r"san francisco|east liberty|albany|montreal|by telegraph|telegraphic|foreign markets?|eastern markets?|general markets?", re.I)
HEAD = re.compile(r"\b(markets?|prices? current|market reports?|price list|prices paid|commercial)\b", re.I)
NUM = r"(?:\$\s?)?(?:\d+[.,]\d+|\d+(?:\s\d\d)?(?!\d)|\.\d+)(?:\s?[½¼¾⅓⅔⅛⅜⅝⅞]|\s\d/\d)?\s?(?:c(?:ts?|ents)?\b\.?|¢)?"
FRAC = r"[½¼¾⅓⅔⅛⅜⅝⅞]\s?c?"
PRICE = rf"(?:{NUM}|{FRAC})(?:\s?(?:@|to|a|—|-)\s?(?:{NUM}|{FRAC})?)?|@\s?{NUM}"
PRICE_RE = re.compile(PRICE)
NUM_NS = NUM.replace(r"\d+(?:\s\d\d)?(?!\d)", r"\d+(?!\d)")
PRICE_NS_RE = re.compile(rf"(?:{NUM_NS}|{FRAC})(?:\s?(?:@|to|a|—|-)\s?(?:{NUM_NS}|{FRAC})?)?|@\s?{NUM_NS}")
LEADER = re.compile(r"\.{2,}|…+|(?:\s\.){2,}")
TOWNS = re.compile(r"(?:St\.? |Mt\.? |Ft\.? |New |East |West |North |South )?[A-Z][a-z]+(?: (?:City|Falls|Rapids|Centre|Center|Cloud|Bluffs|Grove|Creek))?")
SUBTOWN = re.compile(r"^[A-Z][A-Z .']{2,24}\.$")
_T = r"(?:St\.? |Mt\.? |Ft\.? |New |East |West |North |South )?[A-Z][a-z]+(?: (?:City|Falls|Rapids|Centre|Center|Cloud|Bluffs|Grove|Creek))?"
TOWNLINE = re.compile(rf"^{_T}[.,]\s+{_T}(?:[.,]\s+{_T}){{0,3}}\.?$")
UNIT = re.compile(r"(?:\b(?:per|pr\.?|a)\s+(?:\d+\s*)?[A-Za-z.]+|[℔⅌]\s*\w+\.?|\b(?:bbl|bbls|bu|bus|bush|bushel|lb|lbs|doz|dozen|ton|cwt|gal|gallon|cord|sack|head|pair|qt|pk|"
                  r"peck|100\s?lbs?|hundred|keg|box)\b\.?)", re.I)
META = re.compile(r"^(corrected|reported|furnished|revised|buyers? pay|dealers? pay|paying prices|selling prices|the following|office |wholesale\b|retail\b)", re.I)
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATELINE = re.compile(rf"^(?P<place>[A-Z][A-Za-z .,']+?),?\s+(?:{MONTH})\s+\d{{1,2}}(?:st|nd|rd|th)?[,.]?\s*(?:1[89]\d\d)?\.?$", re.I)


def sq(s): return re.sub(r"\s+", "", s or "")


def is_heading(l):
    if len(l) > 70 or not HEAD.search(l): return False
    if re.search(r"\bmarket (?:is|was|has|price|rates?|fairly|dull|firm|steady|quiet|active)\b", l, re.I): return False
    if PRICE_RE.search(re.sub(r"1[89]\d\d", "", l)) and re.search(r"\d", l): return False
    words = re.findall(r"[A-Za-z]+", l)
    caps = sum(1 for w in words if w[0].isupper())
    return bool(words) and caps >= 0.6 * len(words)


def split_label(label, prev):
    """label -> (commodity, grade, per). Ditto marks repeat the commodity above."""
    per = " ".join(m.group(0).strip() for m in UNIT.finditer(label)) or None
    lab = UNIT.sub(" ", label)
    lab = re.sub(r"[.…·•_]{2,}", " ", lab); lab = re.sub(r"\s+", " ", lab).strip(" ,.:;—-\"'")
    ditto = re.match(r"^(?:\"|''|“|”|do\.?|ditto)\s*", lab, re.I)
    if ditto and prev: return prev, (lab[ditto.end():].strip(" ,.") or None), per
    parts = [p.strip() for p in re.split(r"\s*[,—–]\s*|\s+-\s+", lab, maxsplit=1) if p.strip()]
    if not parts: return None, None, per
    return parts[0], (parts[1] if len(parts) > 1 else None), per


def pairs_in_line(l, multi=False):
    """All (label, [prices]) pairs of one printed line; two-column tables give two pairs."""
    rx = PRICE_NS_RE if multi else PRICE_RE
    if LEADER.search(l) and not multi:                 # "Wheat, No. 1...80  Butter...25@28": the leader ends each label
        out = []; segs = LEADER.split(l); label = segs[0]
        for seg in segs[1:]:
            m = rx.match(seg.strip())
            if not m: label = label + " " + seg if not out else seg; continue
            out.append([label, [m.group(0).strip()]]); label = seg.strip()[m.end():]
        return out, (label if out else "")
    out = []; pos = 0
    for m in rx.finditer(l):
        label = l[pos:m.start()]
        if re.fullmatch(r"\s*(?:No\.?|Nos\.?|XX+|X)\s*", label[-5:] if len(label) >= 5 else label, re.I) or re.search(r"\bNo\.?\s*$", label, re.I):
            continue                                    # "No. 1" is a grade, not a price
        if not re.search(r"[A-Za-z]{2}", label):
            if out and not re.search(r"[A-Za-z]", label): out[-1][1].append(m.group(0).strip())   # another price column
            pos = m.end(); continue
        out.append([label, [m.group(0).strip()]]); pos = m.end()
    return out, l[pos:]


PARA = re.compile(r"^([A-Z][A-Za-z .&']{1,34}?)\.?\s*[—–]\s*(.+)$")
SECTIONS = set("""produce grain groceries provisions miscellaneous sundries coffees coffee teas tea fowls poultry fish flour meats meat fruits fruit vegetables hides
lumber seeds seed stock cattle hogs sheep receipts shipments wool leather salt sugars sugar spices oils drugs feed hay wood coal dairy""".split())


PRODUCE = set("""wheat corn oats rye barley flour meal bran hay straw potatoes butter eggs lard tallow cheese beans apples onions hogs cattle sheep calves
beef pork bacon hams shoulders sides chickens turkeys poultry hides pelts wool wood coal salt timothy clover flax seed beeswax feathers honey middlings shorts buckwheat""".split())


def para_rows(l):
    """Rows of one paragraph-style line, or None. The commodity is the capitalised lead before the dash."""
    m = PARA.match(l)
    if not m: return None
    com = m.group(1).strip(" ."); letters = re.sub(r"[^A-Za-z]", "", com)
    if not letters or sum(c.isupper() for c in letters) < 0.7 * len(letters): return None
    rows = []; com = com.title() if com.isupper() else com
    for seg in re.split(r";\s*", m.group(2)):
        pos = 0; grade_keep = None
        for pm in PRICE_RE.finditer(seg):
            before = seg[pos:pm.start()]
            if re.search(r"\bNo\.?\s*$", before, re.I): continue
            g = re.split(r"[.:]\s+", before.strip(" ,."))[-1] if before.strip(" ,.") else ""
            g = UNIT.sub(" ", g); g = re.sub(r"\b(?:at|held|sales?|for|and|are|is|from|the|following|prices?)\b", " ", g, flags=re.I); g = re.sub(r"\s+", " ", g).strip(" ,.-")
            if g: grade_keep = g
            tail = seg[pm.end():pm.end() + 18]; um = UNIT.match(tail.strip())
            rows.append(dict(commodity_text=com, grade_text=grade_keep, prices=[pm.group(0).strip()], per_text=um.group(0).strip(" .,;") if um else None))
            pos = pm.end()
    return rows or None


def parse_text(text, own_city):
    """Return a list of reports found in one clipping's OCR text."""
    lines = [re.sub(r"^#+\s*", "", l).strip() for l in text.splitlines()]
    lines = [l for l in lines if l]
    reports = []; i = 0; consumed = set()
    while i < len(lines):
        sub = bool(SUBTOWN.match(lines[i])) and not (set(re.findall(r"[a-z]+", lines[i].lower())) & SECTIONS) and bool(reports) and not PRICE_RE.search(lines[i]) and i + 1 < len(lines) and bool(PRICE_RE.search(lines[i + 1]))
        if not is_heading(lines[i]) and not sub: i += 1; continue
        heading = lines[i]; j = i + 1; place = None; date_text = source = None; side = "unspecified"; towns = None; rows = []; section = None; pending_source = 0
        if j < len(lines) and is_heading(lines[j]) and not DIST.search(lines[j]): heading += " " + lines[j]; j += 1
        prev = None; misses = 0
        while j < len(lines):
            l = lines[j]
            if is_heading(l): break
            d = DATELINE.match(l)
            if d and not rows: place = d.group("place").strip(" ,."); date_text = l; j += 1; continue
            if META.match(l) and not PRICE_RE.search(re.sub(r"1[89]\d\d", "", l)):
                if re.search(r"correct|report|furnish|revis", l, re.I):
                    source = l
                    if re.search(r"\bby[:.]?$", l, re.I): pending_source = 2
                if re.search(r"buyers? pay|dealers? pay|paying", l, re.I): side = "buying"
                if re.search(r"selling|retail", l, re.I): side = "selling"
                j += 1; continue
            if not rows and towns is None and TOWNLINE.match(l) and j + 1 < len(lines) and len(PRICE_NS_RE.findall(lines[j + 1])) >= 2:
                towns = [t.strip() for t in TOWNS.findall(l)]; j += 1; continue
            if pending_source and not PRICE_RE.search(l) and len(l) < 60:       # "CORRECTED BY" / "PETERSON & LARSON," / "Druggists and Grocers."
                source = (source + " " + l).strip(); pending_source -= 1; j += 1; continue
            pending_source = 0
            pr = para_rows(l) if not towns else None
            if pr:
                for x in pr: x["section"] = section
                rows += pr; prev = pr[-1]["commodity_text"]; misses = 0; j += 1; continue
            if len(l) > 110: misses += 2                      # running text
            if re.fullmatch(r"[A-Za-z .&']{3,24}\.?", l) and set(re.findall(r"[a-z]+", l.lower())) & SECTIONS and len(l.split()) <= 3:
                section = l.strip(" ."); j += 1; continue          # "PRODUCE.", "Groceries." : a section of the same report
            if SUBTOWN.match(l) and rows and not PRICE_RE.search(l): break     # "TOLEDO." starts the next town's list
            if SUBTOWN.match(l) and not rows and not place and not PRICE_RE.search(l): place = l.strip(" .").title(); j += 1; continue
            ps, tail = pairs_in_line(l, multi=bool(towns)) if len(l) <= 110 else ([], "")
            if not ps:
                misses += 1
                if misses >= 3 and rows: break
                if misses >= 4: break
                j += 1; continue
            misses = 0
            for label, prices in ps:
                com, grade, per = split_label(label, prev)
                if not com: continue
                prev = com
                tm = UNIT.match(tail.strip()) if len(ps) == 1 else None
                if tm and not per: per = tm.group(0).strip(" .")
                rows.append(dict(commodity_text=com, grade_text=grade, prices=prices, per_text=per, section=section))
            j += 1
        where = f"{place or ''} {heading}"
        if DIST.search(where) and not (own_city and own_city in where.lower()):
            reports.append(dict(distant=True, heading=heading, market_place=place or (DIST.search(where).group(0).title()), rows=[]))
        elif len(rows) >= 3:
            ncol = max(len(r["prices"]) for r in rows)
            if towns and ncol >= 2:                            # one report per town column
                for k, t in enumerate(towns[:ncol]):
                    rr = [dict(section=t, commodity_text=r["commodity_text"], grade_text=r["grade_text"], price_text=r["prices"][k], per_text=r["per_text"],
                               side="unspecified", legible=True) for r in rows if len(r["prices"]) > k]
                    dist = bool(DIST.search(t)) and not (own_city and own_city in t.lower())
                    if rr: reports.append(dict(distant=dist, heading=heading, market_place=t, date_text=date_text, source_text=source, rows=[] if dist else rr))
            else:
                rr = [dict(section=r.get("section"), commodity_text=r["commodity_text"], grade_text=r["grade_text"], price_text=" ".join(r["prices"]) if len(r["prices"]) > 1 else r["prices"][0],
                           per_text=r["per_text"], side=side, legible=True) for r in rows]
                m = re.match(r"^(?:the\s+)?([A-Z][A-Za-z.' ]+?)\s+(?:retail|wholesale|grain|produce|home|local)?\s*markets?\b", heading, re.I)
                mp = place or (m.group(1).title() if m and m.group(1).lower() not in ("the", "local", "home", "our") else None) or (own_city.title() if own_city else None)
                reports.append(dict(distant=False, heading=heading, market_place=mp, date_text=date_text, source_text=source, rows=rr))
        consumed.update(range(i, j))
        i = max(j, i + 1)
    # tables with no market heading ("Office of Ottumwa Courier, Jan. 12 1870." then a price list): runs of 6+ price lines
    k = 0
    while k < len(lines):
        if k in consumed or len(lines[k]) > 70 or not pairs_in_line(lines[k])[0]: k += 1; continue
        e = k; rr = []; prev = None; section = None
        while e < len(lines) and e not in consumed and len(lines[e]) <= 70:
            ps, _ = pairs_in_line(lines[e])
            if not ps:
                if re.fullmatch(r"[A-Za-z .&']{3,30}\.?", lines[e]) and e + 1 < len(lines) and pairs_in_line(lines[e + 1])[0]: section = lines[e].strip(" ."); e += 1; continue
                break
            for label, prices in ps:
                com, grade, per = split_label(label, prev)
                if com: prev = com; rr.append(dict(section=section, commodity_text=com, grade_text=grade, price_text=prices[0], per_text=per, side="unspecified", legible=True))
            e += 1
        farm = {w for x in rr for w in re.findall(r"[a-z]+", (x["commodity_text"] or "").lower()) if w in PRODUCE}
        if len(rr) >= 6 and len(farm) >= 3:               # a price list of farm produce, not a store's price list
            head = next((lines[h] for h in range(k - 1, max(-1, k - 4), -1) if len(lines[h]) < 60 and not PRICE_RE.search(re.sub(r"1[89]\d\d", "", lines[h]))), None)
            where = head or ""
            if not (DIST.search(where) and not (own_city and own_city in where.lower())):
                reports.append(dict(distant=False, heading=head, market_place=own_city.title() if own_city else None, date_text=None, source_text=None, rows=rr))
        k = max(e, k + 1)
    return reports


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("regions"); ap.add_argument("ocr"); ap.add_argument("out"); ap.add_argument("--titles", required=True)
    ap.add_argument("--only", default=""); ap.add_argument("--dump", action="store_true")
    a = ap.parse_args(); reg, ocr, out = Path(a.regions), Path(a.ocr), Path(a.out); out.mkdir(parents=True, exist_ok=True)
    titles = json.load(open(a.titles)); only = set(x for x in a.only.split(",") if x); n = nl = nr = 0
    for d in sorted(reg.iterdir()):
        if not (d / "regions.json").exists() or (only and d.name not in only): continue
        own = (titles.get(d.name.split("_")[1], {}).get("city") or "").lower()
        reports, seen, pages = [], set(), set()
        for r in json.load(open(d / "regions.json"))["regions"]:
            t = ocr / d.name / (Path(r["file"]).stem + ".txt")
            if not t.exists(): continue
            pages.add(r["page_seq"])
            for rep in parse_text(t.read_text(encoding="utf-8"), own):
                k = (re.sub(r"[^a-z]", "", (rep["heading"] or "").lower() + (rep.get("market_place") or "").lower()),
                     tuple((re.sub(r"[^a-z]", "", x["commodity_text"].lower()), sq(x["price_text"])) for x in rep["rows"][:6]))
                if k in seen: continue                      # overlapping clippings show the same report twice
                seen.add(k)
                mine = [sq(x["price_text"]) for x in rep["rows"]]
                dup = None
                for q in reports:
                    if q["page_seq"] != r["page_seq"] or q["distant"] != rep["distant"]: continue
                    theirs = [sq(x["price_text"]) for x in q["rows"]]
                    if mine and theirs:
                        import collections as _c
                        common = sum((_c.Counter(mine) & _c.Counter(theirs)).values())
                        if common >= 0.6 * min(len(mine), len(theirs)): dup = q; break
                    elif not mine and not theirs and re.sub(r"[^a-z]", "", (q["heading"] or "").lower()) == re.sub(r"[^a-z]", "", (rep["heading"] or "").lower()): dup = q; break
                if dup is not None:
                    if len(rep["rows"]) > len(dup["rows"]): dup.update(rows=rep["rows"], heading=rep["heading"], market_place=rep.get("market_place"))
                    continue
                reports.append(dict(page_seq=r["page_seq"], bbox=r["region_box"], distant=rep["distant"], heading=rep["heading"], market_place=rep.get("market_place"),
                                    date_text=rep.get("date_text"), source_text=rep.get("source_text"), note=None, rows=rep["rows"]))
        od = out / d.name; od.mkdir(exist_ok=True); n += 1; nl += sum(1 for x in reports if not x["distant"]); nr += sum(len(x["rows"]) for x in reports)
        json.dump({"schema": "market_local/v1", "issue": d.name, "pages_checked": sorted(pages), "reports": reports, "screen": {"regions": len(pages)}, "notes": None},
                  open(od / "issue.json", "w"), indent=1, ensure_ascii=False)
        if a.dump:
            for x in reports: print(d.name, "DISTANT" if x["distant"] else "local", x["heading"], "|", x["market_place"], len(x["rows"]))
    print(json.dumps(dict(issues=n, local_reports=nl, rows=nr)))


if __name__ == "__main__":
    main()
