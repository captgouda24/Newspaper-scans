#!/usr/bin/env python3
"""HathiTrust stage 3: build interim/hathitrust_volumes.csv (SPEC volumes schema, one row per htid)
from interim/ht_candidates.tsv (Hathifile rows) + interim/ht_bib_parsed.jsonl (MARC fields).

Also writes interim/ht_excluded.csv (every candidate htid not kept, with the reason) and
interim/sources_checked_hathitrust.csv.

Place: 651/650 geographic '-- Directories' / '-- Gazetteers' subjects > 245 title > 260a imprint place.
Years: enumcron (description) > 260c/264c > Hathifile rights_date_used; kept if the range intersects
1880-1930 (serial volumes with no year at all are kept with low confidence when the serial's run does).
"""
import collections
import csv
import json
import os
import re
import sys
import unicodedata

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ht_common import (INTERIM, STATES, STATE_NAMES, OTHER_STATES, MARC_STATE, YEAR_MIN, YEAR_MAX,  # noqa
                       load_city_index, norm_place, slug, publisher_slug)

COLS = ("state,place,county,place_list,directory_type,title,publisher,year_start,year_end,repository,"
        "repository_id,url,access,ocr_text_available,has_classified_business_section,digitizing_source,"
        "volume_key,match_method,confidence,notes").split(",")


def abbrev_map():
    m = {}
    for st, names in list(STATE_NAMES.items()) + list(OTHER_STATES.items()):
        for n in names:
            m[n.lower().replace(" ", "")] = st
            m[n.lower().replace(" ", "").rstrip(".")] = st
    m["dakota"] = "SD"
    m["dakotaterritory"] = "SD"
    m["indianterritory"] = "OK"
    m["okla.ter."] = "OK"
    m["oklahomaterritory"] = "OK"
    return m


ABBR = abbrev_map()
STATE_FULL = {}
for _st, _names in list(STATE_NAMES.items()) + list(OTHER_STATES.items()):
    STATE_FULL[_names[0].lower()] = _st
STATE_FULL.update({"dakota territory": "SD", "dakota": "SD", "indian territory": "OK",
                   "oklahoma territory": "OK", "northwestern states": "", "middle west": "",
                   "united states": "US", "mississippi river valley": ""})


def state_of_qual(q):
    q = q.split(":")[0].strip().lower().replace(" ", "")
    return ABBR.get(q) or ABBR.get(q.rstrip("."))


# ---------------------------------------------------------------- classification patterns
FLAGS = [
    ("telephone", re.compile(r"telephone|\bphone\b", re.I)),
    ("church", re.compile(r"\bchurch|congregation|parish|diocese|synod|catholic directory|"
                          r"\bclergy|sunday.?school", re.I)),
    ("patrons", re.compile(r"\bpatrons\b|\bpatrons'|plat ?book|\batlas\b", re.I)),
    ("street", re.compile(r"street (directory|guide|index|number)|\bstreets\b.*\bguide", re.I)),
]
EXCLUDE = [
    ("medical/professional directory", re.compile(
        r"physician|medical|\bdental|dentist|surgeon|\bnurses|hospital|osteopath|pharmac|druggist|"
        r"veterinar|lawyers|attorneys|\blegal directory|\bbar\b|architects|engineers", re.I)),
    ("post office / postal list", re.compile(r"post.?offices?|postal (guide|directory)|"
                                             r"\bpostmasters\b|rural (free )?delivery routes", re.I)),
    ("school/college/alumni directory", re.compile(
        r"alumni|graduates|\bstudents?\b|faculty|universit|college|\bschool|teachers|educational|"
        r"fraternit|sororit|\bclass of\b", re.I)),
    ("official/legislative directory", re.compile(
        r"legislat|political directory|general assembly|state senate|house of representatives|"
        r"national guard|official directory|\bofficials\b|blue book|state officers|county officers|"
        r"\bofficial register|congression|civil service|roster of|official (state )?manual|"
        r"municipal (manual|officials)|state government", re.I)),
    ("membership/social directory", re.compile(
        r"social (register|directory)|society|\bclubs?\b|lodges?\b|masonic|odd fellows|"
        r"\bgrand (lodge|chapter|army)|knights of|\bG\.? ?A\.? ?R\b|veterans|women's|[eé]lite|"
        r"\bmembers\b|membership|association|federation|\bunion\b", re.I)),
    ("trade-specific directory", re.compile(
        r"\bbank|insurance|lumber|\bgrain\b|elevator|brew|hardware|jewel|implement|creamer|"
        r"dairy|newspaper|\bpress\b|printers|nursery|nurserymen|florist|\bmin(es|ing)\b|\bcoal|"
        r"\boil\b|petroleum|railroad|railway|shipp(ers|ing)|hotel|automo|motor|garage|labor|"
        r"charit|social service|welfare|librar|museum|live ?stock|breeders|poultry|horse|cattle|"
        r"directors|corporations|manufactur|jobbers|buyers|wholesale|mills?\b|millers|"
        r"canners|contractors|builders|realty|real estate|advertis|theat|music|photograph|"
        r"undertak|funeral|cemeter|baseball|\bsport|bicycle|cigar|tobacco|saloon|liquor|"
        r"clothing|shoe|drug|grocer|bakers|butchers|meat|produce|fruit|seed|fertili|"
        r"farm institute|agricultur(al)? (society|college)|industr|trade (directory|list)|"
        r"exporters|importers|commercial travel|traveling (men|salesmen)|salesmen", re.I)),
    ("government/agency directory", re.compile(
        r"directory of (state|federal|public|government)|agencies|resources|services|"
        r"directory of (the )?(officers|employees)|employees", re.I)),
]
# strong positive phrases: protect from the soft exclusions above
POSITIVE = re.compile(r"city directory|county directory|directory of (the )?(city|town|village|county)|"
                      r"gazetteer|\bcity and county\b|business directory|general directory|"
                      r"annual directory|"
                      r"\b(resident|residence|householders|citizens)\b|farmers'? directory|"
                      r"rural directory|taxpayers|tax-payers|\bvoters\b", re.I)
