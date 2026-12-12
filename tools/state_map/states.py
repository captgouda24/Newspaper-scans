"""Per-state settings for the newspaper-and-markets map (tools/state_map). Every script takes --state KS|NE and
--work <folder> (default: <scratchpad>/<ks|ne>map), and reads/writes <work>/data, <work>/site, <work>/q."""
import argparse, os, re

ROOT = os.environ.get("NS_ROOT", "/home/user/ns-main")              # a checkout of main (read only)
SCRATCH = os.environ.get("NS_SCRATCH", "/tmp/claude-0/s/436876487249/scratchpad")
# print-run-gap outputs (branch claude/print-run-gaps, output/print_run_gaps/) and the directory universe
# (titles_universe.csv, built by output/analysis_panel/universe/code/coverage.py on claude/analysis-panel)
GAPS = os.environ.get("NS_GAPS", "/home/user/ns-gaps/output/print_run_gaps/")
UNIVERSE = os.environ.get("NS_UNIVERSE", SCRATCH + "/runs/u/titles_universe.csv")

STATES = {
    "KS": dict(
        name="Kansas", fips="20",
        bbox=(-102.06, -94.58, 36.99, 40.01),            # lon0, lon1, lat0, lat1 of the page
        title_tag=r"Kan",                                  # place qualifier in directory titles: "(Topeka, Kan.)"
        dir_formats=("",),                                 # directory record formats counted as papers
        nc_source=("Newspapers.com (KSHS film)", "probably Newspapers.com (KSHS)"),
        nc_note="The Kansas Historical Society says nearly all Kansas papers it filmed are on Newspapers.com; "
                "“KSHS film” means the directory lists a KSHS film holding for that title.",
        nc_film_code="NPT",
    ),
    "NE": dict(
        name="Nebraska", fips="31",
        bbox=(-104.07, -95.30, 39.99, 43.01),
        title_tag=r"Neb",
        # Most Nebraska directory records are catalogued from History Nebraska's microfilm (format "microfilm"),
        # not from print, so the print-only universe of the print-run-gap analysis misses most Nebraska papers.
        dir_formats=("", "microfilm", "microfiche"),
        nc_source=None,                                    # per title from the NebraskAccess list (nonca.py)
        nc_note="Where a title is on the NebraskAccess list of digitized Nebraska newspapers (branch "
                "claude/analysis-panel, output/analysis_panel/nebraska/), the platform is named; otherwise the "
                "directory's holdings are given (most Nebraska titles are on History Nebraska microfilm).",
        nc_film_code=None,
    ),
}


def parse(desc=""):
    ap = argparse.ArgumentParser(description=desc)
    ap.add_argument("--state", default="KS", choices=sorted(STATES))
    ap.add_argument("--work", default=None, help="work folder (default <scratchpad>/<st>map)")
    a = ap.parse_args()
    cfg = dict(STATES[a.state], st=a.state)
    cfg["S"] = a.work or f"{SCRATCH}/{a.state.lower()}map"
    return cfg


def ntown(s):
    if not isinstance(s, str): return ""
    s = s.lower().strip()
    s = re.sub(r"\bsaint\b", "st", s); s = re.sub(r"\bmount\b", "mt", s); s = re.sub(r"\bfort\b", "ft", s)
    return re.sub(r"[^a-z]", "", s)
