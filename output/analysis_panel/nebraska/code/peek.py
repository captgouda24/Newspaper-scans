import sys, pdfplumber
pdf = pdfplumber.open(sys.argv[1])
for pn in map(int, sys.argv[2:]):
    p = pdf.pages[pn]
    ws = p.extract_words(keep_blank_chars=False, x_tolerance=2)
    lines = {}
    for w in ws:
        lines.setdefault(round(w['top']), []).append(w)
    for t in sorted(lines)[:40]:
        print(pn, t, ' | '.join(f"{w['x0']:.0f}:{w['text']}" for w in lines[t]))
    for h in p.hyperlinks[:5]: print('LINK', h['top'], h['bottom'], h['x0'], h['uri'])