# geographic (place-name) gazetteers, not business directories: excluded even though 'gazetteer'
HARD_EXCLUDE = re.compile(r"geological survey|board on geographic names|gannett|geographic(al)? "
                          r"(dictionary|names)|place.?names|national gazetteer|of the world|encyclop|"
                          r"cyclop|surface waters|list of (cyclopedias|directories)", re.I)
# national scope: excluded only when no in-scope place/county was identified
NATIONAL = re.compile(r"united states|north america|of america\b|and canada|national directory|"
                      r"international", re.I)
# 'directory of Topeka', 'directory of Moline, ...': case-sensitive proper-noun check
POSITIVE_CS = re.compile(r"\b[Dd]irectory of (the )?[A-Z][a-z]+(,| and| [A-Z]|\.|$)")
COUNTY_HISTORY = re.compile(r"^(the )?(history|past (and|&) present) of\b|historical and biographical|"
                            r"biographical (album|record)|portrait and biographical|history and directory|"
                            r"directory and history|topography, (biography, )?history", re.I)
STRONG_POS = re.compile(r"city directory|county directory|directory of (the )?(city|town|village|borough)|"
                        r"gazet+e+r|general directory|business directory|\bcity and county\b|"
                        r"farmers'? directory|rural directory|farm directory|annual directory of [A-Z]",
                        re.I)
# generic titles for which the place of publication (260a) is taken as the place covered
GENERIC_TITLE = re.compile(r"^\[?(the )?((annual|general|city|official|new|complete) )*"
                           r"(city )?director(y|ies)( of the city)?\]?$", re.I)
# collection-level records titled 'Jasper County (Iowa), directories'
TITLE_PLACE = re.compile(r"^(.+?) \(([A-Za-z. ]+)\),? (?:[A-Za-z ]+ )?directories", re.I)
# directory-of-places (not people/businesses): lists of post offices etc.
NOT_DIRECTORY_TYPE = re.compile(r"shippers'? guide|guide to the (railroads|post offices)", re.I)

CLASSIFIED = re.compile(r"business directory|classified|business section|business register|"
                        r"buyers'? guide|merchants|business men|businessmen|"
                        r"gazetteer and business|commercial", re.I)
RURAL = re.compile(r"\brural\b|farmers'?|\bfarm\b|r\.? ?f\.? ?d|rural route|township directory", re.I)
GAZ = re.compile(r"gazet+e+r|state business directory|state directory", re.I)
COUNTY_T = re.compile(r"\bcount(y|ies)\b", re.I)
POSSESSIVE = re.compile(r"^([A-Z][A-Za-z&.,' -]{1,40}?)'s?\s", re.U)


