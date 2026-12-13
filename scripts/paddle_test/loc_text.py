"""LoC's OCR text (ALTO) inside each sampled crop box, in reading order, for the same regions Paddle read.

python3 -I scripts/paddle_test/loc_text.py SAMPLE.json DATA_DIR OUT.jsonl  -> {"img", "text"} per crop
Also writes the whole page's LoC text for each full page in the sample ({"img": .../page_sNN.jpg, "text"}).
"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "markets"))
import locate  # noqa: E402

S = json.load(open(sys.argv[1])); D = sys.argv[2]
with open(sys.argv[3], "w") as f:
    for s in S:
        cache = {}
        def L(seq):
            if seq not in cache:
                fp = os.path.join(D, s["issue"], f"alto_s{seq:02d}.xml")
                cache[seq] = locate.lines(fp) if os.path.exists(fp) else None
            return cache[seq]
        for c in s["crops"]:
            ls = L(c["page_seq"])
            if ls is None:
                continue
            b = c["box"]
            sel = [l for l in ls if b[0] <= (l["x0"] + l["x1"]) / 2 <= b[2] and b[1] <= (l["y0"] + l["y1"]) / 2 <= b[3]]
            f.write(json.dumps(dict(img=os.path.join(D, s["issue"], c["tag"] + ".jpg"), text="\n".join(l["t"] for l in sel))) + "\n")
        for seq in s.get("pages", []):
            ls = L(seq)
            if ls is not None:
                f.write(json.dumps(dict(img=os.path.join(D, s["issue"], f"page_s{seq:02d}.jpg"), text="\n".join(l["t"] for l in ls),
                                        lines=[[round(l["x0"], 4), round(l["y0"], 4), round(l["x1"], 4), round(l["y1"], 4), l["t"]] for l in ls])) + "\n")
