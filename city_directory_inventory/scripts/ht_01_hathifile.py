#!/usr/bin/env python3
"""HathiTrust stage 1: find directory / gazetteer candidates in the full Hathifile.

- finds the newest hathi_full_YYYYMMDD.txt.gz via hathi_file_list.json
- downloads it to raw/hathifiles/ (gitignored) unless already there
- stream-filters it (gzip, never decompressed to disk) and writes interim/ht_candidates.tsv
- writes interim/ht_01_summary.json (counts, sha256) for ht_03

Filter (generous; ht_03 makes the final call):
  title  : director(y|ies) | gazet(t)eer | adressbuch  (a 'blue book' only qualifies if it says directory)
  date   : rights_date_used 1870-1935, or 9999/blank (serial / unknown), or a 1870-1935 year in the enumcron
  place  : pub_place in an in-scope state (ilu inu iau ksu miu mnu mou nbu ndu sdu ohu wiu oku dku), or
           a US / unknown pub_place where title or imprint names an in-scope state or in-scope city.
Usage: nice -n 19 python3 ht_01_hathifile.py [--file path.gz] [--no-download]
"""
import argparse
import csv
import datetime as dt
import gzip
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ht_common import (RAW, INTERIM, UA, MARC_STATE, STATE_NAMES, load_city_index)  # noqa: E402

LIST_URL = "https://www.hathitrust.org/files/hathifiles/hathi_file_list.json"
FIELDS = ("htid access rights ht_bib_key description source source_bib_num oclc_num isbn issn lccn "
          "title imprint rights_reason_code rights_timestamp us_gov_doc_flag rights_date_used pub_place "
          "lang bib_fmt collection_code content_provider_code responsible_entity_code "
          "digitization_agent_code access_profile_code author").split()
OUT_FIELDS = ["htid", "access", "rights", "ht_bib_key", "description", "source", "source_bib_num",
              "oclc_num", "title", "imprint", "rights_date_used", "pub_place", "lang", "bib_fmt",
              "collection_code", "content_provider_code", "digitization_agent_code", "author",
              "geo_reason"]

TITLE_RE = re.compile(r"\bdirector(?:y|ies|ys)\b|\bgazet+e+r|\badre?ss-?b(?:u|ü)ch|\bdirectorio\b",
                      re.I)
YEAR_RE = re.compile(r"(?<!\d)(1[89]\d\d)(?!\d)")
# words that, without a state, are too ambiguous to pull in an out-of-state-published record
AMBIG = set("""washington lincoln columbus springfield jackson franklin clinton marion madison richmond
independence portland auburn lebanon salem warren monroe jefferson lexington princeton columbia canton
hamilton dover logan aurora paris athens troy ashland newark lancaster mexico nevada louisiana butler
liberty marshall albion niles monmouth peru decatur wilmington charleston georgetown bristol concord
manchester albany rochester hudson cambridge oxford greenville jamestown wellington burlington superior
geneva york sidney delaware kent norwalk medina shelby benton carthage lockport ottawa vincennes
bloomington elgin mount vernon washington court house kansas oklahoma iowa ohio ironton urbana
frankfort plymouth valparaiso fremont alliance belleville grafton madison hebron crete seward wayne
glasgow brookfield rolla cherokee boone perry humboldt fairfield independence virginia charlotte
harrisburg bridgeport portsmouth augusta alexandria knoxville manhattan berlin holland napoleon webster
spencer lawrence newton olney vinton alma watertown""".split()) | {
    "lake city", "garden city", "hartford city", "mount vernon", "washington court house", "kansas city"}


