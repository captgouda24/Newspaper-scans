import sys, re, csv, pdfplumber
pdf = pdfplumber.open(sys.argv[1]); out = sys.argv[2]
rows = []; county = town = None
for pn, p in enumerate(pdf.pages):
    if pn == 0: continue
    ws = p.extract_words(x_tolerance=2)
    links = [h for h in p.hyperlinks if h['x0'] > 380]
    # group words by line
    lines = []
    for w in sorted(ws, key=lambda w: (w['top'], w['x0'])):
        if lines and abs(lines[-1][0] - w['top']) <= 2.5: lines[-1][1].append(w)
        else: lines.append([w['top'], [w]])
    items = []
    for top, wl in lines:
        txt = ' '.join(w['text'] for w in wl)
        if re.match(r'(Place of|Pages|Digitized|Page \d+ of)', txt) or 'Archive Links' in txt or txt.strip()=='Digitized': continue
        x = min(w['x0'] for w in wl)
        left = [w for w in wl if w['x0'] < 250]
        yrs = [w for w in wl if 250 <= w['x0'] < 320]
        pgs = [w for w in wl if 320 <= w['x0'] < 400]
        lnk = [w for w in wl if w['x0'] >= 400]
        items.append(dict(top=top, x=x, left=' '.join(w['text'] for w in left),
            yrs=' '.join(w['text'] for w in yrs), pgs=' '.join(w['text'] for w in pgs),
            lnk=' '.join(w['text'] for w in lnk), page=pn+1))
    data = [it for it in items if it['yrs']]
    for it in data: it['frags'] = [(it['top'], it['left'])] if it['left'] else []
    for it in items:
        if it['yrs']:
            it['county'], it['town'] = county, town
        elif it['x'] < 62 and it['left']: county, town = it['left'], None
        elif it['x'] < 82 and it['left']: town = it['left']
        elif it['left']:
            # title fragment -> nearest data line
            if not data: print('ORPHAN', pn+1, it['left']); continue
            d = min(data, key=lambda d: abs(d['top'] - it['top']))
            d['frags'].append((it['top'], it['left']))
    # county/town assigned at time of data line must reflect headers above it; recompute in order
    for it in data:
        it['title'] = ' '.join(t for _, t in sorted(it['frags']))
        L = [h for h in links if abs((h['top']+h['bottom'])/2 - (it['top']+5)) < 7]
        it['url'] = L[0]['uri'] if L else ''
        rows.append(it)
with open(out, 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['page','county','town','title','years','pages','archive_label','url'])
    for r in rows: w.writerow([r['page'], r['county'], r['town'], r['title'], r['yrs'], r['pgs'], r['lnk'], r['url']])
print(len(rows))
