"""Rough parse of NARA OCR text of microfilm T947 (Records of Farmers' Marketing and Purchasing Cooperatives,
RG 103, series NAID 688989625): one record card per co-operative (front: name, state, town, county, enterprise,
selling, buying, organized, membership/sales by year; back: out-of-business date and cause).
Input: <dir> of <fileunit naId>.jsonl.gz as harvested from catalog.archives.gov/proxy/extractedText/<naId>.
Output CSV: one row per front card. Heuristic; the OCR interleaves columns, so check against images.
usage: python3 -I t947_parse.py <dir> <fileunits.json> <out.csv>"""
import gzip, json, re, sys, csv, glob, os
d, fu_path, out = sys.argv[1:4]
STATES = ["Alabama","Alaska","Arizona","Arkansas","California","Colorado","Connecticut","Delaware","Florida","Georgia","Hawaii",
 "Idaho","Illinois","Indiana","Iowa","Kansas","Kentucky","Louisiana","Maine","Maryland","Massachusetts","Michigan","Minnesota",
 "Mississippi","Missouri","Montana","Nebraska","Nevada","New Hampshire","New Jersey","New Mexico","New York","North Carolina",
 "North Dakota","Ohio","Oklahoma","Oregon","Pennsylvania","Puerto Rico","Rhode Island","South Carolina","South Dakota","Tennessee",
 "Texas","Utah","Vermont","Virginia","Washington","West Virginia","Wisconsin","Wyoming"]
ABBR = {"Ia.":"Iowa","Ia":"Iowa","Kans.":"Kansas","Kan.":"Kansas","Nebr.":"Nebraska","Neb.":"Nebraska","Minn.":"Minnesota",
 "Mich.":"Michigan","Wis.":"Wisconsin","N. Dak.":"North Dakota","N.Dak.":"North Dakota","S. Dak.":"South Dakota","S.Dak.":"South Dakota",
 "N. D.":"North Dakota","S. D.":"South Dakota","Ill.":"Illinois","Ind.":"Indiana","Mo.":"Missouri","Okla.":"Oklahoma","Colo.":"Colorado",
 "Mont.":"Montana","Tex.":"Texas","Wash.":"Washington","Ore.":"Oregon","Calif.":"California","Pa.":"Pennsylvania","N. Y.":"New York"}
FIELD = re.compile(r"^(MEMBERSHIP|BUSINESS|ENTERPRISE|YEAR|MEMBERS|SELLING|BUYING|ORGANIZED|Members and Patrons|Business|Elevator)\b")
YEAR = re.compile(r"\b(18[6-9]\d|19[0-4]\d)\b")
fu = {x["_source"]["record"]["naId"]: x["_source"]["record"]["title"] for x in json.load(open(fu_path))["body"]["hits"]["hits"]}
def state_of(line):
    s = line.strip().rstrip(",").strip()
    if s in STATES: return s
    return ABBR.get(s)
rows = []
for f in sorted(glob.glob(os.path.join(d, "*.jsonl.gz"))):
    na = int(os.path.basename(f).split(".")[0]); title = fu.get(na, "")
    objs = [json.loads(l) for l in gzip.open(f, "rt")]
    for i, o in enumerate(objs):
        t = o.get("extractedText") or ""
        if "OUT OF BUSINESS" in t[:80] or not re.search(r"ORGANIZED", t): continue
        lines = [l.strip() for l in t.split("\n") if l.strip()]
        head = []
        for l in lines[:12]:
            if FIELD.match(l): break
            head.append(l)
        si = next((k for k, l in enumerate(head) if state_of(l)), None)
        if si is None: continue
        state = state_of(head[si])
        pre = head[:si]
        if pre and re.fullmatch(r"[\dA-Z ]{1,12}", pre[0]) and not re.search(r"[a-z]", pre[0]): pre = pre[1:]
        name = " ".join(pre).rstrip(",")
        rest = [l for l in head[si+1:] if not re.fullmatch(r"[\d ]+", l)]
        town = rest[0].rstrip(",") if rest else ""
        town = re.sub(r"^(R\.? ?F\.? ?D\.?|Rt\.?|Route)\s*#?\s*\d*,?\s*", "", town).strip()
        county = re.sub(r"\s*\d+$", "", rest[1]).rstrip(",") if len(rest) > 1 else ""
        m = re.search(r"ORGANIZED(.{0,60})", t, re.S); org = ""
        if m:
            y = YEAR.search(m.group(1)); org = y.group(1) if y else ""
        ent = re.search(r"ENTERPRISE\s*([^\n]*)", t); ent = ent.group(1).strip() if ent else ""
        sel = re.search(r"SELLING\s*([^\n]*)", t); sel = sel.group(1).strip() if sel else ""
        out_y = ""; cause = ""
        if i + 1 < len(objs):
            b = objs[i + 1].get("extractedText") or ""
            if "OUT OF BUSINESS" in b[:80]:
                mo = re.search(r"\bOUT\b(.{0,40})", b.split("OUT OF BUSINESS", 1)[1], re.S)
                ys = YEAR.findall(mo.group(1)) if mo else []
                out_y = ys[0] if ys else ""
                mc = re.search(r"CAUSE\s*([^\n]*)", b); cause = mc.group(1).strip()[:80] if mc else ""
        blob = (name + " " + ent + " " + sel).lower()
        grain = bool(re.search(r"elev|grain|eltr|wheat|corn|oats", blob))
        rows.append([na, title, o["objectId"], state, town, county, name, ent[:60], sel[:60], org, out_y, int(grain), cause])
with open(out, "w", newline="") as fh:
    w = csv.writer(fh)
    w.writerow(["fileunit_naid", "fileunit_title", "object_id", "state", "town", "county", "name", "enterprise", "selling",
                "organized_year", "out_year", "grain_flag", "out_cause"])
    w.writerows(rows)
print(len(rows), "cards")
