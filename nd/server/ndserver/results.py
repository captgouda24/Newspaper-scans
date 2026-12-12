"""Checking and unpacking a submitted results archive, and row agreement between two results."""
import csv
import shutil
import tarfile
from collections import Counter
from pathlib import Path, PurePosixPath

from . import config


class Rejected(Exception):
    pass


def safe_unpack(archive: Path, dest: Path) -> None:
    """Unpack a .tar.gz into dest. Only plain files and folders, relative paths without '..', within size caps."""
    if archive.stat().st_size > config.MAX_ARCHIVE_BYTES:
        raise Rejected("archive larger than 50 MB")
    try:
        with tarfile.open(archive, "r:gz") as tf:
            members = []
            total = 0
            for m in tf:
                if len(members) >= config.MAX_FILES:
                    raise Rejected(f"more than {config.MAX_FILES} entries")
                name = m.name
                p = PurePosixPath(name)
                if p.is_absolute() or name.startswith(("/", "\\")) or ".." in p.parts or "\\" in name or "\x00" in name:
                    raise Rejected(f"unsafe path: {name!r}")
                if not (m.isfile() or m.isdir()):
                    raise Rejected(f"not a plain file or folder: {name!r}")
                total += m.size
                if total > config.MAX_UNPACKED_BYTES:
                    raise Rejected("unpacked size over 300 MB")
                members.append(m)
            dest.mkdir(parents=True)
            for m in members:
                m.mode = 0o755 if m.isdir() else 0o644
            tf.extractall(dest, members=members, filter="data")
    except Rejected:
        raise
    except (tarfile.TarError, EOFError, OSError, ValueError) as e:
        raise Rejected(f"malformed archive: {e}")


def check_tasks(root: Path, task_ids: list[str]) -> dict[str, int]:
    """Every task folder must be present with a rows.csv starting with the project's header.
    Returns {task_id: number of data rows}."""
    counts = {}
    for t in task_ids:
        rows = root / t / "rows.csv"
        if not rows.is_file():
            raise Rejected(f"task folder {t} or its rows.csv is missing")
        if rows.stat().st_size == 0:  # build_rows.py writes an empty file for pages without firms
            counts[t] = 0
            continue
        with open(rows, newline="", encoding="utf-8", errors="replace") as f:
            r = csv.reader(f)
            header = next(r, [])
            if [h.strip().lstrip("﻿") for h in header[:len(config.ROWS_HEADER)]] != config.ROWS_HEADER:
                raise Rejected(f"{t}/rows.csv does not have the project's header")
            counts[t] = sum(1 for _ in r)
    return counts


def move_into_place(staging: Path, dest: Path) -> None:
    if dest.exists():
        shutil.rmtree(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    staging.rename(dest)


AGREE_KEY = ("image", "side", "column", "firm_name", "capital_rating_code", "credit_rating_code")


def _keys(root: Path, task_ids) -> Counter:
    c = Counter()
    for t in task_ids:
        p = root / t / "rows.csv"
        if not p.is_file():
            continue
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in csv.DictReader(f):
                c[tuple((row.get(k) or "").strip() for k in AGREE_KEY)] += 1
    return c


def agreement(a: Path, b: Path, task_ids) -> float | None:
    """Share of rows that agree: rows matched on (image, side, column, firm name, capital, credit) divided by the
    larger of the two row counts."""
    ka, kb = _keys(a, task_ids), _keys(b, task_ids)
    n = max(sum(ka.values()), sum(kb.values()))
    if not n:
        return None
    return sum((ka & kb).values()) / n
