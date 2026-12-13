"""Baseline method: tesseract text (psm 4) + keyword classification + layout regexes for the printed form."""
import re

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def classify(t):
    u = t.upper()
    if re.search(r"DESCRIPTION\s+OF\s+APPLICANT", u) or (("STATURE" in u) and ("FOREHEAD" in u or "COMPLEXION" in u)):
        return "description"
    if re.search(r"HEREBY\s+APPLY|FORM\s+FOR\s+(NATIVE|NATURALIZED)|OATH\s+OF\s+ALLEGIANCE|LOYAL\s+CITIZEN", u):
        return "application"
    if len(re.findall(r"[A-Za-z]{3,}", t)) < 15:
        return "blank_or_target"
    return "attachment"


def form_type(t):
    u = t.upper()
    if re.search(r"NATURALIZED\s+CITIZEN\.?\]", u) or "FORM FOR NATURALIZED" in u:
        return "naturalized"
    if "NATIVE CITIZEN" in u:
        return "native"
    if "EMERGENCY" in u:
        return "emergency"
    return None


def clean(s):
    if s is None:
        return None
    s = re.sub(r"[_.\-—,;:|]{2,}", " ", s)
    s = re.sub(r"\s+", " ", s).strip(" ,.;:-_|'\"")
    return s if len(re.sub(r"[^A-Za-z0-9]", "", s)) >= 2 else None


def g(rx, t, flags=re.I | re.S):
    m = re.search(rx, t, flags)
    return clean(m.group(1)) if m else None


def parse_application(t):
    tt = re.sub(r"[ \t]+", " ", t)
    one = re.sub(r"\s*\n\s*", " ", tt)
    d = {"page_type": classify(t), "form_type": form_type(t)}
    name = g(r"\bI,\s*(.{3,60}?),?\s*a\s+(?:native|naturalized|NATIVE|NATURALIZED)", one)
    if name:
        parts = name.replace(".", " ").split()
        d["surname"] = parts[-1] if parts else None
        d["given_names"] = " ".join(parts[:-1]) or None
    d["birth_place"] = g(r"born at\s+(.{2,60}?)\s*,?\s*(?:in the State of|on or about|on the)", one)
    day = g(r"on or about the\s+(.{1,8}?)\s+day of", one)
    mon = g(r"day of\s+(" + MONTHS + r")", one)
    yr = g(r"day of\s+\S+\s*,?\s*(1[89]\d\d)", one)
    if mon or yr:
        d["birth_date"] = " ".join(x for x in (mon, day, yr) if x)
    else:
        d["birth_date"] = g(r"on\s+((?:" + MONTHS + r")\s+\d{1,2}\S*,?\s*1[89]\d\d)", one)
    d["father_name"] = g(r"my father\s*,?\s*(.{3,50}?)\s*,?\s*was born", one)
    d["father_birthplace"] = g(r"was born (?:in|at)\s+(.{2,50}?)\s*,?\s*(?:and is now|\(|and)", one)
    d["residence_city"] = g(r"residence being at\s+(.{2,40}?)\s*,?\s*in the State", one)
    d["residence_state"] = g(r"in the State of\s+(.{2,30}?)\s*,?\s*where I follow", one)
    d["occupation"] = g(r"occupation of\s+(.{2,40}?)\s*[.;,]?\s*(?:My last|I am about)", one)
    d["application_date"] = g(r"Sworn to before me this\s+(.{1,40}?1?9?\d\d)", one)
    d["ship"] = g(r"sailing on board the\s+(.{2,30}?)\s*(?:\(Name|on\b)", one)
    d["certificate_no"] = g(r"\b(\d{5,6})\b", tt[:400], re.S)
    return d


DESC = {"age": r"Age[:;.]?\s*(.{1,12}?)\s*years", "stature": r"Stature[:;.]?\s*(.{1,25}?)\s*inches",
        "forehead": r"Forehead[:;.]?\s*(.{2,25}?)\s*(?:\n|Hair|Chin|$)", "eyes": r"Eyes[:;.]?\s*(.{2,25}?)\s*(?:\n|Complexion|$)",
        "nose": r"Nose[:;.]?\s*(.{2,25}?)\s*(?:\n|Face|$)", "mouth": r"Mouth[:;.]?\s*(.{2,25}?)\s*(?:\n|$)",
        "chin": r"Chin[:;.]?\s*(.{2,25}?)\s*(?:\n|$)", "hair": r"Hair[:;.]?\s*(.{2,25}?)\s*(?:\n|$)",
        "complexion": r"Complexion[:;.]?\s*(.{2,25}?)\s*(?:\n|$)", "face": r"\bFace[:;.]?\s*(.{2,25}?)\s*(?:\n|$)"}


def parse_description(t):
    tt = re.sub(r"[ \t]+", " ", t)
    d = {"page_type": classify(t)}
    for k, rx in DESC.items():
        d[k] = g(rx, tt, re.I)
    return d
