#!/usr/bin/env python3
"""Train the rating reader used by rating_check.py (needs torch; checking does not).

1. Cut labelled rating strips from finished tasks (crops + checked transcriptions):
     python3 scripts/dun/rating_train.py extract <crops_dir> <txt_dir> <samples_dir>
2. Fit, holding out crops whose file name matches --test-re, and save the numpy model:
     python3 scripts/dun/rating_train.py fit <samples_dir>[,<samples_dir>...] --test-re REGEX --out data/dun/rating_reader.npz
   'fit' prints held-out agreement at several confidence levels and stores min_conf in the model.
"""
import argparse, csv, os, random, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rating_check import CAPS, CREDS, HH, WW, read_txt, line_strips, prep, forward  # noqa: E402


def extract(crops, txts, out):
    import glob
    os.makedirs(out, exist_ok=True); rows = []
    for t in sorted(glob.glob(os.path.join(txts, '*_c?_s?.txt'))):
        b = os.path.basename(t)[:-4]; ip = os.path.join(crops, b + '.jpg')
        if not os.path.exists(ip): continue
        F = read_txt(t); S = line_strips(ip, F)
        for i, im in S.items():
            fn = f'{b}_{i:03d}.png'; im.save(os.path.join(out, fn))
            rows.append(dict(file=fn, crop=b, line=F[i]['line'], firm=F[i]['firm'], cap=F[i]['cap'], cred=F[i]['cred']))
        print(b, 'firm lines', len(F), 'placed', len(S), flush=True)
    w = csv.DictWriter(open(os.path.join(out, 'labels.csv'), 'w', newline=''), fieldnames=['file', 'crop', 'line', 'firm', 'cap', 'cred'])
    w.writeheader(); w.writerows(rows)


def fit(dirs, test_re, out, epochs, seed=0, cap_per_class=1200):
    if os.environ.get('OMP_THREAD_LIMIT') == '1':  # set for tesseract by rating_check; with it torch's threads nearly hang
        del os.environ['OMP_THREAD_LIMIT']
    import torch, torch.nn as nn
    from PIL import Image
    torch.set_num_threads(min(4, len(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else 4); torch.set_flush_denormal(True); random.seed(seed); torch.manual_seed(seed); np.random.seed(seed)
    S = []
    for d in dirs.split(','):
        for r in csv.DictReader(open(os.path.join(d, 'labels.csv'))):
            if r['cap'] in CAPS and r['cred'] in CREDS: r['path'] = os.path.join(d, r['file']); S.append(r)
    rx = re.compile(test_re) if test_re else None
    tr = [r for r in S if not (rx and rx.search(r['path']))]; te = [r for r in S if rx and rx.search(r['path'])]
    random.shuffle(tr); cnt = {}; keep = []
    for r in tr:   # cap very common codes (e.g. 'M 4') so rare ones are not swamped and training stays fast
        k = (r['cap'], r['cred']); cnt[k] = cnt.get(k, 0) + 1
        if cnt[k] <= cap_per_class: keep.append(r)
    print(f'training lines {len(keep)} (of {len(tr)}; at most {cap_per_class} per code pair), held out {len(te)}', flush=True); tr = keep
    load = lambda p: prep(Image.open(p).convert('L'))
    X = np.stack([load(r['path']) for r in tr]); A = torch.tensor([CAPS.index(r['cap']) for r in tr]); B = torch.tensor([CREDS.index(r['cred']) for r in tr])

    class Net(nn.Module):
        def __init__(s):
            super().__init__()
            s.c0 = nn.Conv2d(1, 16, 3, padding=1); s.c1 = nn.Conv2d(16, 32, 3, padding=1); s.c2 = nn.Conv2d(32, 64, 3, padding=1)
            s.fc = nn.Linear(64 * (HH // 8) * (WW // 8), 256); s.a = nn.Linear(256, len(CAPS)); s.b = nn.Linear(256, len(CREDS)); s.dp = nn.Dropout(.3)
        def forward(s, x):
            for c in (s.c0, s.c1, s.c2): x = nn.functional.max_pool2d(torch.relu(c(x)), 2)
            h = torch.relu(s.fc(s.dp(x.flatten(1)))); return s.a(h), s.b(h)

    def aug(x):
        x = np.roll(np.roll(x, random.randint(-6, 6), 1), random.randint(-2, 2), 0)
        return np.clip(x * random.uniform(.7, 1.3) + np.random.normal(0, .04, x.shape), 0, 1).astype(np.float32)
    net = Net(); opt = torch.optim.Adam(net.parameters(), 1e-3); lf = nn.CrossEntropyLoss()
    steps = epochs * ((len(tr) + 63) // 64); sch = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=steps)
    for ep in range(epochs):
        net.train(); idx = torch.randperm(len(tr)); tot = 0.; import time as _t; t0 = _t.time()
        for i in range(0, len(tr), 64):
            if ep == 0 and i // 64 in (1, 10, 50): print(f'  batch {i // 64}: {_t.time() - t0:.1f}s', flush=True)
            j = idx[i:i + 64]; xb = torch.tensor(np.stack([aug(X[k]) for k in j.tolist()]))[:, None]
            pa, pb = net(xb); loss = lf(pa, A[j]) + lf(pb, B[j]); opt.zero_grad(); loss.backward(); opt.step(); sch.step(); tot += float(loss.detach()) * len(j)
        print(f'epoch {ep + 1}/{epochs} loss {tot / len(tr):.4f}', flush=True)
    sd = {k: v.detach().numpy() for k, v in net.state_dict().items()}
    P = {k.replace('.weight', '.w').replace('.bias', '.b'): v for k, v in sd.items()}
    min_conf = .9
    if te:
        pa, pb = forward(P, np.stack([load(r['path']) for r in te]))
        res = [(CAPS[a.argmax()], CREDS[b.argmax()], float(a.max() * b.max())) for a, b in zip(pa, pb)]
        ok = [(c, d) == (r['cap'], r['cred']) for (c, d, _), r in zip(res, te)]
        print(f'held out {len(te)} lines: reader agrees with the transcription on {sum(ok)} ({sum(ok) / len(te):.2%})')
        for th in (.5, .8, .9, .95, .99):
            dis = sum(1 for o, (_, _, c) in zip(ok, res) if not o and c >= th)
            print(f'  listed as disagreements at sure >= {th}: {dis} ({dis / len(te):.2%})')
        for o, (c, d, cf), r in zip(ok, res, te):
            if not o and cf >= .5: print(f"  DIS {r['file']} transcribed {r['cap']!r} {r['cred']!r} reader {c!r} {d!r} sure {cf:.2f}")
    if out:
        P['min_conf'] = np.array(min_conf); np.savez_compressed(out, **P); print('saved', out)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest='cmd', required=True)
    e = sp.add_parser('extract'); e.add_argument('crops'); e.add_argument('txts'); e.add_argument('out')
    f = sp.add_parser('fit'); f.add_argument('dirs'); f.add_argument('--test-re', default=''); f.add_argument('--out'); f.add_argument('--epochs', type=int, default=25)
    a = ap.parse_args()
    if a.cmd == 'extract': extract(a.crops, a.txts, a.out)
    else: fit(a.dirs, a.test_re, a.out, a.epochs)
