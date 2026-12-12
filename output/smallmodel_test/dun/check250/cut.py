import json, os, re, sys, difflib, random, subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from PIL import Image, ImageDraw
from rapidocr import RapidOCR
R = '/home/tiago/src/Newspaper-scans'; C = Path('/tmp/sm/chk'); (C / 'img').mkdir(exist_ok=True); (C / 'crops').mkdir(exist_ok=True)
pool = json.load(open(C / 'pool.json'))[:330]
norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
def fetch(k):
    loc, img = k; d = C / 'crops' / f'{loc}_{img:04d}'
    if not d.exists() or len(list(d.glob('*.jpg'))) < 20:
        subprocess.run([sys.executable, f'{R}/scripts/smallmodel/dun_crops_local.py', loc, str(img), str(d)], capture_output=True, timeout=300)
with ThreadPoolExecutor(6) as ex: list(ex.map(fetch, sorted({(p['loc'], p['image']) for p in pool})))
eng = RapidOCR(params={"Det.limit_side_len": 2560, "Det.limit_type": "max", "Global.log_level": "error", "EngineConfig.onnxruntime.intra_op_num_threads": 4})
items = []; random.seed(7); miss = 0
for p in pool:
    if len(items) >= 250: break
    f = C / 'crops' / f"{p['loc']}_{p['image']:04d}" / f"{p['loc']}_{p['image']:04d}_{p['side']}_c{p['col']}_s{p['seg']}.jpg"
    if not f.exists(): miss += 1; continue
    o = eng(str(f)); best = (0, None)
    for b, t in zip(o.boxes if o.boxes is not None else [], o.txts or []):
        for nm in (p['kept']['name'], p['other']['name']):
            n = norm(nm); r = difflib.SequenceMatcher(None, n, norm(t)[:len(n) + 4]).ratio()
            if r > best[0]: best = (r, b)
    if best[0] < 0.6: miss += 1; continue
    ys = [q[1] for q in best[1]]; im = Image.open(f).convert('RGB'); h = max(ys) - min(ys)
    y0 = max(0, int(min(ys) - 2.2 * h)); y1 = min(im.height, int(max(ys) + 2.2 * h))
    st = im.crop((0, y0, im.width, y1)); st = st.resize((st.width * 2, st.height * 2), Image.LANCZOS)
    pad = Image.new('RGB', (st.width + 36, st.height), 'white'); pad.paste(st, (36, 0)); d = ImageDraw.Draw(pad)
    cy = int(((min(ys) + max(ys)) / 2 - y0) * 2); d.polygon([(4, cy - 12), (4, cy + 12), (30, cy)], fill=(200, 30, 30))
    iid = f"c{len(items) + 1:03d}"; pad.save(C / 'img' / f'{iid}.jpg', quality=88)
    flip = random.random() < 0.5; fmt = lambda x: ' | '.join(x[k] for k in ('name', 'trade', 'cap', 'cred'))
    a, b = (p['other'], p['kept']) if flip else (p['kept'], p['other'])
    items.append(dict(id=iid, r1=a, r2=b, kept=2 if flip else 1, edition=p['edition'], state_town=p['town'], where=[p['loc'], p['image'], p['side'], p['col'], p['seg']], diff=p['diff'], w=pad.width, h=pad.height))
json.dump(items, open(C / 'items.json', 'w'), indent=1, ensure_ascii=False); print(len(items), 'items;', miss, 'not located')
