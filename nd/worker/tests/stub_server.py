#!/usr/bin/env python3
"""A stand-in for the nd server, for testing the worker only (standard library).
Implements just enough of nd/SPEC.md: /api/hello, /api/claim, /api/heartbeat, /api/submit/<id>, /api/fail/<id> and
/dl/<path> (with Range). Every call is recorded in `calls`; submitted archives and summaries in `submits`.

Use in a test:  s = Stub(stretches=[{...}, ...], cancel_after={id: n}); s.start(); ... s.url ...; s.stop()
Or by hand:     python3 stub_server.py --port 8099 --dl DIR   (hands out the two example stretches below)"""
import email.parser, email.policy, json, re, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOKEN = "test-token"
ROWS_HEADER_START = "edition_date,loc_id,image,side,column,segment,line,"


def stretch(sid, first, last, loc="jan1910v167p1", carry_town=None, carry_city=None, state="KANSAS"):
    return dict(stretch_id=sid, loc_id=loc, edition_date="1910-01", state_hint=state, first_image=first, last_image=last,
                per_task=2, carry_town=carry_town, carry_city=carry_city, lease_seconds=3600)


class Stub:
    def __init__(self, stretches=(), cancel_after=None, dl_dir=None, models=None, settings=None, wait_seconds=2, public=False):
        self.queue = list(stretches); self.cancel_after = dict(cancel_after or {}); self.dl_dir = Path(dl_dir) if dl_dir else None
        self.models = models or []; self.settings = settings or {"pieces": 2, "stretch_tasks": 5}; self.wait_seconds = wait_seconds
        self.calls = []; self.submits = []; self.fails = []; self.heartbeats = []; self.lock = threading.Lock(); self.hb_count = {}
        self.reject_submit = False
        self.public = public; self.auths = []        # public: a plain file host (no token needed), e.g. a release download

    # ------------------------------------------------------------------ handlers
    def handle(self, h, method):
        path = h.path.split("?")[0]; q = h.path.split("?", 1)[1] if "?" in h.path else ""
        auth = h.headers.get("Authorization", "")
        n = int(h.headers.get("Content-Length") or 0); body = h.rfile.read(n) if n else b""
        with self.lock: self.calls.append((method, path)); self.auths.append(auth)
        if not self.public and auth != "Bearer " + TOKEN and f"token={TOKEN}" not in q: return h.reply(401, {"error": "bad token"})
        if method == "GET" and path == "/api/hello":
            return h.reply(200, {"worker": "tester", "worker_version_min": "0.1.0", "models": self.models, "settings": self.settings})
        if method == "POST" and path == "/api/claim":
            req = json.loads(body or b"{}")
            assert {"worker_version", "gpu", "vram_gb"} <= set(req), req
            with self.lock:
                if self.queue: return h.reply(200, self.queue.pop(0))
            return h.reply(200, {"wait_seconds": self.wait_seconds, "reason": "no work in the queue"})
        if method == "POST" and path == "/api/heartbeat":
            req = json.loads(body)
            with self.lock:
                self.heartbeats.append(req); sid = req["stretch_id"]; self.hb_count[sid] = self.hb_count.get(sid, 0) + 1
                cancel = sid in self.cancel_after and self.hb_count[sid] >= self.cancel_after[sid]
            return h.reply(200, {"ok": True, "cancel": cancel})
        m = re.match(r"^/api/(submit|fail)/(\d+)$", path)
        if method == "POST" and m:
            sid = int(m.group(2))
            if m.group(1) == "fail":
                with self.lock: self.fails.append((sid, json.loads(body)["reason"]))
                return h.reply(200, {"ok": True})
            msg = email.parser.BytesParser(policy=email.policy.HTTP).parsebytes(
                b"Content-Type: " + h.headers["Content-Type"].encode() + b"\r\n\r\n" + body)
            parts = {p.get_param("name", header="content-disposition"): p for p in msg.iter_parts()}
            if "results" not in parts or "summary" not in parts: return h.reply(400, {"error": "missing part"})
            data = parts["results"].get_payload(decode=True)
            if len(data) > 50 * 1024 * 1024 or self.reject_submit: return h.reply(400, {"error": "rejected"})
            summary = json.loads(parts["summary"].get_payload(decode=True))
            with self.lock: self.submits.append(dict(stretch_id=sid, archive=data, summary=summary))
            return h.reply(200, {"ok": True})
        if method == "GET" and path.startswith("/dl/") and self.dl_dir:
            f = (self.dl_dir / path[4:]).resolve()
            if not str(f).startswith(str(self.dl_dir.resolve())) or not f.is_file(): return h.reply(404, {"error": "not found"})
            data = f.read_bytes(); rng = re.match(r"bytes=(\d+)-", h.headers.get("Range", ""))
            if rng:
                start = int(rng.group(1))
                if start >= len(data): return h.reply(416, {"error": "range"})
                return h.raw(206, data[start:], {"Content-Range": f"bytes {start}-{len(data) - 1}/{len(data)}"})
            return h.raw(200, data, {"Accept-Ranges": "bytes"})
        return h.reply(404, {"error": "not found"})

    # ------------------------------------------------------------------ server
    def start(self, port=0):
        stub = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self): stub.handle(self, "GET")
            def do_POST(self): stub.handle(self, "POST")
            def raw(self, code, data, headers=None):
                self.send_response(code)
                for k, v in (headers or {}).items(): self.send_header(k, v)
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
            def reply(self, code, obj):
                self.raw(code, json.dumps(obj).encode(), {"Content-Type": "application/json"})

        self.httpd = ThreadingHTTPServer(("127.0.0.1", port), H); self.httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        return self

    def stop(self): self.httpd.shutdown(); self.httpd.server_close()


if __name__ == "__main__":
    import argparse, time
    ap = argparse.ArgumentParser(); ap.add_argument("--port", type=int, default=8099); ap.add_argument("--dl")
    a = ap.parse_args()
    s = Stub([stretch(1, 331, 340), stretch(2, 341, 350)], dl_dir=a.dl).start(a.port)
    print("stub server on", s.url, "token", TOKEN, flush=True)
    try:
        while True: time.sleep(1)
    except KeyboardInterrupt: s.stop()
