#!/usr/bin/env python3
"""Census place list lookup for the city directory inventory.

    from cdi_places import normalize, load_places
    normalize("MN", "West Duluth and vicinity")  -> ("West Duluth", "St. Louis", "high")
    normalize("IA", "Ft. Dodge")                 -> ("Fort Dodge", "Webster", "high")
    normalize("OH", "Cuyahoga County")           -> ("", "Cuyahoga", "high")

normalize(state, raw_name) -> (place, county, confidence)
  place      census spelling from interim/census_places.csv ("" for a county-level title, or the cleaned
             raw name when nothing matched)
  county     county of the place (first one if the place spans several), or the county of a county title
  confidence "high" (exact match after standard normalisation), "medium" (matched via a variant / former
             name / merged place, or after dropping a "City"-type suffix), "low" (fuzzy match), "" (no match)

The place list (interim/census_places.csv) is built by census_02_build.py. Keys are normalised so that
St./Saint/Ste., Ft./Fort, Mt./Mount, Pt./Point, "City" suffix variants, punctuation, "and vicinity" etc. do
not matter.
"""
import csv
import difflib
import functools
import os
import re
import unicodedata

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PLACES_CSV = os.path.join(ROOT, "interim", "census_places.csv")

try:  # shared state list (SPEC: STATES lives in cdi_common.py)
    from cdi_common import STATES  # noqa: F401
except Exception:  # pragma: no cover
    STATES = ["IL", "IN", "IA", "KS", "MI", "MN", "MO", "NE", "ND", "SD", "OH", "WI", "OK"]

ABBREV = [  # applied to lower-case, punctuation-free text, word-wise
    (r"\bsaint\b", "st"), (r"\bste\b", "st"), (r"\bsainte\b", "st"), (r"\bst\b", "st"),
    (r"\bfort\b", "ft"), (r"\bmount\b", "mt"), (r"\bmont\b(?= )", "mt"), (r"\bpoint\b", "pt"),
    (r"\bport\b(?= )", "port"), (r"\bnorth\b", "n"), (r"\bsouth\b", "s"), (r"\beast\b", "e"),
    (r"\bwest\b", "w"), (r"\bcenter\b", "centre"), (r"\bheights\b", "hts"), (r"\bjunction\b", "jct"),
    (r"\bfalls\b", "falls"), (r"\bcity of\b", ""), (r"\bthe\b", ""),
]
NOISE = [
    r"\band (its )?(vicinity|suburbs|environs)\b.*$", r"\b(&|and) vic(inity)?\b.*$", r"\bvicinity\b",
    r"\bincluding\b.*$", r"\bwith\b.*$", r"\bsuburbs?\b", r"\b(city |business )?directory\b.*$",
    r"\bfor the year.*$", r"\b1[89]\d\d\b.*$",
]
SUFFIXES = [" city", " village", " town", " borough", " township", " twp", " corporation"]
STATE_WORDS = {"IL": "illinois|ill", "IN": "indiana|ind", "IA": "iowa|ia", "KS": "kansas|kan|kans",
               "MI": "michigan|mich", "MN": "minnesota|minn", "MO": "missouri|mo", "NE": "nebraska|neb|nebr",
               "ND": "north dakota|n dak|nd", "SD": "south dakota|s dak|sd", "OH": "ohio|o",
               "WI": "wisconsin|wis", "OK": "oklahoma|okla|ok", "MT": "montana|mont", "WY": "wyoming|wyo",
               "CO": "colorado|colo"}


def _ascii(s):
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()


def key(name, state=None):
    """Normalised lookup key for a place name."""
    s = _ascii(name or "").lower()
    s = s.replace("&", " and ")
    s = re.sub(r"[\.\,'’`\"()\[\]:;!?/\\-]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    if state and state in STATE_WORDS:  # trailing ", Mich." etc.
        s = re.sub(r"\s(" + STATE_WORDS[state] + r")$", "", s)
    for pat, rep in ABBREV:
        s = re.sub(pat, rep, s)
    return re.sub(r"\s+", " ", s).strip()


def clean_title(raw):
    """Strip 'and vicinity', years, 'directory' etc. from a raw place string; keep original casing."""
    s = re.sub(r"\s+", " ", raw or "").strip(" .,;:")
    for pat in NOISE:
        s = re.sub(pat, "", s, flags=re.I).strip(" .,;:-")
    return s


def strip_suffix(k):
    for suf in SUFFIXES:
        if k.endswith(suf) and len(k) > len(suf) + 2:
            return k[: -len(suf)]
    return k


@functools.lru_cache(maxsize=None)
def load_places(path=PLACES_CSV):
    """Returns (rows, index): index[(state, key)] -> list of (row, how) with how in {name, variant}."""
    rows = []
    idx = {}
    counties = {}
    if not os.path.exists(path):
        return rows, idx, counties
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            rows.append(r)
            st = r["state"]
            for c in (r.get("county") or "").split("|"):
                if c:
                    counties.setdefault(st, {})[key(c)] = c
            if r["place"]:
                idx.setdefault((st, key(r["place"])), []).append((r, "name"))
            for v in (r.get("variants") or "").split("|"):
                v = v.strip()
                if v:
                    idx.setdefault((st, key(v)), []).append((r, "variant"))
    return rows, idx, counties


def _best(cands):
    """Prefer a direct name hit over a variant, then the larger place."""
    def size(r):
        return max([int(r.get(f"pop_{y}") or 0) for y in (1880, 1890, 1900, 1910, 1920, 1930)] or [0])
    cands = sorted(cands, key=lambda c: (c[1] != "name", -size(c[0])))
    return cands[0]


def normalize(state, raw_name, path=PLACES_CSV):
    """(state, raw place string) -> (place, county, confidence). See module docstring."""
    rows, idx, counties = load_places(path)
    state = (state or "").upper()
    s = clean_title(raw_name)
    if not s:
        return "", "", ""
    k = key(s, state)
    # county titles: "Cuyahoga County", "County of Polk", "Polk Co."
    m = re.match(r"^(?:county of )?(.+?)(?: (?:county|co|parish))?$", k)
    is_county = bool(re.search(r"\b(county|co)$", k) or k.startswith("county of "))
    if is_county and m:
        ck = m.group(1)
        cty = counties.get(state, {}).get(ck)
        if cty:
            return "", cty, "high"
        return "", s.replace(" County", "").replace(" Co.", "").strip(), "low"
    tries = [(k, None)]
    ks = strip_suffix(k)
    if ks != k:
        tries.append((ks, "suffix"))
    tries.append((k + " city", "suffix"))
    # twin titles "Moline and Rock Island", "Minneapolis & St. Paul": first part
    if " and " in k:
        tries.append((k.split(" and ")[0].strip(), "first-of-several"))
    for kk, how in tries:
        hit = idx.get((state, kk))
        if hit:
            r, via = _best(hit)
            conf = "high" if (via == "name" and how is None) else "medium"
            return r["place"], (r.get("county") or "").split("|")[0], conf
    # fuzzy
    keys = [kk for (st, kk) in idx if st == state]
    close = difflib.get_close_matches(ks, keys, n=1, cutoff=0.88)
    if close:
        r, via = _best(idx[(state, close[0])])
        return r["place"], (r.get("county") or "").split("|")[0], "low"
    return s, "", ""


if __name__ == "__main__":
    import sys
    st, name = sys.argv[1], " ".join(sys.argv[2:])
    print(normalize(st, name))
