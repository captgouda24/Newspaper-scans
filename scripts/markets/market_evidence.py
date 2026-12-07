"""Ordered reader image packets through the existing shared IIIF rate limiter."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("market_tiles", ROOT / "scripts/ads/fetch_page_tiles.py")
tiles = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tiles)


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, obj):
    path = Path(path)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)


def valid_box(box):
    return (isinstance(box, list) and len(box) == 4 and
            all(type(v) in (int, float) and 0 <= v <= 1 for v in box) and
            box[0] < box[2] and box[1] < box[3])


class Evidence:
    def __init__(self, params, work):
        self.params = read(params)
        self.work = Path(work).resolve()
        self.regions = read(self.work / "regions.json")
        self.pages = {p["page_seq"]: p for p in self.params["pages"]}
        self.no_ocr = set(self.regions.get("pages_without_ocr") or [])
        self.services = {}
        self.cache = self.work / "reader-images"
        self.cache.mkdir(parents=True, exist_ok=True)

    def image(self, seq, box):
        page = self.pages[seq]
        key = hashlib.sha256(json.dumps([page, box], sort_keys=True).encode()).hexdigest()[:24]
        dest = self.cache / f"{key}.jpg"
        if not dest.is_file():
            if seq not in self.services:
                base, note = tiles.page_service(page, str(self.cache))
                svc, dims, detail = tiles.resolve_service(base) if base else (None, None, note)
                if not svc:
                    raise OSError(f"could not resolve page {seq}: {detail}")
                self.services[seq] = svc, dims
            svc, dims = self.services[seq]
            temp = dest.with_suffix(".staging.jpg")
            if box is None:
                ok = tiles.overview(svc, str(temp))
            else:
                ok = tiles.fetch_region(svc, dims, box, str(temp)) is not None
            if not ok:
                raise OSError(f"could not fetch page {seq} box {box}")
            temp.replace(dest)
        return dest

    def initial(self):
        evidence = [({"page_seq": r["page_seq"], "box": r["box"],
                      "distant_hint": bool(r.get("distant_hint"))},
                     self.image(r["page_seq"], r["box"])) for r in self.regions["regions"]]
        evidence.extend(({"page_seq": seq, "box": None}, self.image(seq, None))
                        for seq in sorted(self.no_ocr))
        return evidence

    def extra(self, request, seen):
        seq, box, reason = (request.get(k) for k in ("page_seq", "box", "reason"))
        if type(seq) is not int or seq not in self.pages or not valid_box(box):
            raise ValueError("fallback needs an issue page and an ordered fractional crop box")
        if any(m["page_seq"] == seq and m["box"] == box for m, _ in seen):
            raise ValueError("fallback would refetch an image already supplied")
        if reason == "missing_ocr":
            allowed = seq in self.no_ocr and area(box) <= .5
        elif reason in ("clipped", "illegible"):
            allowed = any(m["page_seq"] == seq and m["box"] is not None and
                          nearby(box, m["box"], reason) for m, _ in seen)
        else:
            allowed = False
        if not allowed:
            raise ValueError("fallback must be a targeted zoom on a shown region or missing-OCR overview")
        return {"page_seq": seq, "box": box}, self.image(seq, box)


def area(box):
    return (box[2] - box[0]) * (box[3] - box[1])


def nearby(box, prior, reason):
    gap = max(prior[0] - box[2], box[0] - prior[2], prior[1] - box[3], box[1] - prior[3])
    return (gap <= (.08 if reason == "clipped" else 0) and
            area(box) <= min(.5, area(prior) * (4 if reason == "clipped" else 1)))

