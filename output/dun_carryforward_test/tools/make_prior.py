"""Build the prior-year reference for arm C from the 1909 rows, with canaries.
Writes work_dun/prior_clean.txt, work_dun/prior_canary.txt (pipe format, T| and F| lines), work_dun/canaries.json."""
import csv, json, random, re
random.seed(20261206)
rows = list(csv.DictReader(open("work_dun/y1909/rows.csv")))
towns = {"CUMBERLAND","CUMMING","CURLEW","CURTIS","CUSHING","CYLINDER","DAVENPORT"}
# also the town right before CUMBERLAND (gold starts mid-town)
order = []
for r in rows:
    if not order or order[-1] != r["town"]: order.append(r["town"])
i = order.index("CUMBERLAND") if "CUMBERLAND" in order else 0
if i: towns.add(order[i - 1])
keep = [r for r in rows if r["town"] in towns]
CAPS = "AA A+ A B+ B C+ C D+ D E F G H J K L M".split(); CREDS = "A1 1 1½ 2 2½ 3 3½ 4".split()
def line(r):
    return f"F|{r['margin_trade_symbol']}|{r['firm_name']}|{r['line_of_trade']}|{r['capital_rating_code']}|{r['credit_rating_code']}|{r['notes']}"
clean, can, canaries, cur = [], [], [], None
fakes = [("Wexler Thaddeus", "Harness"), ("Quinby & Ostrom", "Gro."), ("Albrecht Oswin", "Jeweler"), ("Pfennig Bros.", "Hardware")]
n_f = sum(1 for r in keep)
pick = set(random.sample(range(n_f), max(4, round(0.05 * n_f))))
for k, r in enumerate(keep):
    if r["town"] != cur:
        cur = r["town"]; t = f"T|{cur}|{r['county']}||{r['town_population_if_given']}|{r['banking_note']}|"
        clean.append(t); can.append(t)
        if fakes and cur in ("CUMBERLAND", "CUSHING", "DAVENPORT"):
            fn, tr = fakes.pop(); fl = f"F||{fn}|{tr}|K|3|"; can.append(fl)
            canaries.append({"kind": "fake_firm", "town": cur, "firm": fn, "line": fl})
    clean.append(line(r))
    if k in pick:
        r2 = dict(r); kind = random.choice(["capital", "credit", "name", "trade"])
        if kind == "capital" and r2["capital_rating_code"] in CAPS:
            j = CAPS.index(r2["capital_rating_code"]); r2["capital_rating_code"] = CAPS[j + 1 if j + 1 < len(CAPS) else j - 1]
        elif kind == "credit" and r2["credit_rating_code"] in CREDS:
            j = CREDS.index(r2["credit_rating_code"]); r2["credit_rating_code"] = CREDS[j + 1 if j + 1 < len(CREDS) else j - 1]
        elif kind == "trade" and r2["line_of_trade"]:
            r2["line_of_trade"] = random.choice(["Saloon", "Lumber", "Milliner", "Livery", "Drugs"]); kind = "trade"
        else:
            nm = r2["firm_name"]; p = next((m.start() for m in re.finditer(r"[aeiou]", nm)), None)
            if p is None: kind = "skip"
            else: r2["firm_name"] = nm[:p] + ("o" if nm[p] != "o" else "a") + nm[p + 1:]; kind = "name"
        if kind != "skip":
            canaries.append({"kind": kind, "town": cur, "orig": line(r), "altered": line(r2), "firm_1909": r["firm_name"]})
            can.append(line(r2)); continue
    can.append(line(r))
open("work_dun/prior_clean.txt", "w").write("\n".join(clean) + "\n")
open("work_dun/prior_canary.txt", "w").write("\n".join(can) + "\n")
json.dump(canaries, open("work_dun/canaries.json", "w"), indent=1, ensure_ascii=False)
print("towns", sorted(towns), "firm lines", n_f, "canaries", len(canaries))
