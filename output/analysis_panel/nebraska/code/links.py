import sys, pdfplumber, collections
pdf = pdfplumber.open(sys.argv[1])
c = collections.Counter()
for i, p in enumerate(pdf.pages):
    for h in p.hyperlinks:
        c[h.get('uri')] += 1
for u, n in c.most_common(): print(n, u)
