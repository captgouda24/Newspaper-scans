#!/usr/bin/env python3
"""Read the crops of a Dun Reference Book task with Claude Sonnet 5.5, single-shot, then re-read flagged lines with Opus.

This is the only reader for dun_refbook_pages tasks (version 2026-12-07). The volunteer's Claude runs this script once
per task; it does not open crops or dispatch workers itself.

  python3 scripts/dun/read_images.py --task-dir work_dun/<task_id> --loc-id <loc_id> --edition <edition_date> --images <i> [<i> ...]
  (calibration) add --only-crops <crop names from params.json>

What it does
1. Reading. One `claude -p --model sonnet` call per printed page side (the 15 crops of side L or R of one scan image), all
   crops in ONE message, no tools, compact rules (scripts/dun/dun_prompt.md), rows out. This is the "single" arm of the
   cost test on main (scripts/experiments/cheap_models.py, output/cost_tests/cheap_models.md): the same system prompt,
   rules, crop labels, reply format and effort (low). A side and not a whole image goes in one message because the API
   accepts at most 2000 px per image side once a message has more than 20 images, and the full-resolution crops are up
   to about 2300 px tall. Sides run in parallel (--par). The reply is split into one .txt per crop in --task-dir, the
   files build_rows.py reads.
2. Validator. Every F| line is checked: capital code in the allowed list; credit code in the allowed list; the
   capital->credit pair allowed by the edition's key (data/dun/keys_ratings.csv); 7 fields; no sign of a field shift
   (a rating code in the trade, name or notes field, a rating glued to the end of the trade). Lines with only empty
   extra fields at the end are trimmed, not flagged.
3. Fix. Each crop with flagged lines goes to `claude -p --model opus` single-shot (that crop plus its flagged lines);
   the corrected lines replace the flagged ones. A line that is still flagged after the re-read is kept as Opus read it
   and gets an `X|` note, as the task guide asks for odd prints.
4. Log. <task-dir>/reader.json: the reader, the models served, cost (list price), lines, flags, fixes per side, and the
   usage meter; one summary line on stdout.

The script is resumable: run the same command again after an interruption and finished sides and fixes are kept
(stored in <task-dir>/read/). It stops at once, without retrying, if Claude reports a usage limit.
"""
import argparse, base64, concurrent.futures as cf, csv, itertools, json, os, re, subprocess, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
READER = "sonnet-5.5 single-shot + opus fix"
MODEL, FIX_MODEL, EFFORT = os.environ.get("DUN_MODEL", "sonnet"), "opus", os.environ.get("DUN_EFFORT", "low")
CONTEXT = os.environ.get("DUN_CONTEXT") == "1"     # 1: prepend scripts/dun/dun_context.md (purpose, layout, the key)
SCALE = float(os.environ.get("DUN_SCALE", "1"))    # <1: send crops downscaled (image tokens scale with area)
KEY_TABLE = ""
MAXOUT = "64000"
# the cost test's single-shot system prompt, unchanged
SINGLE_SYS = ("You are a careful transcriber of historical newspaper and directory scans. Reply with the transcription "
              "only, in the exact format the user gives. Never ask questions.")
CONF_DUN = ("Then one last line: C|sure, or C|unsure|why. Say unsure if any code or name was hard to read or you doubt "
            "any reading.")
TAIL = "Reply with, for each crop in order, a line `=== <crop file name>` followed by that crop's lines. Nothing else."
CAPS = "AA A+ A B+ B C+ C D+ D E F G H J K L M".split()
CREDS = "A1 1 1½ 2 2½ 3 3½ 4".split()
_CAP_RE = "|".join(re.escape(c) for c in sorted(CAPS, key=len, reverse=True))
_CRED_RE = "|".join(re.escape(c) for c in sorted(CREDS, key=len, reverse=True))
CODE_ONLY = re.compile(rf"^(?:({_CAP_RE})\s*({_CRED_RE})?|({_CRED_RE}))$")
CODE_AT_END = re.compile(rf"\s(?:{_CAP_RE})\s*(?:{_CRED_RE})$")
CROP = re.compile(r"^(?P<loc>.+)_(?P<img>\d{4})_(?P<side>[LR])_c(?P<col>\d)_s(?P<seg>\d)\.jpg$")
STOP = threading.Event()


class UsageLimit(Exception):
    pass


