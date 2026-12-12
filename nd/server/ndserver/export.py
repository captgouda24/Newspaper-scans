"""Streaming zip of all accepted (non-verification) results: one folder per task plus manifest.csv."""
import csv
import io
import time
import zipfile

from . import config, db


class _Sink(io.RawIOBase):
    """Write-only, unseekable buffer that zipfile writes into and the generator drains."""

    def __init__(self):
        self.buf = bytearray()
        self.pos = 0

    def writable(self):
        return True

    def write(self, b):
        self.buf += b
        self.pos += len(b)
        return len(b)

    def tell(self):
        return self.pos

    def drain(self) -> bytes:
        out = bytes(self.buf)
        self.buf.clear()
        return out


def accepted(con):
    """(task_id, stretch_id, worker, submitted_at, rows, hard_errors, review_lines, source folder) per task of the
    latest submission of every finished main stretch, in chain order."""
    q = """SELECT tr.task_id, s.id AS stretch_id, w.name AS worker, sub.submitted_at, tr.rows, tr.hard_errors,
                  tr.review_lines, sub.path
           FROM stretches s
           JOIN submissions sub ON sub.id = (SELECT MAX(id) FROM submissions WHERE stretch_id = s.id)
           JOIN task_results tr ON tr.submission_id = sub.id
           JOIN workers w ON w.id = sub.worker_id
           JOIN tasks t ON t.task_id = tr.task_id
           WHERE s.kind='main' AND s.status='done'
           ORDER BY s.chain_id, t.idx"""
    return con.execute(q).fetchall()


def stream_zip(chunk=1 << 20):
    con = db.connect()
    rows = accepted(con)
    con.close()
    root = config.data_dir()
    sink = _Sink()
    zf = zipfile.ZipFile(sink, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6)
    man = io.StringIO()
    w = csv.writer(man)
    w.writerow(["task", "stretch_id", "worker", "submitted_at", "rows", "hard_errors", "review_lines"])
    done_stretches = set()
    for r in rows:
        w.writerow([r["task_id"], r["stretch_id"], r["worker"],
                    time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(r["submitted_at"])),
                    r["rows"], r["hard_errors"], r["review_lines"]])
        src = root / r["path"]
        files = [(src / r["task_id"], r["task_id"])]
        if r["stretch_id"] not in done_stretches:  # stretch-level logs, once per stretch
            done_stretches.add(r["stretch_id"])
            files += [(src / n, f"_stretches/{r['stretch_id']}/{n}") for n in ("run_log.jsonl", "city_headings.json")]
        for path, arc in files:
            items = sorted(path.rglob("*")) if path.is_dir() else ([path] if path.is_file() else [])
            for f in items:
                if not f.is_file() or f.is_symlink():
                    continue
                name = arc if f == path else f"{arc}/{f.relative_to(path).as_posix()}"
                with open(f, "rb") as fh, zf.open(name, "w", force_zip64=True) as out:
                    while data := fh.read(chunk):
                        out.write(data)
                        if len(sink.buf) >= chunk:
                            yield sink.drain()
                yield sink.drain()
    zf.writestr("manifest.csv", man.getvalue())
    zf.close()
    yield sink.drain()