def latest_full():
    req = urllib.request.Request(LIST_URL, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        lst = json.load(r)
    full = sorted([x for x in lst if x.get("full")], key=lambda x: x["filename"])
    return full[-1]


def build_geo_regexes():
    st_alts = []
    for st, names in STATE_NAMES.items():
        for n in names:
            if n in ("O.", "Ia.", "Dak.") or len(n) < 4:
                continue
            st_alts.append(re.escape(n))
    state_re = re.compile(r"(?<![A-Za-z])(?:" + "|".join(sorted(st_alts, key=len, reverse=True)) +
                          r")(?![A-Za-z])")
    cities = [c for c in load_city_index(min_pop=2500) if c not in AMBIG and len(c) >= 4]
    # chunk the alternation so the regex stays fast
    city_re = re.compile(r"\b(?:" + "|".join(re.escape(c) for c in
                                             sorted(cities, key=len, reverse=True)) + r")\b", re.I)
    return state_re, city_re, len(cities)


def date_ok(rec):
    d = (rec["rights_date_used"] or "").strip()
    ys = [int(y) for y in YEAR_RE.findall(rec["description"] or "")]
    if any(1870 <= y <= 1935 for y in ys):
        return True
    if ys:  # enumcron gives years, all outside the window
        return False
    if d.isdigit() and 1870 <= int(d) <= 1935:
        return True
    return d in ("", "9999", "0000")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--file")
    ap.add_argument("--no-download", action="store_true")
    a = ap.parse_args()
    os.makedirs(os.path.join(RAW, "hathifiles"), exist_ok=True)
    os.makedirs(INTERIM, exist_ok=True)
    if a.file:
        path = a.file
        fname = os.path.basename(path)
    else:
        info = latest_full()
        fname = info["filename"]
        path = os.path.join(RAW, "hathifiles", fname)
        if not os.path.exists(path) or os.path.getsize(path) != info["size"]:
            if a.no_download:
                sys.exit(f"missing {path}")
            subprocess.check_call(["curl", "-sS", "-f", "-C", "-", "-A", UA, "-o", path, info["url"]])
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 22), b""):
            sha.update(chunk)
    sha = sha.hexdigest()

    state_re, city_re, ncity = build_geo_regexes()
    n_total = n_title = n_date = n_keep = 0
    by_reason = {}
    out_path = os.path.join(INTERIM, "ht_candidates.tsv")
    with gzip.open(path, "rt", encoding="utf-8", errors="replace") as f, \
            open(out_path, "w", newline="", encoding="utf-8") as out:
        w = csv.DictWriter(out, OUT_FIELDS, delimiter="\t", extrasaction="ignore",
                           quoting=csv.QUOTE_MINIMAL)
        w.writeheader()
        for line in f:
            n_total += 1
            parts = line.rstrip("\n").split("\t")
            if len(parts) < len(FIELDS):
                parts += [""] * (len(FIELDS) - len(parts))
            rec = dict(zip(FIELDS, parts))
            title = rec["title"]
            if not TITLE_RE.search(title):
                continue
            n_title += 1
            if not date_ok(rec):
                continue
            n_date += 1
            pp = (rec["pub_place"] or "").strip().lower()
            reason = ""
            if pp in MARC_STATE:
                reason = "pub_place:" + pp
            elif pp == "" or pp.endswith("u") or pp in ("xx", "xxu", "|||", "us"):
                text = title + " | " + rec["imprint"]
                m = state_re.search(text)
                if m:
                    reason = "state-named:" + m.group(0)
                else:
                    m = city_re.search(title)
                    if m:
                        reason = "city-named:" + m.group(0)
            if not reason:
                continue
            n_keep += 1
            by_reason[reason.split(":")[0]] = by_reason.get(reason.split(":")[0], 0) + 1
            rec["geo_reason"] = reason
            for k in rec:
                rec[k] = (rec[k] or "").replace("\t", " ").replace("\r", " ").strip()
            w.writerow(rec)

    print(f"{fname}: rows={n_total} title_hits={n_title} date_ok={n_date} kept={n_keep} {by_reason} "
          f"(city names used={ncity})")
    # summary consumed by ht_03 (which writes sources_checked_hathitrust.csv)
    with open(os.path.join(INTERIM, "ht_01_summary.json"), "w") as f:
        json.dump({"hathifile": fname, "sha256": sha, "size": os.path.getsize(path),
                   "date_checked": dt.date.today().isoformat(), "rows": n_total,
                   "title_hits": n_title, "date_ok": n_date, "kept": n_keep,
                   "kept_by_reason": by_reason}, f, indent=1)

if __name__ == "__main__":
    main()