# ---------------------------------------------------------------- prompt (identical to the cost test's Dun single arm)
EXTRA_RULES = ""
NO_REALIGN = os.environ.get("DUN_NO_REALIGN") == "1"   # 1: old behaviour (every flagged line to Opus)   # --extra-rules: appended for layouts the standard prompt does not describe (pre-1900 books)


def dun_rules():
    t = (ROOT / "scripts" / "dun" / "dun_prompt.md").read_text(encoding="utf-8")
    ctx = ""
    if CONTEXT:
        ctx = (ROOT / "scripts" / "dun" / "dun_context.md").read_text(encoding="utf-8").replace("{KEY_TABLE}", KEY_TABLE)
    return ctx + EXTRA_RULES + re.sub(r"^\(Fetched by each task's setup command\. Subagents read only this file\.\)\n\n", "", t.split("\n", 2)[2]
                  if t.startswith("# ") else t).strip()


def crop_order(names):
    def k(n):
        m = CROP.match(n)
        return (int(m["img"]), m["side"], int(m["col"]), int(m["seg"]))
    return sorted(names, key=k)


def head_text(img, side, names):
    cols = []
    for n in names:
        m = CROP.match(n)
        c = int(m["col"])
        if not cols or cols[-1][0] != c:
            cols.append((c, []))
        cols[-1][1].append(int(m["seg"]))
    def segs(s):
        return f"segments {s[0]}-{s[-1]}" if s == list(range(s[0], s[-1] + 1)) and len(s) > 1 else \
            ("segment " if len(s) == 1 else "segments ") + ", ".join(map(str, s))
    desc = ", then ".join(f"column {c} {segs(s)}" for c, s in cols)
    page = "left" if side == "L" else "right"
    return (f"\n\nCROPS (attached below in this order): printed {page} page of scan image {img}, {desc}, at full "
            "resolution. Each column continues from the bottom of the previous one, and below a full-width city heading "
            "all five columns belong to that city. If you can't see which town a column starts in, use T|?|||||cont.")


def image_block(p):
    data = Path(p).read_bytes()
    if SCALE < 1:
        import io
        from PIL import Image
        im = Image.open(io.BytesIO(data))
        im = im.resize((max(1, int(im.width * SCALE)), max(1, int(im.height * SCALE))), Image.LANCZOS)
        b = io.BytesIO(); im.convert("RGB").save(b, "JPEG", quality=90); data = b.getvalue()
    return {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                        "data": base64.b64encode(data).decode()}}


def key_table(key):
    out = []
    for cap, creds in key.items():
        cs = " ".join(dict.fromkeys(c for c in creds if c))
        out.append(f"- {cap}: {cs}" if cap != "(credit only)" else f"- credit only (no capital code): {cs}")
    return "\n".join(out)


def read_content(crops_dir, img, side, names):
    content = [{"type": "text", "text": dun_rules() + head_text(img, side, names)}]
    for n in names:
        content += [{"type": "text", "text": f"crop {n}"}, image_block(crops_dir / n)]
    content.append({"type": "text", "text": TAIL + "\n" + CONF_DUN})
    return content


# ---------------------------------------------------------------- claude -p
def claude_cmd(model):
    st = ROOT / ".claude" / "settings.json"
    return ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            "--tools", "", "--system-prompt", SINGLE_SYS, "--setting-sources", "", "--strict-mcp-config",
            "--disable-slash-commands", "--no-session-persistence", "--permission-mode", "dontAsk",
            *(["--settings", str(st)] if st.exists() else []), "--model", model, "--effort", EFFORT]


ENV = dict(os.environ, FORCE_PROMPT_CACHING_5M="1", CLAUDE_CODE_MAX_OUTPUT_TOKENS=MAXOUT)
LIMIT_WORDS = re.compile(r"usage limit|rate limit|limit reached|hit your limit|out of extra usage|weekly limit", re.I)


def parse_stream(path):
    res, text, served, rl = None, "", set(), []
    for line in open(path, errors="replace"):
        try:
            e = json.loads(line)
        except ValueError:
            continue
        t = e.get("type")
        if t == "result":
            res = e
        elif t == "assistant":
            served.add(e["message"].get("model"))
            for c in e["message"].get("content") or []:
                if c.get("type") == "text":
                    text += c["text"]
        elif t == "rate_limit_event":
            rl.append(e.get("rate_limit_info") or {})
    return res, text, sorted(s for s in served if s and not s.startswith("<")), rl


