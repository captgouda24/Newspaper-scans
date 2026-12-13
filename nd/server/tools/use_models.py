#!/usr/bin/env python3
"""Switch the coordinator, and with it every worker, to a new version of the two Dun readers. This is the only step.
Usage: use_models.py <coordinator data dir> dun=<stem> dunb=<stem> [--keep-old] [--dry-run]
  e.g. use_models.py ~/src/docker/nd/data dun=ft_glm_dun_v2 dunb=ft_ovis_dun_v2

For each stem, <data>/dl/models/ must hold <stem>.gguf, <stem>.mmproj.gguf (llama.cpp) and <stem>.tar (the Hugging Face
folder <stem>/, for vLLM). The tool lists them in dl/models.json with checksums and sizes, then sets "dun_models" in
dl/settings.json. The coordinator reads both files on every hello, so it needs no restart.

What the workers do (0.5.0 and later): they ask the coordinator for its settings when they start and again after every
stretch (and every few minutes while there is no work). When the readers named differ from the ones they run, they
finish the stretch in hand, download the new files for their backend (resumable, checksum checked), stop their model
servers, start them on the new readers and carry on; then they delete the old reader files (never GLM-OCR). If the
download or the start fails they keep the old readers and try again later. Workers run by someone else ("external"
backend) only log that other readers are named. Workers older than 0.5.0 must be updated (`nd-worker update`, or the
install command) and restarted; until then they keep the readers they started with.

Rules:
- Give every new version new stems (ft_glm_dun_v4, ...). Republishing different files under a stem already listed is
  refused: a running worker cannot fall back to the old readers then, and on Windows a file in use cannot be replaced.
- Without --keep-old the previous readers leave models.json (new installs do not download them); their files stay on
  disk here. A worker that cannot get the new readers keeps using the old ones it already has.
- models.json is written before settings.json, each in one step, so a worker never sees readers named whose files are
  not listed yet."""
import hashlib, json, os, sys
from pathlib import Path

args = [a for a in sys.argv[1:] if not a.startswith("--")]; flags = {a for a in sys.argv[1:] if a.startswith("--")}
if len(args) < 2: sys.exit(__doc__)
data = Path(args[0]).expanduser(); dl = data / "dl"; want = dict(a.split("=", 1) for a in args[1:])
if set(want) - {"dun", "dunb"}: sys.exit("only dun= and dunb= can be set")

def sha(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()

def write(p, obj):
    tmp = p.with_name(p.name + ".tmp"); tmp.write_text(json.dumps(obj, indent=1)); os.replace(tmp, p)

mj, sj = dl / "models.json", dl / "settings.json"
models = json.loads(mj.read_text()); settings = json.loads(sj.read_text()) if sj.exists() else {}
old = dict(dun="ft_glm_dun_v1", dunb="ft_ovis_dun_v1"); old.update(settings.get("dun_models") or {})
listed = {m["path"]: m.get("sha256") for m in models}
new_entries = []
for role, stem in want.items():
    for suffix, name in ((".tar", stem), (".gguf", stem), (".mmproj.gguf", stem + ".mmproj")):
        f = dl / "models" / (stem + suffix)
        if not f.is_file(): sys.exit(f"missing {f}")
        e = dict(name=name, path=f"models/{f.name}", sha256=sha(f), bytes=f.stat().st_size)
        if listed.get(e["path"]) not in (None, e["sha256"]):
            sys.exit(f"{e['path']} is already listed with other contents. Give the new version a new name (e.g. a higher _vN).")
        new_entries.append(e)
drop = set() if "--keep-old" in flags else {old[r] for r in want if old[r] != want[r]}
paths = {e["path"] for e in new_entries}
models = [m for m in models if m["path"] not in paths and not any(Path(m["path"]).name.startswith(d + ".") for d in drop)] + new_entries
settings["dun_models"] = {**(settings.get("dun_models") or {}), **want}
print("readers:", settings["dun_models"]); print("models.json:", ", ".join(m["path"].split("/")[-1] for m in models))
if "--dry-run" in flags: sys.exit(0)
write(mj, models); write(sj, settings)
print("written. Workers from 0.5.0 on switch after the stretch they are working on.")
