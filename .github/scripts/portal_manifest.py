"""Keep data/MANIFEST.md's cumulative entry for the repo copy of the portal regions current (run by portal_queue.sh
whenever it commits regions shards to main).

The entry is one table row of the "Portal issues staged for the market_local reader" section, found by its MARKER;
its files, issues (lines), bytes, per-site counts and SHA-256 (of every shard concatenated in C-locale name order, as
`LC_ALL=C; cat *.jsonl.gz | sha256sum`, the approach of the 2026-12-12 entries) are recomputed from the directory.
The row is rewritten (with today's UTC date) only when those numbers change, so a run with no new shard changes
nothing. With no such row yet, it is added as the last row of that section's table (or at the end of the file).

  python3 -I .github/scripts/portal_manifest.py data/MANIFEST.md data/markets/bulk_regions/portal
"""
import datetime, gzip, hashlib, sys
from pathlib import Path

MARKER = "| `data/markets/bulk_regions/portal/<site>-<shard>.jsonl.gz` (repo copy, all shards; kept current"
SITES = {"adv": "Advantage", "unl": "UNL", "tx": "UNT Texas", "ok": "UNT Oklahoma"}


def stats(d):
    files = sorted(Path(d).glob("*.jsonl.gz"), key=lambda p: p.name.encode())
    h, size, issues, per = hashlib.sha256(), 0, 0, {}
    for f in files:
        b = f.read_bytes()
        h.update(b)
        size += len(b)
        n = sum(1 for line in gzip.decompress(b).splitlines() if line.strip())
        issues += n
        site = f.name.split("-", 1)[0]
        c = per.setdefault(site, [0, 0])
        c[0] += 1
        c[1] += n
    return files, size, issues, per, h.hexdigest()


def row(files, size, issues, per, digest, day):
    sites = ", ".join(f"{SITES.get(s, s)} {c[0]} files / {c[1]:,} issues" for s, c in sorted(per.items()))
    return (f"{MARKER} by `.github/workflows/portal_queue.yml`) | {size / 1e6:.2f} MB in all ({size:,} bytes; "
            f"{len(files)} files, {issues:,} issues: {sites}) | `{digest[:16]}` (`LC_ALL=C; cat *.jsonl.gz \\| "
            f"sha256sum`) | Every portal regions shard on main: the 165 of 2026-12-12 and the 57 of 2026-12-12/13 above, "
            f"plus each shard `.github/scripts/portal_queue.sh` (every 2 h) copies from HF "
            f"`market_local/bulk_regions/portal/` via `reading_stage.py queue-files`; this row is rewritten by "
            f"`.github/scripts/portal_manifest.py` in the same commit. Last changed {day} | main |")


def body(line):    # the row without its date, to tell whether anything changed
    return line.split(" Last changed ")[0]


def main(manifest, regions):
    p = Path(manifest)
    lines = p.read_text(encoding="utf-8").split("\n")
    new = row(*stats(regions), datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d"))
    at = [i for i, l in enumerate(lines) if l.startswith(MARKER)]
    if at:
        if body(lines[at[0]]) == body(new):
            print("MANIFEST: portal regions entry unchanged")
            return
        lines[at[0]] = new
    else:
        sec = next((i for i, l in enumerate(lines) if l.startswith("## Portal issues staged")), None)
        pos = None
        if sec is not None:
            for i in range(sec + 1, len(lines)):
                if lines[i].startswith("## "):
                    break
                if lines[i].startswith("|"):
                    pos = i + 1
        if pos is None:
            pos = len(lines) - (1 if lines and lines[-1] == "" else 0)
        lines.insert(pos, new)
    p.write_text("\n".join(lines), encoding="utf-8")
    print("MANIFEST: portal regions entry updated:", new.split(" | ")[1])


if __name__ == "__main__":
    main(*sys.argv[1:3])