def claude(model, content, log, timeout=1800):
    """one single-shot call (message on stdin); one retry if no result. Raises UsageLimit on a usage refusal."""
    if STOP.is_set():
        raise UsageLimit("stopped")
    msg = json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"
    rec = {"attempts": 0, "cost": 0.0}
    for att in (1, 2):
        rec["attempts"] = att
        t0 = time.time()
        with open(log, "w") as f:
            try:
                subprocess.run(claude_cmd(model), cwd=ROOT, env=ENV, input=msg, stdout=f, stderr=subprocess.STDOUT,
                               text=True, timeout=timeout)
            except subprocess.TimeoutExpired:
                pass
        res, text, served, rl = parse_stream(log)
        res = res or {}
        out = res.get("result") or text
        rec.update(wall=round(time.time() - t0, 1), text=out, turns=res.get("num_turns"), served=served,
                   usage=res.get("usage"), is_error=res.get("is_error"),
                   meter=[{k: r.get(k) for k in ("rateLimitType", "utilization", "status")} for r in rl][-1:])
        rec["cost"] += res.get("total_cost_usd") or 0
        refused = any((r.get("status") or "") == "rejected" for r in rl) or \
            ((res.get("is_error") or not res) and LIMIT_WORDS.search(out or Path(log).read_text(errors="replace")[-2000:]))
        if refused:
            STOP.set()
            raise UsageLimit((out or "usage limit")[:300])
        if res and not res.get("is_error") and out:
            break
    return rec


# ---------------------------------------------------------------- reply -> crop files
def split_reply(text):
    out, cur, conf = {}, None, None
    for l in (text or "").splitlines():
        s = l.strip()
        m = re.match(r"^=+\s*`?(\S+?\.jpg)`?\s*=*\s*$", s)
        if m:
            cur = m.group(1)
            out[cur] = []
        elif re.match(r"^C\|(sure|unsure)", s):
            conf = s
        elif cur and s and not s.startswith("```"):
            out[cur].append(l.rstrip())
    return out, conf


# ---------------------------------------------------------------- validator
def load_key(edition):
    ks = list(csv.DictReader(open(ROOT / "data" / "dun" / "keys_ratings.csv", encoding="utf-8")))
    sel = [r for r in ks if r["editions_from"] <= edition[:7] <= r["editions_to"]] or [r for r in ks if r["key_id"] == "k1910"]
    return sel[0]["key_id"], {r["capital_code"]: [r[f"credit_{g}"] for g in ("high", "good", "fair", "limited")] for r in sel}


def normalise(line):
    """trim empty extra fields at the end of an F| line (a stray trailing pipe is not a field shift)"""
    p = line.rstrip().split("|")
    while len(p) > 7 and p[-1].strip() == "":
        p.pop()
    return "|".join(p)


def flag(line, key):
    """None if the F| line passes, else the reason"""
    p = line.split("|")
    if len(p) != 7:
        return f"{len(p) - 1} fields instead of 6"
    _, sym, firm, trade, cap, cred, note = [x.strip() for x in p]
    if cap and cap not in CAPS:
        return "capital code not in the allowed list"
    if cred and cred not in CREDS:
        return "credit code not in the allowed list"
    if cap and cred and cred not in key.get(cap, []):
        return "capital/credit pair not allowed by this edition's key"
    if not cap and cred and cred not in key.get("(credit only)", []) and cred not in ("1", "1½", "2", "3", "4"):
        return "credit-only code not allowed by this edition's key"
    if not firm:
        return "empty firm name"
    for name, v in (("trade", trade), ("firm name", firm), ("notes", note)):
        if v and CODE_ONLY.match(v.replace(" ", " ")):
            return f"field shift: a rating code in the {name} field"
    if not cap and not cred and CODE_AT_END.search(trade):
        return "field shift: the rating is at the end of the trade field"
    return None