def years_from_text(s):
    """All years 1700-2030 in s; '1905-06'/'1912/13' expand the 2-digit tail."""
    ys = []
    if not s:
        return ys
    for m in re.finditer(r"(?<!\d)(1[789]\d\d|20[0-3]\d)(?:\s*[-/]\s*(\d{4}|\d{2})(?!\d))?", s):
        y1 = int(m.group(1))
        ys.append(y1)
        if m.group(2):
            t = m.group(2)
            y2 = int(t) if len(t) == 4 else int(str(y1)[:2] + t)
            if y2 < y1 and len(t) == 2:
                y2 += 100
            if y1 <= y2 <= y1 + 60:
                ys.append(y2)
    return ys


def clean(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", s or "")).strip(" /:;,.=")


def main():
    cand = list(csv.DictReader(open(os.path.join(INTERIM, "ht_candidates.tsv"), encoding="utf-8"),
                               delimiter="\t"))
    bib = {}
    for line in open(os.path.join(INTERIM, "ht_bib_parsed.jsonl"), encoding="utf-8"):
        d = json.loads(line)
        bib[d["ht_bib_key"]] = d
    city_idx = load_city_index(min_pop=0)
    city_idx_big = load_city_index(min_pop=2500)
    # county lookup from census_places (if the census agent has produced it)
    county_of = {}
    cp = os.path.join(INTERIM, "census_places.csv")
    if os.path.exists(cp):
        for r in csv.DictReader(open(cp, encoding="utf-8")):
            county_of[(r["state"], r["place"].lower())] = r.get("county", "")
    city_re_cache = {}

    def find_cities(text, idx, restrict_state=None):
        """In-scope city names mentioned in text -> list of (name, states)."""
        key = id(idx)
        if key not in city_re_cache:
            names = sorted((c for c in idx if len(c) >= 4), key=len, reverse=True)
            city_re_cache[key] = re.compile(r"\b(" + "|".join(re.escape(n) for n in names) + r")\b", re.I)
        out = []
        for m in city_re_cache[key].finditer(text):
            n = m.group(1).lower()
            if re.match(r"\s+(county|counties|co\.)", text[m.end():], re.I):
                continue
            sts = idx[n]
            if restrict_state and restrict_state not in sts:
                continue
            out.append((m.group(1), sts))
        return out

    county_states = {}
    for (st_, pl_), co_ in county_of.items():
        for co1 in (co_ or "").split("|"):
            if co1:
                county_states.setdefault(co1.lower().replace(" county", ""), set()).add(st_)

    def county_in_title(text, hint):
        """('IL', 'Champaign') for 'Champaign County directory' (county list from census_places,
        else a same-named in-scope city as a proxy for the state)."""
        for m in re.finditer(r"([A-Z][a-z]+(?: [A-Z][a-z]+)?) [Cc]ounty", text):
            nm = re.sub(r"^(The|Of|And) ", "", m.group(1))
            sts = county_states.get(nm.lower()) or city_idx.get(nm.lower()) or set()
            if hint in sts:
                return hint, nm
            if len(sts) == 1:
                return next(iter(sts)), nm
            if not sts and hint and re.search(r"[Cc]ounty (directory|gazetteer)|directory .*of " +
                                               re.escape(nm), text):
                return hint, nm  # county unknown to our lists: state from pub_place/imprint
        return None

    rows, excluded = [], []

    def exclude(c, reason, extra=""):
        excluded.append({"htid": c["htid"], "ht_bib_key": c["ht_bib_key"], "title": c["title"][:250],
                         "description": c["description"], "pub_place": c["pub_place"],
                         "rights_date_used": c["rights_date_used"], "reason": reason, "detail": extra})

    for c in cand:
        b = bib.get(c["ht_bib_key"]) or {}
        notes = []
        t245 = clean(b.get("f245") or c["title"])
        parts = b.get("f245_parts") or {}
        title_core = clean(" ".join(parts.get(k, "") for k in "ab")) or t245
        alt = " | ".join(b.get("f246") or [])
        subjects = b.get("subjects") or []
        text_all = " | ".join([t245, alt] + subjects)

        # ---------------- geography from subjects
        subj_places, subj_states, subj_counties, subj_types = [], [], [], set()
        trade_subject = False
        for s in subjects:
            tag, h = s.split(":", 1)
            segs = [x.strip() for x in h.split(" -- ")]
            low = h.lower()
            if not re.search(r"director|gazetteer|commerce|registers|business", low):
                continue
            if "gazetteer" in low:
                subj_types.add("gazetteer")
            if "telephone" in low:
                subj_types.add("telephone")
            if tag == "650" and segs and not re.match(r"(business enterprises|commerce|merchants|"
                                                      r"city directories|directories)", segs[0], re.I):
                trade_subject = True
            for si, seg in enumerate(segs):
                if si > 0 and STATE_FULL.get(segs[si - 1].lower()) in STATES and \
                        seg.lower() in city_idx and STATE_FULL.get(seg.lower()) is None and not re.match(
                        r"(Directories|Commerce|Gazetteers|Registers|Telephone|Business|Industries|"
                        r"Economic|History|Social|Biography|Statistics|Maps|Description|Manufactures|"
                        r"Officials|Politics|Religion|Census)", seg):
                    subj_places.append((STATE_FULL[segs[si - 1].lower()], norm_place(seg), "city"))
                    continue
                m = re.match(r"^(.+?) \(([^)]+)\)$", seg)
                if m:
                    name, qual = m.group(1), m.group(2)
                    st = state_of_qual(qual)
                    if not st:
                        continue
                    if re.search(r"\bcounty\b", name, re.I):
                        subj_counties.append((st, re.sub(r"\s*County$", "", name, flags=re.I)))
                    elif re.search(r"township|\btwp\b", name + qual, re.I):
                        subj_places.append((st, norm_place(name), "township"))
                    else:
                        subj_places.append((st, norm_place(name), "city"))
                    continue
                st = STATE_FULL.get(seg.lower())
                if st is not None and st != "":
                    subj_states.append(st)
            # 650 $z style: 'Business enterprises -- Kansas -- Directories'
        # ---------------- geography from the title
        title_states = []
        for st, names in list(STATE_NAMES.items()) + list(OTHER_STATES.items()):
            for n in names:
                if len(n) < 4 and n not in ("Mo.", "Ia.", "O."):
                    continue
                if n in ("O.", "Ia."):
                    continue
                if re.search(r"(?<![A-Za-z])" + re.escape(n) + r"(?![A-Za-z])", t245):
                    # 'Kansas City' is a city, not the state
                    if n in ("Kansas",) and re.search(r"Kansas City", t245) and \
                            not re.search(r"Kansas(?! City)", t245):
                        continue
                    if n in ("Washington",):  # too ambiguous in titles (streets, DC)
                        continue
                    if re.search(re.escape(n) + r" (Valley|River|Slope|Basin)", t245) and not re.search(
                            re.escape(n) + r"(?! (Valley|River|Slope|Basin))\b", t245):
                        continue
                    if n in ("Indiana",) and re.search(r"Indiana(polis| Harbor)", t245) and \
                            not re.search(r"Indiana(?!polis| Harbor)", t245):
                        continue
                    title_states.append(st)
                    break
        f26x = (b.get("f260") or []) + (b.get("f264") or [])
        imprint_a = " ".join(" ".join(e.get("all_a", [])) for e in f26x) or c["imprint"]
        imprint_b = clean((f26x[0].get("b") if f26x else "") or "")
        imprint_c = " ".join(e.get("c", "") for e in f26x)
        imprint_states = []
        for m in re.finditer(r",\s*([A-Z][a-z]*\.?\s?(?:[A-Z][a-z]*\.?)?)", imprint_a):
            st = state_of_qual(m.group(1))
            if st:
                imprint_states.append(st)

        mtp = TITLE_PLACE.match(t245)
        if mtp and state_of_qual(mtp.group(2)):
            st_ = state_of_qual(mtp.group(2))
            nm = mtp.group(1)
            if nm.lower() not in city_idx and (nm + " City").lower() in city_idx:
                nm += " City"  # catalog titles like 'Rapid (South Dakota), Directories'
                notes.append("title place completed to '" + nm + "'")
            if re.search(r"\bcount(y|ies)\b", nm, re.I):
                subj_counties.append((st_, re.sub(r"\s*County$", "", nm, flags=re.I)))
            else:
                subj_places.append((st_, norm_place(nm), "city"))
        # ---------------- decide state/place
        state, place, county, place_list, method = "", "", "", [], ""
        in_scope_subj_places = [p for p in subj_places if p[0] in STATES]
        in_scope_counties = [p for p in subj_counties if p[0] in STATES]
        in_scope_states = [s for s in subj_states if s in STATES]
        out_scope = {p[0] for p in subj_places + subj_counties} | set(subj_states)
        out_scope -= set(STATES) | {"US"}
        if in_scope_subj_places:
            _tl = t245.lower()
            in_scope_subj_places.sort(key=lambda p: (_tl.find(p[1].lower().replace("st. ", "saint "))
                                                     if p[1].lower().replace("st. ", "saint ") in _tl
                                                     else (_tl.find(p[1].lower()) if p[1].lower() in _tl
                                                           else 10 ** 6)))
            state, place = in_scope_subj_places[0][0], in_scope_subj_places[0][1]
            place_list = list(dict.fromkeys(p[1] for p in in_scope_subj_places))
            method = "subject-651"
            if in_scope_counties:
                county = in_scope_counties[0][1]
        elif in_scope_counties:
            state, county = in_scope_counties[0]
            place_list = list(dict.fromkeys(p[1] + " County" for p in in_scope_counties))
            method = "subject-651-county"
        elif in_scope_states:
            state = in_scope_states[0]
            place_list = []
            method = "subject-651-state"
        elif subjects and out_scope and not any(s in STATES for s in title_states):
            exclude(c, "out-of-scope geography (subjects)", "|".join(sorted(out_scope)))
            continue
        if not state:
            # title parse: in-scope cities named in the title
            pref = [s for s in title_states if s in STATES]
            if any(s not in STATES for s in title_states) and not pref:
                exclude(c, "out-of-scope geography (title)", "|".join(title_states))
                continue
            hint = pref[0] if pref else (MARC_STATE.get(c["pub_place"].strip().lower())
                                         or (imprint_states[0] if imprint_states else None))
            cities = find_cities(title_core, city_idx, hint) if hint else []
            if not cities:
                cities = find_cities(title_core, city_idx_big)
                if cities and not hint and len(cities[0][1]) > 1:
                    cities = []
            # drop matches that are just the state's name or 'County' fragments
            cities = [x for x in cities if x[0].lower() not in STATE_FULL]
            if cities and not pref and c["pub_place"].strip().lower() not in MARC_STATE and \
                    any(s not in STATES for s in imprint_states):
                exclude(c, "out-of-scope geography (imprint place)", "|".join(imprint_states))
                continue
            if cities:
                st = hint if hint in cities[0][1] else sorted(cities[0][1])[0]
                state, place = st, norm_place(cities[0][0].title() if cities[0][0].islower()
                                              else cities[0][0])
                place_list = list(dict.fromkeys(norm_place(x[0]) for x in cities
                                                if st in x[1]))
                method = "245-title"
            elif county_in_title(title_core, hint):
                state, county = county_in_title(title_core, hint)
                place_list = [county + " County"]
                method = "245-title-county"
            elif pref:
                state = pref[0]
                method = "245-title-state"
            elif hint and c["pub_place"].strip().lower() in MARC_STATE and GENERIC_TITLE.match(
                    clean(parts.get("a") or t245.split(" : ")[0])):
                # generic title ('City directory'): place of publication from 260a
                m = re.match(r"\[?([A-Z][A-Za-z .']+?)\]?,", imprint_a.strip())
                state = hint
                if m and state not in ("",):
                    place = norm_place(m.group(1))
                    place_list = [place]
                method = "260a"
            else:
                exclude(c, "no in-scope geography identified", c["geo_reason"])
                continue
        if state not in STATES:
            exclude(c, "out-of-scope state", state)
            continue
        if not county and place:
            county = county_of.get((state, place.lower()), "")

        # 'Polk's Kansas state gazetteer ... including Kansas City, Mo.' is a state gazetteer
        force_gaz = False
        gm = re.search(r"\b([A-Z][a-z]+(?: [A-Z][a-z]+)?) (?:[Ss]tate )?[Gg]azet+e+r|[Gg]azet+e+r of "
                       r"(?:the [Ss]tate of )?([A-Z][a-z]+(?: [A-Z][a-z]+)?)", t245)
        if gm:
            gname = re.sub(r" State$", "", gm.group(1) or gm.group(2) or "")
            gst = STATE_FULL.get(gname.lower())
            if gst in STATES:
                if place or county:
                    notes.append("also covers " + "|".join(place_list or [place or county]))
                state, place, county, force_gaz = gst, "", "", True
                place_list = []
                method += "+245-state-gazetteer"
        # ---------------- type / flags / exclusions
        tt = t245 + " | " + alt
        flag = ""
        for fname, rx in FLAGS:
            if rx.search(tt) or (fname == "telephone" and "telephone" in subj_types):
                flag = fname
                break
        positive = bool(POSITIVE.search(tt)) or bool(GAZ.search(tt)) or bool(POSITIVE_CS.search(tt))
        if not county:  # county named in the title ('... of Morgan and Scott Counties')
            mc = re.search(r"([A-Z][a-z]+(?: [A-Z][a-z]+)?(?: and [A-Z][a-z]+)?) [Cc]ount(?:y|ies)\b",
                           title_core)
            if mc and not re.match(r"(The|Of|And|Each|Every|Several|Said)\b", mc.group(1)):
                county = mc.group(1).split(" and ")[0]
                cl = [x + " County" for x in mc.group(1).split(" and ")]
                if not place_list:
                    place_list = cl
        main_title = clean(parts.get("a") or t245.split(" : ")[0])
        strong = bool(STRONG_POS.search(t245))
        if True:  # exclusions are checked before flags, so e.g. 'College directory' is not 'telephone'
            ex_reason = ""
            if HARD_EXCLUDE.search(title_core + " | " + " ".join(b.get("f110", []) + b.get("f710", [])
                                                                + b.get("f100", []))):
                ex_reason = "geographic (place-name) gazetteer / encyclopedia, not a directory"
            elif (re.search(r"lakes|rivers|streams|waters", main_title, re.I) and GAZ.search(main_title)) \
                    or re.search(r"\bdictionary\b", main_title, re.I):
                ex_reason = "geographic (place-name) gazetteer / encyclopedia, not a directory"
            elif NATIONAL.search(title_core) and not place and not county:
                ex_reason = "national-scope directory"
            elif NOT_DIRECTORY_TYPE.search(tt):
                ex_reason = "post office / postal list"
            else:
                for reason, rx in EXCLUDE:
                    if rx.search(main_title) and not strong:
                        ex_reason = reason
                        break
            if not ex_reason and trade_subject and not positive and not in_scope_subj_places \
                    and not in_scope_counties:
                ex_reason = "trade-specific directory (subject)"
            if ex_reason:
                exclude(c, ex_reason, "")
                continue
        if not flag and COUNTY_HISTORY.search(title_core) and not re.search(
                r"city directory|county directory|gazetteer", title_core, re.I):
            flag = "county_history"
        state_bus = bool(re.search(r"(state|business|commercial|merchants'?|manufacturers'? and "
                                   r"merchants'?) (directory|register)|business directory", tt, re.I))
        named_state = bool(in_scope_states) or any(s in STATES for s in title_states)
        if not flag and not place and not county and not (
                (GAZ.search(tt) or "gazetteer" in subj_types or state_bus) and named_state):
            exclude(c, "state-level directory that is not a gazetteer/business directory "
                       "(no place identified)", method)
            continue
        if flag:
            dtype = "other"
            notes.append("FLAG:" + flag)
        elif force_gaz or GAZ.search(tt) or "gazetteer" in subj_types or (not place and not county):
            dtype = "state_gazetteer" if not place and not county else (
                "county" if county and not place else "city")
            if dtype == "state_gazetteer":
                place = ""
        elif RURAL.search(tt):
            dtype = "rural"
        elif (county and not place) or (COUNTY_T.search(title_core) and not re.search(
                r"city and county|city directory", title_core, re.I) and not place):
            dtype = "county"
        elif COUNTY_T.search(title_core) and re.search(r"county directory|and county", title_core, re.I):
            dtype = "county" if not re.search(r"city", title_core, re.I) else "city"
            if dtype == "city":
                notes.append("covers city and county")
        elif re.search(r"business directory|business guide|business register", tt, re.I) and \
                not re.search(r"city directory|general directory|resident", tt, re.I):
            dtype = "business"
        else:
            dtype = "city"
        if dtype == "state_gazetteer" and len(place_list) > 1:
            notes.append("multi-place")
        if len(set(in_scope_states + [s for s in title_states if s in STATES])) > 1:
            msts = list(dict.fromkeys(in_scope_states + [s for s in title_states if s in STATES]))
            notes.append("multi-state:" + "|".join(msts))
            if dtype == "state_gazetteer" and not place_list:
                place_list = msts
        if dtype == "county" and county and not place_list:
            place_list = [county + " County"]
        if COUNTY_T.search(title_core) and dtype == "city" and not county:
            m = re.search(r"([A-Z][a-z]+(?: [A-Z][a-z]+)?) [Cc]ounty", title_core)
            if m:
                county = m.group(1)

        # ---------------- years
        enum = c["description"]
        ys = [y for y in years_from_text(enum) if 1700 <= y <= 2030]
        ysrc = "enumcron"
        f008 = b.get("f008") or ""
        d1, d2 = f008[7:11], f008[11:15]
        is_serial = (b.get("leader") or "      s")[7:8] == "s" or c["bib_fmt"] == "SE"
        if not ys and not is_serial:
            ys = [y for y in years_from_text(imprint_c) if 1700 <= y <= 2030]
            ysrc = "260c"
            if not ys:
                ys = years_from_text(t245)
                ysrc = "245-date"
        if not ys:
            rd = c["rights_date_used"]
            if rd.isdigit() and rd not in ("9999", "0000") and 1700 < int(rd) < 2030:
                ys = [int(rd)]
                ysrc = "rights_date_used"
        low_year = False
        if ys:
            y0, y1 = min(ys), max(ys)
            if y1 - y0 > 15 and ysrc == "enumcron":
                notes.append("wide enumcron range")
        else:
            y0 = y1 = None
            low_year = True
        if y0 is not None:
            if y1 < YEAR_MIN or y0 > YEAR_MAX:
                exclude(c, "years outside 1880-1930", f"{y0}-{y1} ({ysrc})")
                continue
        else:
            # serial run from 008
            try:
                a1 = int(d1) if d1.isdigit() else None
                a2 = int(d2) if d2.isdigit() else (9999 if d2.startswith("9999") else None)
            except ValueError:
                a1 = a2 = None
            if a1 and a2 and (a2 < YEAR_MIN or a1 > YEAR_MAX):
                exclude(c, "unknown year; serial run outside 1880-1930", f"008 {d1}-{d2}")
                continue
            if not (a1 and a1 <= YEAR_MAX) and not (strong and not d1.strip()):
                exclude(c, "year unknown and no catalog evidence of 1880-1930", f"008 {d1}-{d2}")
                continue
            notes.append(f"year unknown (enumcron '{enum}'; serial run {d1}-{d2})")

        # ---------------- publisher
        pub = imprint_b
        if not pub:
            m = re.search(r"[,:]\s*([^,;]+?)(,\s*\[?c?\d{4}|$)", c["imprint"])
            pub = clean(m.group(1)) if m else ""
        pub = re.sub(r"^\[|\]$", "", pub)
        if re.fullmatch(r"\[?s\.? ?n\.?\]?|publisher not identified", pub or "", re.I):
            pub = ""
        ps = publisher_slug(pub)
        if ps == "unk":
            m = POSSESSIVE.match(t245)
            if m:
                ps = publisher_slug(m.group(1))
                if not pub:
                    pub = m.group(1).strip() + " (from title)"

        # ---------------- access etc.
        rights = c["rights"]
        if c["access"] == "allow":
            access, ocr = "free_full_view", "Y"
            if rights == "pdus":
                notes.append("pdus: full view in US only")
        else:
            access, ocr = "search_only", "N"
            notes.append("full-text search only")
        notes.append("rights:" + rights)
        has_cls = "Y" if CLASSIFIED.search(tt) else "unknown"
        if dtype == "state_gazetteer" and has_cls == "unknown" and GAZ.search(tt):
            has_cls = "Y" if re.search(r"business|commercial|classified", tt, re.I) else "unknown"
        dig = c["digitization_agent_code"] or c["content_provider_code"]

        ykey = "unk" if y0 is None else (str(y0) if y0 == y1 else f"{y0}-{y1}")
        pslug = "state" if dtype == "state_gazetteer" else slug(place or (county + " county" if county
                                                                         else ""))
        vkey = f"{state}|{pslug}|{ykey}|{ps}"

        conf = "high" if method.startswith("subject") else ("medium" if method.startswith("245")
                                                             else "low")
        if low_year or flag:
            conf = "low"
        elif ysrc not in ("enumcron", "260c") and conf == "high":
            conf = "medium"
        if enum:
            notes.append(f"enumcron:{enum}")
        if re.search(r"research publications|city directories of the united states", alt + " " +
                     " ".join(e.get("b", "") for e in f26x), re.I):
            notes.append("from Research Publications microfilm 'City Directories of the United States'")
        notes.append(f"bib:{c['ht_bib_key']}")
        notes.append(f"contributor:{c['collection_code']}")
        rows.append({
            "state": state, "place": place, "county": county,
            "place_list": "|".join(place_list), "directory_type": dtype,
            "title": t245[:300], "publisher": pub[:120],
            "year_start": "" if y0 is None else y0, "year_end": "" if y1 is None else y1,
            "repository": "HathiTrust", "repository_id": c["htid"],
            "url": "https://hdl.handle.net/2027/" + c["htid"], "access": access,
            "ocr_text_available": ocr, "has_classified_business_section": has_cls,
            "digitizing_source": dig, "volume_key": vkey,
            "match_method": f"{method}; year:{ysrc if y0 is not None else 'unknown'}",
            "confidence": conf, "notes": "; ".join(notes)})

    rows.sort(key=lambda r: (r["state"], r["directory_type"] != "state_gazetteer", r["place"],
                             str(r["year_start"]), r["repository_id"]))
    with open(os.path.join(INTERIM, "hathitrust_volumes.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    with open(os.path.join(INTERIM, "ht_excluded.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, ["htid", "ht_bib_key", "title", "description", "pub_place",
                               "rights_date_used", "reason", "detail"])
        w.writeheader()
        w.writerows(sorted(excluded, key=lambda r: (r["reason"], r["title"], r["htid"])))

    summ = json.load(open(os.path.join(INTERIM, "ht_01_summary.json")))
    by_state = collections.Counter(r["state"] for r in rows)
    by_access = collections.Counter(r["access"] for r in rows)
    by_type = collections.Counter(r["directory_type"] for r in rows)
    by_reason = collections.Counter(r["reason"] for r in excluded)
    nbib = len({r["notes"].split("bib:")[1].split(";")[0] for r in rows})
    with open(os.path.join(INTERIM, "sources_checked_hathitrust.csv"), "w", newline="",
              encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source", "collection", "query", "date_checked", "hit_count", "searched_completely",
                    "notes"])
        w.writerow(["HathiTrust", f"Hathifile {summ['hathifile']} (full; {summ['rows']} items)",
                    "title~director(y|ies)|gazetteer|adressbuch AND (date 1870-1935 | 9999/blank | "
                    "enumcron year 1870-1935) AND (pub_place in ilu inu iau ksu miu mnu mou nbu ndu sdu "
                    "ohu wiu oku dku | US/unknown pub_place naming an in-scope state or city)",
                    summ["date_checked"], summ["kept"], "Y",
                    f"title hits {summ['title_hits']}; date-ok {summ['date_ok']}; candidates "
                    f"{summ['kept']} htids; sha256 {summ['sha256']}"])
        w.writerow(["HathiTrust", "Bibliographic API full records (MARC) for candidate bib keys",
                    "catalog.hathitrust.org/api/volumes/full/json/recordnumber:...",
                    summ["date_checked"], len(bib), "Y",
                    f"kept {len(rows)} volumes from {nbib} bib records; excluded {len(excluded)} "
                    f"({dict(by_reason.most_common())})"])
    print("kept", len(rows), "bibs", nbib, "excluded", len(excluded))
    print("by state", dict(sorted(by_state.items())))
    print("by access", dict(by_access))
    print("by type", dict(by_type))
    print("excluded", dict(by_reason.most_common()))


if __name__ == "__main__":
    main()
