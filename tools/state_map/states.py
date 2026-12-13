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
        # source layers (layers.py): the page opens on where the papers are, from every source we read
        title="Nebraska newspapers: where they are and what we've read",
        search_extra="The page opens on an all-years view with one layer per source: Chronicling America titles, "
                     "Advantage county-archive titles, UNL Nebraska Newspapers titles, archives not yet obtained, and "
                     "towns where local market reports were found, with a filter by source and a popup per place. ",
        lede="Every paper we can read, by where it was printed: Chronicling America (blue circles), the "
                   "Advantage county archives (orange squares), UNL Nebraska Newspapers (purple diamonds), archives "
                   "we have not obtained yet (hollow triangles), and red rings where a local market report turned up. "
                   "Click a place for its titles; switch to year by year for each paper's coverage (Chronicling America, Advantage and UNL papers we have read), the year slider and price charts.",
        ov_note="<p>Source layers (all years). Chronicling America: the Nebraska titles of the market_local titles "
                "file (queue-state, tasks/sources/markets_local.json), placed at their paper town; “issues in CA” are "
                "Chronicling America's issues 1870–1922. Advantage: the county-archive titles listed in "
                "data/portal/adv/titles.tsv (branch claude/nebraska-sources) that publish in some year 1870–1922, "
                "placed at their town in data/portal/reading_titles.csv (main) where we read them, else at the "
                "NebraskAccess entry on the same archive with the most similar title, else at the archive's town. "
                "UNL: data/portal/unl_titles.tsv (main), titles on UNL Nebraska Newspapers but not in Chronicling "
                "America. “Issues downloaded” counts the issues queued for reading from those sites (the portal index: "
                "issues whose page text shows a market column). “Read” counts issues the queue has finished (ML_ done "
                "files; a re-read counts once) and “with a local report” issues whose reading found a market report "
                "that is not a distant market and has price rows. Not yet obtained: NebraskAccess entries on the "
                "Community History Archive (historyarchives.online), the Ord Township Library and the City of Wayne "
                "archive that overlap 1870–1922, less titles we already have in the same town. Red rings: towns with "
                "at least one issue with a local report from any source read, sized by the number of such issues.</p>",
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
