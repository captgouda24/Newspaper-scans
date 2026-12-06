"""Parse LoC ALTO XML into text blocks with page-fraction boxes.

blocks(path) -> list of dicts: id, text, lines, x0, y0, x1, y1 (page fractions), n_words, digit_share.
"""
import re
import xml.etree.ElementTree as ET


def blocks(path):
    root = ET.parse(path).getroot()
    ns = {"a": root.tag.split("}")[0].strip("{")} if root.tag.startswith("{") else {"a": ""}
    q = (lambda t: f"a:{t}") if ns["a"] else (lambda t: t)
    page = root.find(f".//{q('Page')}", ns)
    W, H = float(page.get("WIDTH")), float(page.get("HEIGHT"))
    out = []
    for tb in root.iter(f"{{{ns['a']}}}TextBlock" if ns["a"] else "TextBlock"):
        lines = []
        for tl in tb.iter(f"{{{ns['a']}}}TextLine" if ns["a"] else "TextLine"):
            ws = [s.get("CONTENT", "") for s in tl.iter(f"{{{ns['a']}}}String" if ns["a"] else "String")]
            if ws:
                lines.append(" ".join(ws))
        if not lines:
            continue
        x, y, w, h = (float(tb.get(k, 0)) for k in ("HPOS", "VPOS", "WIDTH", "HEIGHT"))
        text = "\n".join(lines)
        chars = re.sub(r"\s", "", text)
        out.append({"id": tb.get("ID"), "text": text, "lines": len(lines), "x0": x / W, "y0": y / H,
                    "x1": (x + w) / W, "y1": (y + h) / H, "n_words": len(text.split()),
                    "digit_share": sum(c.isdigit() for c in chars) / max(1, len(chars))})
    return out
