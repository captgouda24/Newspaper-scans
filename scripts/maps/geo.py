"""Shared helpers: gazetteer name matching and surface-class harmonization."""
import re, difflib, sys
import numpy as np, pandas as pd
sys.path.insert(0, "scripts"); from common import haversine_mi

ABBR = [(r"\bmt\b\.?", "mount"), (r"\be\b\.?", "east"), (r"\bw\b\.?", "west"), (r"\bn\b\.?", "north"),
        (r"\bs\b\.?", "south"), (r"\bst\b\.?", "saint"), (r"\bsprs?\b\.?", "springs"), (r"\bjc\b\.?", "junction"),
        (r"\bft\b\.?", "fort"), (r"\bpt\b\.?", "point")]
def norm(s):
    s = s.lower().replace("’", "'")
    for a, b in ABBR: s = re.sub(a, b, s)
    s = re.sub(r"[^a-z]", "", s)
    s = re.sub(r"(borough|city|town|village)$", "", s) if len(s) > 10 else s
    return s

# Historical names that GNIS files under a later name (extend as found; cite evidence in the comment)
ALIASES = {"mauchchunk": "jimthorpe",   # renamed 1954 (merger of Mauch Chunk and East Mauch Chunk)
           "wiltonjunction": "wilton",   # Wilton, Muscatine Co., IA; GNIS variant name "Wilton Junction" (gnis 465185)
           }

class Gazetteer:
    def __init__(self, path):
        g = pd.read_csv(path); g["key"] = g.name.map(norm)
        g["key2"] = g.key.str.replace(r"s$", "", regex=True)  # York Spring ~ York Springs
        self.g = g; self.keys = sorted(set(g.key))
    def candidates(self, name, state=None):
        k = norm(name); k = ALIASES.get(k, k); c = self.g[(self.g.key == k) | (self.g.key2 == k.rstrip("s"))]
        how = "exact"
        if c.empty:
            m = difflib.get_close_matches(k, self.keys, n=3, cutoff=0.8)
            c = self.g[self.g.key.isin(m)]; how = "fuzzy"
        if state is not None and not c.empty and (c.state == state).any(): c = c[c.state == state]
        return c, how
    def resolve(self, name, state=None, near=None, max_mi=None, target_mi=None):
        """Pick the candidate nearest to `near` (lat, lon); None if nothing within max_mi.
        With target_mi (printed road miles from `near`), pick the candidate within max_mi whose
        crow-fly distance x 1.12 (typical detour) is closest to the printed miles."""
        c, how = self.candidates(name, state)
        if c.empty: return None
        if near is not None:
            d = haversine_mi(near[0], near[1], c.lat.values, c.lon.values); c = c.assign(d=d).sort_values("d")
            if max_mi is not None and c.d.iloc[0] > max_mi: return None
            if target_mi is not None:
                c = c[c.d <= (max_mi if max_mi is not None else 1e9)]
                c = c.assign(err=(c.d * 1.12 - target_mi).abs()).sort_values("err")
        else:
            c = c.sort_values("dist_center_mi")
        r = c.iloc[0].to_dict(); r["match"] = how; r["n_cand"] = len(c); return r

# Harmonized surface classes (Clason 1926 legend is the coarsest common scale):
#   concrete | hard_surfaced (brick, asphalt, bituminous) | macadam_gravel (macadam, stone, gravel, shale, pike)
#   | other (dirt, unimproved, other thoroughfare) | under_construction
def surface_class(txt):
    t = txt.lower()
    if "construction" in t: return "under_construction"
    if "concrete" in t and "macadam" not in t: return "concrete"
    if any(w in t for w in ("brick", "asphalt", "bitumin", "hard surfaced")): return "hard_surfaced"
    if "dirt" in t and not any(w in t for w in ("macadam", "stone road", "gravel and")): return "other"
    if any(w in t for w in ("macadam", "stone", "gravel", "shale", "pike")): return "macadam_gravel"
    return "other"
RANK = {"concrete": 4, "hard_surfaced": 3, "macadam_gravel": 2, "improved": 2, "under_construction": 1, "other": 1}
# "improved" = improved road of unknown grade (AAA c.1924 legend); ranks with macadam_gravel

# Map-specific legend classes -> harmonized classes (used by validation and assembly)
HARMONIZE = {"improved_primary": "improved", "improved_secondary": "improved", "authorized_unimproved": "other",
             "minor_fair_weather": "other", "mixed": "unclear",
             # national Clason 1926 sheets (v2 prompt classes): legends say Paved / Hard surfaced / Graveled /
             # Improved / Other thoroughfares; "paved" (concrete, brick, asphalt) ranks with hard_surfaced
             "paved": "hard_surfaced", "graveled": "macadam_gravel", "other_thoroughfare": "other"}
def harmonize(v):
    return HARMONIZE.get(v, v) if isinstance(v, str) else v
