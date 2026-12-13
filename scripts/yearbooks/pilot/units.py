#!/usr/bin/env python3
"""Stages 5b + 6: link each senior portrait to its caption and cut transcription units.

For every page the page classifier calls senior_portraits (VLM label; the rule label is the fallback):
 1. faces: detections with score >= 0.6 and height >= 0.55 x the page's median face height (drops faces in
    decorations and group insets); portrait box = face box grown to head and shoulders
 2. OCR lines: words grouped into lines (same baseline, no big horizontal gap); lines inside portrait boxes and in
    the top/bottom 6% (running heads, page numbers) are dropped
 3. entries: an entry starts at a NAME LINE (2-6 tokens, mostly upper case or Small Caps, not a heading word) and
    runs down its column until the next name line or a gap; if fewer name lines than half the faces are found, the
    text blocks themselves are the entries
 4. matching: the dominant face->caption offset (median of each face's nearest entry) is estimated, then an optimal
    one-to-one assignment (Hungarian, squared distance between entry name line and face centre + offset).
    match_conf: high (as many entries as faces, all residuals small), medium (counts equal, some residual large,
    or one extra/missing), low (otherwise); layout name_block -> page-level only
 5. units: per face a unit image (the portrait outlined in red + its caption region, one crop when they are close,
    else side by side), a face crop, and a page image with the faces numbered in reading order
Writes $YB_PILOT_CACHE/units/<id>/{units.json, unit/*.jpg, face/*.jpg, page/*.jpg}
Usage: units.py <book_id>
"""
import io, json, re, statistics, sys, zipfile
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.optimize import linear_sum_assignment
sys.path.insert(0, str(Path(__file__).parent))
from common import CACHE
from structure import leaf_names, load

HEAD_WORDS = {"SENIORS", "SENIOR", "CLASS", "THE", "OF", "JUNIORS", "OFFICERS", "PAGE", "FACULTY", "HIGH", "SCHOOL"}


def font(sz):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf"):
        if Path(p).exists():
            return ImageFont.truetype(p, sz)
    return ImageFont.load_default()


def is_senior_page(p):
    v = p.get("vlm") or {}
    if v.get("page_type"):
        return v["page_type"] == "senior_portraits"
    return p["rule_type"] == "portraits"


def portrait_box(b, W, H):
    x0, y0, x1, y1 = b
    w, h = x1 - x0, y1 - y0
    cx = (x0 + x1) / 2
    return [max(0, cx - 1.0 * w), max(0, y0 - 0.5 * h), min(W, cx + 1.0 * w), min(H, y1 + 0.9 * h)]


def lines_of(words, H):
    ws = sorted(words, key=lambda w: ((w[1] + w[3]) / 2, w[0]))
    hs = [w[3] - w[1] for w in ws if w[3] > w[1]]
    mh = statistics.median(hs) if hs else 20
    lines = []
    for w in ws:
        cy = (w[1] + w[3]) / 2
        for L in lines:
            if abs(L["cy"] - cy) < 0.5 * mh and (w[0] - L["x1"]) < 4 * mh and w[2] > L["x0"] - 4 * mh:
                L["w"].append(w); L["x0"] = min(L["x0"], w[0]); L["x1"] = max(L["x1"], w[2])
                L["y0"] = min(L["y0"], w[1]); L["y1"] = max(L["y1"], w[3])
                break
        else:
            lines.append({"cy": cy, "x0": w[0], "x1": w[2], "y0": w[1], "y1": w[3], "w": [w]})
    for L in lines:
        L["w"].sort(key=lambda w: w[0])
        L["text"] = " ".join(w[5] for w in L["w"])
    return lines, mh


def is_name_line(L):
    toks = [re.sub(r"[^A-Za-z]", "", w[5]) for w in L["w"]]
    toks = [t for t in toks if t]
    if not 2 <= len(toks) <= 6:
        return False
    if all(t.upper() in HEAD_WORDS for t in toks):
        return False
    long = [t for t in toks if len(t) >= 2]
    if not long:
        return False
    caps = sum(1 for t in long if t.isupper())
    return caps / len(long) >= 0.6


def overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def entries_of(lines, mh, pboxes, W, H):
    keep = []
    for L in lines:
        box = [L["x0"], L["y0"], L["x1"], L["y1"]]
        area = max(1, (box[2] - box[0]) * (box[3] - box[1]))
        if L["cy"] < 0.06 * H or L["cy"] > 0.94 * H:
            continue
        if any(overlap(box, p) > 0.5 * area for p in pboxes):
            continue
        keep.append(L)
    keep.sort(key=lambda L: (L["y0"], L["x0"]))
    names = [L for L in keep if is_name_line(L)]
    use_names = len(names) >= max(1, 0.5 * len(pboxes))
    ents = []
    for L in keep:
        start = is_name_line(L) if use_names else True
        # find an open entry in the same column directly above
        host = None
        for e in reversed(ents):
            last = e["lines"][-1]
            colov = min(L["x1"], e["x1"]) - max(L["x0"], e["x0"])
            if colov > 0.3 * min(L["x1"] - L["x0"], e["x1"] - e["x0"]) and 0 <= L["y0"] - last["y1"] < 2.2 * mh:
                host = e; break
        if host is not None and not start:
            host["lines"].append(L)
            host["x0"] = min(host["x0"], L["x0"]); host["x1"] = max(host["x1"], L["x1"]); host["y1"] = max(host["y1"], L["y1"])
        elif host is not None and not use_names and start:
            host["lines"].append(L)
            host["x0"] = min(host["x0"], L["x0"]); host["x1"] = max(host["x1"], L["x1"]); host["y1"] = max(host["y1"], L["y1"])
        elif use_names and not start:
            # a line fragment beside an entry (wide justified spacing split the line): attach to the entry whose
            # vertical range holds it and whose right edge it continues; otherwise stray text (headings, captions)
            cand = [e for e in ents if e["y0"] - 0.5 * mh <= L["cy"] <= e["y1"] + 1.2 * mh
                    and e["x0"] - 6 * mh <= L["x0"] <= e["x1"] + 6 * mh and L["x0"] >= e["x0"]]
            if cand:
                e = min(cand, key=lambda e: abs(L["x0"] - e["x1"]))
                e["lines"].append(L)
                e["x0"] = min(e["x0"], L["x0"]); e["x1"] = max(e["x1"], L["x1"]); e["y1"] = max(e["y1"], L["y1"])
            continue
        else:
            ents.append({"lines": [L], "x0": L["x0"], "x1": L["x1"], "y0": L["y0"], "y1": L["y1"]})
    for e in ents:
        e["lines"] = [e["lines"][0]] + sorted(e["lines"][1:], key=lambda L: (round(L["cy"] / mh), L["x0"]))
        e["name_box"] = [e["lines"][0]["x0"], e["lines"][0]["y0"], e["lines"][0]["x1"], e["lines"][0]["y1"]]
        e["box"] = [e["x0"], e["y0"], e["x1"], e["y1"]]
        e["text"] = "\n".join(L["text"] for L in e["lines"])
    return ents, use_names


def reading_order(boxes):
    """rows by y-centre (tolerance 0.5 x median height), then x"""
    if not boxes:
        return []
    hs = statistics.median([b[3] - b[1] for b in boxes])
    idx = sorted(range(len(boxes)), key=lambda i: (boxes[i][1] + boxes[i][3]) / 2)
    rows, cur = [], [idx[0]]
    for i in idx[1:]:
        if (boxes[i][1] + boxes[i][3]) / 2 - (boxes[cur[-1]][1] + boxes[cur[-1]][3]) / 2 < 0.5 * hs:
            cur.append(i)
        else:
            rows.append(cur); cur = [i]
    rows.append(cur)
    return [i for r in rows for i in sorted(r, key=lambda i: boxes[i][0])]