def repair_format(line, key):
    """Last resort after the Opus re-read, for a line still flagged for its format: move values between fields
    without changing any of them. (a) a 5-field line: insert the one empty field that makes it pass; (b) a note
    ("See Atlanta.") in the capital or credit field with no rating on the line: move it to the notes field.
    Returns the repaired line, or None if no single such move makes it pass."""
    p = line.split("|")
    if len(p) == 6:
        ok = sorted({q for q in ("|".join(p[:i] + [""] + p[i:]) for i in range(3, 7)) if not flag(q, key)})
        return ok[0] if len(ok) == 1 else None
    if len(p) == 7:
        _, sym, firm, trade, cap, cred, note = p
        vals = [v for v in (cap, cred) if v.strip()]
        if len(vals) == 1 and not CODE_ONLY.match(vals[0].strip()) and not note.strip():
            q = "|".join(["F", sym, firm, trade, "", "", vals[0].strip()])
            return q if not flag(q, key) else None
    return None


CODEISH = re.compile(r"^A{3}\+?1?$|^(?:[A-M]{1,2}\+?\s*)?(?:A1|\d[½¼¾]?)?$|^[A-M]{1,2}\+?$")
NOTE_RX = re.compile(r"^(Branch|Br\b|See |Also|Succ|Formerly|\(d\))", re.I)


def realign(line, key):
    """Before any Opus call: an F| line flagged only for its layout (5 or 7+ fields, a rating in the trade or notes
    field) is laid out again by keeping the symbol and firm name and placing the other non-empty values, in order, into
    trade | capital | credit | notes. Accepted only when exactly one placement passes flag() and no code-like value
    lands in trade or notes (one text value that could be trade or a note goes to notes if it reads like one: "See",
    "Branch of"). No value is changed. On the KS 1909/1910 and 1890 pilots (2,480 flagged lines) this matched Opus's
    re-read on codes and layout for 2,100 and avoided 1,066 of 1,206 fix calls ($29 of $33)."""
    p = [x.replace("\u200b", "").strip() for x in line.split("|")]
    if p[0] != "F" or len(p) < 3:
        return None
    sym, firm, rest = p[1], p[2], [v for v in p[3:] if v]
    if len(rest) > 4:
        return None
    sols = set()
    for slots in itertools.combinations(range(4), len(rest)):
        f = ["", "", "", ""]
        for i, v in zip(slots, rest):
            f[i] = v
        if any(v and CODEISH.match(v) for v in (f[0], f[3])):
            continue
        q = "|".join(["F", sym, firm] + f)
        if not flag(q, key):
            sols.add(q)
    if len(sols) > 1:
        sols = {q for q in sols if (NOTE_RX.match(q.split("|")[6]) if q.split("|")[6]
                                    else not NOTE_RX.match(q.split("|")[3] or "x"))}
    return sols.pop() if len(sols) == 1 else None


