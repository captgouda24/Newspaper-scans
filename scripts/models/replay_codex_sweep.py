"""Discover subscription GPT models via the Codex app-server, then replay offline."""
import json
from pathlib import Path
import queue
import re
import subprocess
import threading
from types import SimpleNamespace

import codex_reader as reader
from market_evidence import read, write


def models(cmd, cwd):
    reader.cli_setup(cmd, lean=False, reader=True, cwd=cwd)
    inbox = queue.Queue()
    child = subprocess.Popen([cmd, "app-server"], cwd=cwd, env=reader.subscription_env(), stdin=subprocess.PIPE,
                             stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8")
    def listen():
        try:
            for line in child.stdout:
                try:
                    inbox.put(json.loads(line))
                except ValueError:
                    pass
        finally:
            inbox.put(None)
    threading.Thread(target=listen, daemon=True).start()

    def send(method, params=None, id_=None):
        msg = {"method": method}
        if params is not None:
            msg["params"] = params
        if id_ is not None:
            msg["id"] = id_
        child.stdin.write(json.dumps(msg) + "\n")
        child.stdin.flush()

    def response(id_):
        from time import monotonic
        end = monotonic() + 30
        while monotonic() < end:
            try:
                msg = inbox.get(timeout=max(.01, end - monotonic()))
            except queue.Empty:
                break
            if msg is None:
                raise RuntimeError("Codex app-server stopped before the model catalog arrived")
            if not isinstance(msg, dict) or msg.get("id") != id_:
                continue
            if "error" in msg:
                raise RuntimeError(f"Codex app-server: {msg['error']}")
            return msg["result"]
        raise TimeoutError("Codex app-server model discovery timed out")

    try:
        send("initialize", {"clientInfo": {"name": "market-replay", "version": "1.0", "title": "Market replay"}}, 1)
        response(1)
        send("initialized")
        cursor = None
        seen = set()
        result = []
        for i in range(2, 102):
            params = {"limit": 50, "includeHidden": False}
            if cursor:
                params["cursor"] = cursor
            send("model/list", params, i)
            page = response(i)
            result.extend(page["data"])
            cursor = page.get("nextCursor")
            if not cursor:
                return result
            if cursor in seen:
                raise RuntimeError("model/list repeated its cursor")
            seen.add(cursor)
        raise RuntimeError("model/list exceeded 100 pages")
    finally:
        child.terminate()
        try:
            child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        child.stdin.close()
        child.stdout.close()


def matrix(catalog, all_efforts=False):
    rows = []
    for m in catalog:
        name = m.get("model", m.get("id", ""))
        if not re.fullmatch(r"gpt-[a-zA-Z0-9._-]+", name):
            continue
        modalities = m.get("inputModalities")
        if modalities is not None and "image" not in modalities:
            rows.append({"model": name, "skipped": "catalog lacks image input"})
            continue
        efforts = list(dict.fromkeys(e["reasoningEffort"] for e in m.get("supportedReasoningEfforts", [])))
        preferred = "medium" if "medium" in efforts else m.get("defaultReasoningEffort") or "medium"
        rows.extend({"model": name, "effort": e} for e in (efforts if all_efforts and efforts else [preferred])
                    if re.fullmatch(r"[a-zA-Z0-9_-]+", e))
    return [dict(r) for r in dict.fromkeys(tuple(x.items()) for x in rows)]


def sweep(a, run):
    dest = a.dir.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    file = dest / "matrix.json"
    if file.exists():
        saved = read(file)
        if saved["all_efforts"] != a.all_efforts or saved["plan"] != a.plan or saved["fixtures"] != str(a.fixtures.resolve()):
            raise ValueError("resume with the original plan, effort mode and fixtures, or choose a new --dir")
        plan = saved["matrix"]
    else:
        catalog = models(a.cmd, dest)
        plan = matrix(catalog, a.all_efforts)
        if not plan:
            raise ValueError("No GPT models returned by the subscription's Codex catalog")
        write(file, {"all_efforts": a.all_efforts, "plan": a.plan, "fixtures": str(a.fixtures.resolve()),
                     "matrix": plan, "catalog": catalog})
    summary = []
    for item in plan:
        if "skipped" in item:
            summary.append(item)
            continue
        name, effort = item["model"], item["effort"]
        root = dest / (name + "_" + effort)
        root.mkdir(exist_ok=True)
        attempts = sorted(root.glob("attempt-*"))
        completed = [p for p in attempts if (p / "report.json").exists() and not read(p / "report.json")["failures"]]
        if completed:
            trial = completed[-1]
        else:
            trial = root / f"attempt-{len(attempts) + 1:04}"
            run(SimpleNamespace(arm="combined", cmd=a.cmd, dir=trial, fixtures=a.fixtures,
                                plan=a.plan, model=name, effort=effort))
        report = read(trial / "report.json")
        summary.append({**item, "report": str(trial / "report.json"), "failures": report["failures"],
                        "quality": report["total_quality"], "meter": report["plan_meter"],
                        "token_proxy": report["token_proxy"]})
        write(dest / "summary.json", summary)
        # If the allowance or transport is unavailable, stop rather than
        # attempting every remaining model on a broken connection.
        if report["failures"] and (any(
                re.search(r"rate limit|usage limit|quota|try again at|unauthorized|network|timed out|not logged", text, re.I)
                for text in report["failures"].values())):
            return 1
    write(dest / "summary.json", summary)
    return int(any(r.get("failures") for r in summary))