def match(fboxes, ents, fh):
    if not ents or not fboxes:
        return [None] * len(fboxes), [None] * len(fboxes), None
    fc = np.array([[(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] for b in fboxes])
    ec = np.array([[(e["name_box"][0] + e["name_box"][2]) / 2, (e["name_box"][1] + e["name_box"][3]) / 2] for e in ents])
    d = ec[None, :, :] - fc[:, None, :]
    near = d[np.arange(len(fc)), np.argmin((d ** 2).sum(-1), 1)]
    off = np.median(near, 0)
    cost = (((ec[None, :, :] - (fc[:, None, :] + off)) / fh) ** 2).sum(-1)
    r, c = linear_sum_assignment(cost)
    out, res = [None] * len(fboxes), [None] * len(fboxes)
    for i, j in zip(r, c):
        out[i] = int(j); res[i] = float(np.sqrt(cost[i, j]))
    return out, res, off.tolist()


def merge_unassigned(ents, m, mh, fboxes, off, fh):
    """Pages without detectable name lines: a write-up broken by wide gaps becomes several entries. Give every
    unassigned entry to the face whose expected caption position (face centre + dominant offset) is nearest
    (within 2.5 face heights) and merge it into that face's caption; entries farther away stay unassigned."""
    if off is None:
        return ents, m
    fc = np.array([[(b[0] + b[2]) / 2, (b[1] + b[3]) / 2] for b in fboxes]) + np.array(off)
    used = {j for j in m if j is not None}
    for j in sorted(set(range(len(ents))) - used, key=lambda j: ents[j]["y0"]):
        e = ents[j]
        ec = np.array([(e["x0"] + e["x1"]) / 2, (e["y0"] + e["y1"]) / 2])
        d = np.sqrt((((fc - ec) / fh) ** 2).sum(1))
        i = int(np.argmin(d))
        if d[i] > 2.5:
            continue
        if m[i] is None:
            m[i] = j; continue
        h = ents[m[i]]
        h["lines"] = sorted(h["lines"] + e["lines"], key=lambda L: (round(L["cy"] / mh), L["x0"]))
        h["x0"] = min(h["x0"], e["x0"]); h["x1"] = max(h["x1"], e["x1"])
        h["y0"] = min(h["y0"], e["y0"]); h["y1"] = max(h["y1"], e["y1"])
        h["box"] = [h["x0"], h["y0"], h["x1"], h["y1"]]
        h["text"] = "\n".join(L["text"] for L in h["lines"])
        e["merged"] = True
    keep = [k for k, e in enumerate(ents) if not e.get("merged")]
    remap = {k: n for n, k in enumerate(keep)}
    return [ents[k] for k in keep], [remap[j] if j is not None else None for j in m]


def crop(im, box, s):
    return im.crop([round(v * s) for v in box])


def main():
    book = sys.argv[1]
    pages = json.loads((CACHE / "struct" / book / "pages.json").read_text())
    z = zipfile.ZipFile(next((CACHE / "books" / book).glob("*_jp2.zip")))
    names = leaf_names(z)
    od = CACHE / "units" / book
    for sub in ("unit", "face", "page"):
        (od / sub).mkdir(parents=True, exist_ok=True)
    units, pagerecs = [], []
    for p in pages:
        if not is_senior_page(p):
            continue
        leaf, W, H = p["leaf"], p["w"], p["h"]
        fs = [f for f in p["faces"] if f["score"] >= 0.6]
        if fs:
            mh = statistics.median([f["bbox"][3] - f["bbox"][1] for f in fs])
            fs = [f for f in fs if f["bbox"][3] - f["bbox"][1] >= 0.55 * mh]
        if not fs:
            pagerecs.append({"leaf": leaf, "n_faces": 0, "n_entries": 0, "note": "no faces"}); continue
        order = reading_order([f["bbox"] for f in fs])
        fs = [fs[i] for i in order]
        fh = statistics.median([f["bbox"][3] - f["bbox"][1] for f in fs])
        pboxes = [portrait_box(f["bbox"], W, H) for f in fs]
        of_ = CACHE / "ocr" / book / f"{leaf:04d}.json"
        words = json.loads(of_.read_text())["words"] if of_.exists() else []
        lines, mh = lines_of(words, H)
        ents, by_names = entries_of(lines, mh, pboxes, W, H)
        layout = ((p.get("vlm") or {}).get("senior_layout")) or "unknown"
        m, res, off = match([f["bbox"] for f in fs], ents, fh)
        if not by_names and ents:
            ents, m = merge_unassigned(ents, m, mh, [f["bbox"] for f in fs], off, fh)
        n_f, n_e = len(fs), len(ents)
        im, _, _ = load(z, names[leaf])
        s = im.size[0] / W
        # page image with numbered faces
        pim = im.copy(); dr = ImageDraw.Draw(pim); ft = font(max(18, round(fh * s * 0.35)))
        for k, (f, pb) in enumerate(zip(fs, pboxes), 1):
            b = [v * s for v in f["bbox"]]
            dr.rectangle(b, outline=(230, 0, 0), width=max(3, round(4 * s)))
            dr.text((b[0], b[1] - ft.size - 2), str(k), fill=(230, 0, 0), font=ft)
        pim.thumbnail((2000, 2000)); pp = od / "page" / f"{book}_L{leaf:04d}.jpg"; pim.save(pp, quality=85)
        pagerecs.append({"leaf": leaf, "n_faces": n_f, "n_entries": n_e, "by_names": by_names, "layout": layout,
                         "offset": off, "page_image": str(pp.relative_to(CACHE))})
        for k, (f, pb) in enumerate(zip(fs, pboxes), 1):
            uid = f"{book}_L{leaf:04d}_U{k:02d}"
            j = m[k - 1]
            e = ents[j] if j is not None else None
            r = res[k - 1]
            if layout == "name_block":
                conf = "page_level"
            elif e is None:
                conf = "none"
            elif n_e == n_f and r < 1.5:
                conf = "high"
            elif abs(n_e - n_f) <= 1 and r < 2.5:
                conf = "medium"
            else:
                conf = "low"
            # face crop
            fc = crop(im, pb, s); fc.thumbnail((600, 600)); fp = od / "face" / f"{uid}.jpg"; fc.save(fp, quality=90)
            # unit image
            if e is not None:
                cb = [max(0, e["box"][0] - 1.5 * mh), max(0, e["box"][1] - 0.5 * mh), min(W, e["box"][2] + 2.5 * mh),
                      min(H, e["box"][3] + 0.5 * mh)]
                a_, b_ = crop(im, pb, s).copy(), crop(im, cb, s)
                ImageDraw.Draw(a_).rectangle([0, 0, a_.size[0] - 1, a_.size[1] - 1], outline=(230, 0, 0), width=4)
                hh = max(a_.size[1], b_.size[1])
                uim = Image.new("RGB", (a_.size[0] + b_.size[0] + 20, hh), "white")
                uim.paste(a_, (0, 0)); uim.paste(b_, (a_.size[0] + 20, 0))
                kind = "side_by_side"
            else:
                uim = crop(im, pb, s).copy(); kind = "portrait_only"
            uim.thumbnail((1800, 1800)); up = od / "unit" / f"{uid}.jpg"; uim.save(up, quality=88)
            units.append({"unit_id": uid, "book_id": book, "leaf": leaf, "face_number": k, "face_bbox": f["bbox"],
                          "face_score": f["score"], "portrait_box": [round(v) for v in pb],
                          "caption_box": [round(v) for v in e["box"]] if e else None,
                          "ocr_hint": e["text"] if e else None, "residual": round(r, 2) if r is not None else None,
                          "match_conf": conf, "layout": layout, "unit_kind": kind, "n_faces_page": n_f,
                          "n_entries_page": n_e, "unit_image": str(up.relative_to(CACHE)),
                          "face_image": str(fp.relative_to(CACHE)), "page_image": str(pp.relative_to(CACHE))})
    (od / "units.json").write_text(json.dumps({"book_id": book, "pages": pagerecs, "units": units}, indent=0))
    from collections import Counter
    print(book, len(pagerecs), "senior pages,", len(units), "units", dict(Counter(u["match_conf"] for u in units)),
          dict(Counter(u["layout"] for u in units)), flush=True)


if __name__ == "__main__":
    main()
