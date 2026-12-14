"""Add one row per Poor's Manual edition year 1868-1924 that has no Internet Archive copy to the archive index.

    python3 scripts/poors_manual/coverage_rows.py data/rail_dates/poors_editions.csv data/poors_manual/editions_index.csv

Years with a HathiTrust full-view volume get status `hathitrust_only_not_archived` (identifiers listed; HathiTrust
answers scripts with a Cloudflare challenge and bulk public-domain page images/text need a HathiTrust dataset
request, so nothing was downloaded); years with no digitized copy found anywhere get status `gap`.
Rows already in the index for those years are replaced, so the script can be re-run.
"""
import csv
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from archive_ia import FIELDS, load_index, save_index  # noqa: E402

FIRST, LAST = 1868, 1924  # Poor's Manual of the Railroads ran 1868-1924 (then Poor's Railroad Volume)


def main(editions_csv, index_csv):
    rows = load_index(index_csv)
    ia_years = {int(r["edition_year"]) for r in rows if r["source"] == "internet_archive"}
    ht = {}
    for r in csv.DictReader(open(editions_csv, newline="")):
        if r["source"] == "hathitrust" and r["edition_year"] and r["rights"] == "Full view":
            ht.setdefault(int(r["edition_year"]), []).append(r)
    rows = [r for r in rows if r["source"] == "internet_archive"]
    for y in range(FIRST, LAST + 1):
        if y in ia_years:
            continue
        row = dict.fromkeys(FIELDS, "")
        row["edition_year"] = y
        if y in ht:
            row.update(source="hathitrust", identifier=";".join(r["identifier"] for r in ht[y]),
                       ia_volume=";".join(r["enumcron"] for r in ht[y]), kind="none",
                       source_url=ht[y][0]["url"], status="hathitrust_only_not_archived",
                       note="Full view on HathiTrust only; not downloaded (babel.hathitrust.org Cloudflare-challenges "
                            "scripts; bulk PD volumes need a HathiTrust research dataset request)")
        else:
            row.update(source="none", kind="none", status="gap",
                       note="no digitized edition found on HathiTrust (record 000636903) or the Internet Archive")
        rows.append(row)
    save_index(index_csv, rows)


if __name__ == "__main__":
    main(*sys.argv[1:3])
