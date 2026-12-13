# montage.py <side dir> <loc> <img> <agree.json> <outprefix>: strips around each disagreement, 4 per image
import json, sys
from pathlib import Path
from PIL import Image, ImageDraw
D, loc, img, aj, out = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3]), sys.argv[4], sys.argv[5]
dis = json.load(open(aj))["disagreements"]
strips = []
for k, d in enumerate(dis):
    name = f"{loc}_{img:04d}_L_c{d['col']}_s{d['seg']}"
    ls = [l for l in open(D / f"{name}.txt") if l.startswith(("F|", "T|")) and not l.startswith("T|?")]
    key = d["firm"].split()[0]
    idx = [i for i, l in enumerate(ls) if key in l] or [len(ls) // 2]
    im = Image.open(D / "crops" / f"{name}.jpg"); y = int((idx[0] + 0.5) / len(ls) * im.height)
    s = im.crop((0, max(0, y - 150), im.width, min(im.height, y + 150))).convert("RGB")
    lab = Image.new("RGB", (s.width, 26), "white"); ImageDraw.Draw(lab).text((5, 5), f"#{k} {d['kind']}: S={d.get('sonnet')} | O={d.get('opus')}", fill="red")
    st = Image.new("RGB", (s.width, s.height + 26), "white"); st.paste(lab, (0, 0)); st.paste(s, (0, 26)); strips.append(st)
for b in range(0, len(strips), 3):
    g = strips[b:b + 3]; m = Image.new("RGB", (max(x.width for x in g), sum(x.height for x in g)), "white"); y = 0
    for x in g: m.paste(x, (0, y)); y += x.height
    m.save(f"{out}_{b // 3}.png")
print(len(strips))