FIX_ASK = ("\n\nThe crop is attached. A first reader wrote the lines below from it, but they failed an automatic check: a "
           "rating code that is not valid, a capital/credit pair this edition's key does not allow, or a field in the "
           "wrong place (the F| line has exactly 6 fields after F: margin symbol | firm name | line of trade | capital "
           "code | credit code | notes). Find each entry on the crop and reply with its corrected F| line, exactly as "
           "printed, one per line in the same order and nothing else. If the print really shows that rating, keep it, but "
           "always write exactly 6 fields after F| (a note such as \"See ...\" or \"Br ...\" goes in the last field).\n")


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--task-dir", required=True, help="the task folder; crops in <task-dir>/crops (from crops.py)")
    ap.add_argument("--loc-id", required=True)
    ap.add_argument("--edition", required=True, help="edition_date from the task params, e.g. 1910-01")
    ap.add_argument("--images", type=int, nargs="+", required=True)
    ap.add_argument("--only-crops", nargs="*", default=None, help="calibration: read only these crops (params.json only_crops)")
    ap.add_argument("--par", type=int, default=4, help="calls at once (default 4)")
    ap.add_argument("--extra-rules", default=None, help="file of extra rules put before the prompt (e.g. "
                    "scripts/dun_near/dun_prompt_pre1900.md); not for 1900-24 queue tasks")
    a = ap.parse_args()
    if a.extra_rules:
        global EXTRA_RULES
        EXTRA_RULES = Path(a.extra_rules).read_text(encoding="utf-8").strip() + "\n\n"
    W = Path(a.task_dir)
    C, R = W / "crops", W / "read"
    R.mkdir(parents=True, exist_ok=True)
    key_id, key = load_key(a.edition)
    global KEY_TABLE
    KEY_TABLE = key_table(key)

    units = []   # (img, side, [crop names])
    for img in a.images:
        names = sorted(p.name for p in C.glob(f"{a.loc_id}_{img:04d}_*_c?_s?.jpg"))
        if a.only_crops is not None:
            names = [n for n in names if n in set(a.only_crops)]
        for side in ("L", "R"):
            ns = crop_order([n for n in names if CROP.match(n)["side"] == side])
            if ns:
                units.append((img, side, ns))
    if not units:
        sys.exit(f"no crops for images {a.images} in {C} (run crops.py first)")

    def read_unit(u):
        img, side, names = u
        tag = f"{img:04d}_{side}"
        out = R / f"{tag}.json"
        if out.exists():
            rec = json.load(open(out))
            if rec.get("ok"):
                return tag, rec
        rec = claude(MODEL, read_content(C, img, side, names), R / f"{tag}.jsonl")
        crops, conf = split_reply(rec["text"])
        missing = [n for n in names if n not in crops]
        rec["missing_first_pass"] = missing
        for n in missing:   # a crop the reply left out: read it alone, same prompt
            r1 = claude(MODEL, read_content(C, img, side, [n]), R / f"{tag}_{n[:-4]}.jsonl")
            rec["cost"] += r1["cost"]
            c1, _ = split_reply(r1["text"])
            if n in c1:
                crops[n] = c1[n]
        rec.update(crops={n: crops.get(n) for n in names}, confidence=conf, model=MODEL,
                   ok=all(crops.get(n) for n in names))
        rec.pop("text", None)
        json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
        return tag, rec

    recs, errs = {}, []
    with cf.ThreadPoolExecutor(a.par) as ex:
        futs = {ex.submit(read_unit, u): u for u in units}
        for f in cf.as_completed(futs):
            try:
                tag, rec = f.result()
                recs[tag] = rec
            except UsageLimit as e:
                errs.append(f"USAGE LIMIT: {e}")
            except Exception as e:   # noqa: BLE001
                errs.append(f"{futs[f][:2]}: {e!r}")
    if STOP.is_set() or errs:
        print("STOPPED: " + "; ".join(errs[:3]) + "\nNothing was guessed. Run the same command again later; finished "
              "sides are kept. If this is a usage limit, stop and tell the project owner.")
        sys.exit(3)

    # validate, then Opus fix per crop with flags
    def fix_crop(tag, n, lines, fl):
        out = R / f"fix_{n[:-4]}.json"
        if out.exists():
            return json.load(open(out))
        content = [image_block(C / n), {"type": "text", "text": dun_rules() + FIX_ASK + "\n".join(lines[k] for k, _ in fl)}]
        r = claude(FIX_MODEL, content, R / f"fix_{n[:-4]}.jsonl")
        new = [normalise(l.strip()) for l in (r.get("text") or "").splitlines() if l.strip().startswith("F|")]
        rec = {"crop": n, "asked": [lines[k] for k, _ in fl], "reasons": [w for _, w in fl], "got": new,
               "cost": r["cost"], "served": r.get("served"), "meter": r.get("meter")}
        json.dump(rec, open(out, "w"), indent=1, ensure_ascii=False)
        return rec

    jobs, per_side = [], {}
    for tag, rec in recs.items():
        s = per_side.setdefault(tag, {"lines": 0, "flagged": 0, "fixed": 0, "format_repaired": 0, "kept_with_note": 0,
                                     "reasons": {}})
        for n, ls in rec["crops"].items():
            ls = [normalise(l) if l.startswith("F|") else l for l in (ls or [])]
            rec["crops"][n] = ls
            fl = [(k, flag(l, key)) for k, l in enumerate(ls) if l.startswith("F|")]
            s["lines"] += len(fl)
            fl = [(k, w) for k, w in fl if w]
            for _, w in fl:
                s["reasons"][w] = s["reasons"].get(w, 0) + 1
            s["flagged"] += len(fl)
            if not NO_REALIGN:
                keep = []
                for k, w in fl:          # layout-only problems: realign by script, no Opus call
                    q = realign(ls[k], key)
                    if q:
                        ls[k] = q
                        s["realigned"] = s.get("realigned", 0) + 1
                    else:
                        keep.append((k, w))
                fl = keep
            if fl:
                jobs.append((tag, n, ls, fl))
    fixes, fix_cost, fix_served = {}, 0.0, set()
    with cf.ThreadPoolExecutor(a.par) as ex:
        futs = {ex.submit(fix_crop, *j): j for j in jobs}
        for f in cf.as_completed(futs):
            tag, n, ls, fl = futs[f]
            try:
                fx = f.result()
            except UsageLimit as e:
                errs.append(f"USAGE LIMIT: {e}")
                continue
            except Exception as e:   # noqa: BLE001
                errs.append(f"fix {n}: {e!r}")
                continue
            fixes[n] = fx
            fix_cost += fx["cost"]
            fix_served |= set(fx.get("served") or [])
    if STOP.is_set():
        print("STOPPED during the Opus fixes: " + "; ".join(errs[:3]) + "\nRun the same command again later; finished "
              "work is kept. If this is a usage limit, stop and tell the project owner.")
        sys.exit(3)

    # apply fixes, write the crop files
    for tag, n, ls, fl in jobs:
        s = per_side[tag]
        fx = fixes.get(n)
        notes = {}
        if fx and len(fx["got"]) == len(fl):
            for (k, w), new in zip(fl, fx["got"]):
                if new != ls[k]:
                    s["fixed"] += 1
                ls[k] = new
                w2 = flag(new, key)
                rep = repair_format(new, key) if w2 else None
                if rep:
                    ls[k] = rep
                    s["format_repaired"] = s.get("format_repaired", 0) + 1
                elif w2:
                    s["kept_with_note"] += 1
                    notes[k] = f"X|validator: {w2}; kept as read again by Opus: {new}"
        else:
            for k, w in fl:
                rep = repair_format(ls[k], key)
                if rep:
                    ls[k] = rep
                    s["format_repaired"] = s.get("format_repaired", 0) + 1
                    continue
                s["kept_with_note"] += 1
                notes[k] = f"X|validator: {w}; Opus re-read gave no matching line: {ls[k]}"
        recs[tag]["crops"][n] = [y for k, l in enumerate(ls) for y in ([l, notes[k]] if k in notes else [l])]
    written = 0
    for tag, rec in recs.items():
        for n, ls in rec["crops"].items():
            if ls and not ls[0].startswith(("T|", "S|")):
                ls.insert(0, "T|?|||||cont")   # the prompt's own rule for an unknown town at the top of a crop
            (W / n.replace(".jpg", ".txt")).write_text("\n".join(ls or ["T|?|||||cont", "X|reader returned nothing"]) + "\n",
                                                       encoding="utf-8")
            written += 1

    read_cost = sum(r["cost"] for r in recs.values())
    served = sorted({m for r in recs.values() for m in r.get("served") or []})
    meter = next((r["meter"] for r in list(recs.values()) + list(fixes.values()) if r.get("meter")), None)
    tot = {k: sum(s.get(k, 0) for s in per_side.values())
           for k in ("lines", "flagged", "realigned", "fixed", "format_repaired", "kept_with_note")}
    log = {"reader": READER, "model": MODEL, "fix_model": FIX_MODEL, "effort": EFFORT, "served_read": served,
           "served_fix": sorted(fix_served), "key_id": key_id, "edition": a.edition, "loc_id": a.loc_id, "images": a.images,
           "crops_written": written, **tot, "cost_read_usd": round(read_cost, 4), "cost_fix_usd": round(fix_cost, 4),
           "cost_usd": round(read_cost + fix_cost, 4), "per_side": per_side,
           "confidence": {t: r.get("confidence") for t, r in recs.items()},
           "missing_first_pass": {t: r.get("missing_first_pass") for t, r in recs.items() if r.get("missing_first_pass")},
           "meter": meter, "errors": errs}
    json.dump(log, open(W / "reader.json", "w"), indent=1, ensure_ascii=False)
    print(f"reader: {READER} | {written} crop files, {tot['lines']} firm lines | flagged {tot['flagged']} (realigned by script {tot['realigned']}), changed by Opus "
          f"{tot['fixed']}, fields moved by script {tot['format_repaired']}, kept with X note {tot['kept_with_note']} | ${read_cost + fix_cost:.2f} list "
          f"(read {read_cost:.2f}, fix {fix_cost:.2f}) | log {W / 'reader.json'}")
    if errs:
        print("errors: " + "; ".join(errs[:3]))
        sys.exit(2)


if __name__ == "__main__":
    main()
