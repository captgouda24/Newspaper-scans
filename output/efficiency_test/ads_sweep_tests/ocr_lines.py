import sys, re, json, urllib.request, os, time
import xml.etree.ElementTree as ET
p = sys.argv[1]; pg = json.load(open(f'{p}/params.json'))['pages'][0]
if not os.path.exists(f'{p}/ocr.xml'):
    u = f"https://chroniclingamerica.loc.gov/lccn/{pg['lccn']}/{pg['pub_date']}/ed-{pg['edition']}/seq-{pg['page_seq']}/ocr.xml"
    for k in range(4):
        try:
            open(f'{p}/ocr.xml', 'wb').write(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'newspaper-scans-research'}), timeout=120).read()); break
        except Exception as e: time.sleep(5 * (k + 1))
root = ET.parse(f'{p}/ocr.xml').getroot(); ns = root.tag.split('}')[0] + '}' if '}' in root.tag else ''
page = root.find(f'.//{ns}Page'); W, H = float(page.get('WIDTH')), float(page.get('HEIGHT'))
out = [f"# LoC OCR of {p}: one printed line per row, '[x y]' = left and top of the line in page fractions. Noisy OCR: use it only to FIND ads, never as the transcription."]
for tb in root.iter(f'{ns}TextBlock'):
    for tl in tb.iter(f'{ns}TextLine'):
        words = [s.get('CONTENT', '') for s in tl.iter(f'{ns}String')]
        if words: out.append(f"[{float(tl.get('HPOS'))/W:.3f} {float(tl.get('VPOS'))/H:.3f}] {' '.join(words)}")
open(f'{p}/ocr_lines.txt', 'w').write('\n'.join(out) + '\n'); print(p, len(out) - 1, 'lines', os.path.getsize(f'{p}/ocr_lines.txt'), 'bytes')
