#!/usr/bin/env python3
"""Publish a check set for /check. Usage: make_check_set.py <work dir> <coordinator data dir>
<work dir> holds items.json (id, r1, r2, kept, edition, state_town, w, h, ...), img/<id>.jpg and, once the Claude Opus
passes are done, blind/out*.json ({id: {name, trade, cap, cred}}) and choice/out*.json ({id: {answer}}).
Writes <data>/pages/check/: items.json (what the page shows), key.json (kept reading and the Opus verdicts; never sent to
the page), the images, and access_key.txt if there is none yet. Safe to run again as verdicts arrive."""
import glob, json, re, secrets, shutil, sys
from pathlib import Path
W, D = Path(sys.argv[1]), Path(sys.argv[2]) / "pages" / "check"; D.mkdir(parents=True, exist_ok=True)
items = json.load(open(W / "items.json"))
def norm(r): return tuple(re.sub(r"[^a-z0-9½+]", "", str(r.get(k, "")).replace("&amp;", "&").lower()) for k in ("name", "trade", "cap", "cred"))
blind, choice = {}, {}
for f in glob.glob(str(W / "blind" / "out*.json")): blind.update(json.load(open(f)))
for f in glob.glob(str(W / "choice" / "out*.json")): choice.update(json.load(open(f)))
key = {}
for i in items:
    k = dict(kept=i["kept"], diff=i["diff"], where=i["where"])
    if i["id"] in blind:
        b = norm(blind[i["id"]]); m1, m2 = b == norm(i["r1"]), b == norm(i["r2"])
        k.update(opus_blind=blind[i["id"]], opus_blind_match="1" if m1 and not m2 else "2" if m2 and not m1 else "neither")
    if i["id"] in choice: k.update(opus_choice=str(choice[i["id"]].get("answer")), opus_choice_why=choice[i["id"]].get("why", ""), opus_choice_conf=choice[i["id"]].get("confidence", ""))
    key[i["id"]] = k
    shutil.copy(W / "img" / f"{i['id']}.jpg", D / f"{i['id']}.jpg")
json.dump([dict(id=i["id"], r1=i["r1"], r2=i["r2"], edition=i["edition"], town=i["state_town"], w=i["w"], h=i["h"]) for i in items], open(D / "items.json", "w"), ensure_ascii=False)
json.dump(key, open(D / "key.json", "w"), ensure_ascii=False, indent=1)
if not (D / "access_key.txt").exists(): (D / "access_key.txt").write_text(secrets.token_hex(8) + "\n")
print(len(items), "items;", len(blind), "blind readings;", len(choice), "choices")
