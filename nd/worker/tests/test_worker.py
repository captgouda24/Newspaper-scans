#!/usr/bin/env python3
"""Tests for nd_worker.py against the stub server, with --dry-run (no GPU).
Run: python3 -m unittest discover -s nd/worker/tests -v      (or pytest nd/worker/tests)
Needs the finished task folders in ND_DRYRUN_RESULTS (default /tmp/sm/e2e: ten tasks of jan1910v167p1, images 331-350)."""
import csv, io, json, os, signal, subprocess, sys, tarfile, tempfile, time, unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent; WORKER = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(WORKER))
import stub_server
from stub_server import Stub, stretch, TOKEN
import nd_worker

RESULTS = Path(os.environ.get("ND_DRYRUN_RESULTS", "/tmp/sm/e2e"))
TASK_FILES = {"rows.csv", "review.csv", "check_report.txt", "carry.json"}


def count_csv(p):
    with open(p, newline="", encoding="utf-8") as f: return sum(1 for _ in csv.reader(f)) - 1


def wait_for(cond, timeout=60, step=0.2):
    end = time.time() + timeout
    while time.time() < end:
        if cond(): return True
        time.sleep(step)
    return False


class WorkerRun:
    """nd_worker.py run --dry-run in a subprocess with its own ND_HOME."""
    def __init__(self, stub, delay=0.5, hb=1, extra_env=None, config=None, home=None):
        self.home = Path(home or tempfile.mkdtemp(prefix="ndw-home-"))
        if config: (self.home / "config.json").write_text(json.dumps(config))
        self.env = dict(os.environ, ND_HOME=str(self.home), ND_SERVER=stub.url, ND_TOKEN=TOKEN, ND_DRYRUN_RESULTS=str(RESULTS),
                        ND_DRYRUN_DELAY=str(delay), ND_HEARTBEAT_SECONDS=str(hb), ND_FAIL_PAUSE="0", ND_RETRY_MAX="1")
        self.env.update(extra_env or {})
        self.out = open(self.home / "test-stdout.txt", "w+")
        self.p = subprocess.Popen([sys.executable, str(WORKER / "nd_worker.py"), "run", "--dry-run"], env=self.env,
                                  stdout=self.out, stderr=subprocess.STDOUT)

    def cli(self, *args):
        return subprocess.run([sys.executable, str(WORKER / "nd_worker.py"), *args], env=self.env, capture_output=True, text=True, timeout=200)

    def wait(self, timeout=60): return self.p.wait(timeout)

    def text(self): self.out.flush(); return (self.home / "test-stdout.txt").read_text()

    def close(self):
        if self.p.poll() is None: self.p.kill(); self.p.wait()
        self.out.close()


@unittest.skipUnless((RESULTS / "run_log.jsonl").exists(), f"no prepared results in {RESULTS}")
class DryRunTests(unittest.TestCase):
    def setUp(self): self.runs = []; self.stubs = []

    def tearDown(self):
        for r in self.runs: r.close()
        for s in self.stubs: s.stop()

    def start(self, stub, **kw):
        stub.start(); self.stubs.append(stub); r = WorkerRun(stub, **kw); self.runs.append(r); return r

    def check_archive(self, sub, first, last):
        names = [f"Djan1910v167p1_{i:04d}" for i in range(first, last + 1, 2)]
        t = tarfile.open(fileobj=io.BytesIO(sub["archive"]), mode="r:gz")
        members = {m.name for m in t.getmembers() if m.isfile()}
        want = {f"{n}/{f}" for n in names for f in TASK_FILES} | {"run_log.jsonl", "city_headings.json"}
        self.assertEqual(members, want)                          # exactly these: no crops, images or raw model output
        s = sub["summary"]
        self.assertEqual([x["task"] for x in s["tasks"]], names)
        for x in s["tasks"]:
            self.assertEqual(set(x), {"task", "rows", "hard_errors", "review_lines", "sec", "trace"})
            rows = t.extractfile(f"{x['task']}/rows.csv").read().decode()
            self.assertTrue(rows.startswith(stub_server.ROWS_HEADER_START))
            self.assertEqual(x["rows"], sum(1 for _ in csv.reader(io.StringIO(rows))) - 1)
            # Djan1910v167p1_0349 (pages without firm listings) has an empty rows.csv: the worker writes the header
            if (RESULTS / x["task"] / "rows.csv").stat().st_size: self.assertGreater(x["rows"], 1000)
            else: self.assertEqual(x["rows"], 0)
            rep = (RESULTS / x["task"] / "check_report.txt").read_text()
            self.assertIn(f"HARD ERRORS ({x['hard_errors']})", rep)
            self.assertEqual(x["review_lines"], count_csv(RESULTS / x["task"] / "review.csv"))
        last_carry = json.loads((RESULTS / names[-1] / "carry.json").read_text())
        self.assertEqual((s["carry_town"], s["carry_city"]), (last_carry["carry_town"], last_carry["carry_city"]))
        self.assertEqual(s["gpu"], "dry-run"); self.assertEqual(s["worker_version"], nd_worker.VERSION)
        self.assertIsInstance(s["seconds"], float)

    def test_two_stretches_then_stop(self):
        stub = Stub([stretch(1, 331, 340), stretch(2, 341, 350, carry_town="X")])
        r = self.start(stub, delay=0.6, hb=1)
        self.assertTrue(wait_for(lambda: len(stub.submits) == 2, 90), r.text())
        self.check_archive(stub.submits[0], 331, 340); self.check_archive(stub.submits[1], 341, 350)
        # heartbeats: about one a second while a stretch runs, tasks_done counted from run_log.jsonl, never more than 5
        hb1 = [h for h in stub.heartbeats if h["stretch_id"] == 1]
        self.assertGreaterEqual(len(hb1), 2)
        done = [h["tasks_done"] for h in hb1]
        self.assertEqual(done, sorted(done)); self.assertTrue(all(0 <= d <= 5 for d in done)); self.assertGreater(max(done), 0)
        self.assertTrue(all(isinstance(h["note"], str) for h in hb1))
        # it keeps asking for work after the queue is empty
        self.assertTrue(wait_for(lambda: stub.calls.count(("POST", "/api/claim")) >= 4, 30))
        st = r.cli("status"); self.assertIn("is running", st.stdout); self.assertIn("2 stretches", st.stdout)
        self.assertFalse((r.home / "work" / "1").exists() or (r.home / "work" / "2").exists())
        sp = r.cli("stop"); self.assertIn("has stopped", sp.stdout)
        self.assertEqual(r.wait(30), 0)
        self.assertEqual(stub.fails, [])                         # nothing held while waiting, so nothing to give back
        self.assertFalse((r.home / "nd-worker.pid").exists())
        self.assertIn("not running", r.cli("status").stdout)
        self.assertIn("rows", r.text())

    def test_cancel(self):
        stub = Stub([stretch(7, 331, 340)], cancel_after={7: 2})
        r = self.start(stub, delay=1.0, hb=1)
        self.assertTrue(wait_for(lambda: "withdrew stretch 7" in r.text(), 60), r.text())
        self.assertTrue(wait_for(lambda: stub.calls.count(("POST", "/api/claim")) >= 2, 30))   # carries on
        self.assertEqual(stub.submits, []); self.assertEqual(stub.fails, [])
        self.assertFalse((r.home / "work" / "7").exists())
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_stop_during_stretch_reports_failure(self):
        stub = Stub([stretch(9, 331, 340)])
        r = self.start(stub, delay=1.0, hb=1)
        self.assertTrue(wait_for(lambda: len(stub.heartbeats) >= 1, 30), r.text())
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)
        self.assertEqual(stub.fails, [(9, "stopped by user")])
        self.assertEqual(stub.submits, []); self.assertFalse((r.home / "work" / "9").exists())

    def test_fail_path_three_in_a_row(self):
        # images 901-910 have no prepared results: every task lacks rows.csv
        stub = Stub([stretch(11, 901, 910), stretch(12, 911, 920), stretch(13, 921, 930), stretch(14, 331, 340)])
        r = self.start(stub, delay=0.05, hb=1)
        self.assertEqual(r.wait(60), 1, r.text())
        self.assertEqual([f[0] for f in stub.fails], [11, 12, 13])
        self.assertIn("no rows.csv", stub.fails[0][1])
        self.assertIn("Three stretches in a row failed", r.text())
        self.assertEqual(stub.submits, []); self.assertEqual(len(stub.queue), 1)

    def test_failure_then_success_resets_count(self):
        stub = Stub([stretch(21, 901, 902), stretch(22, 331, 334), stretch(23, 903, 904), stretch(24, 905, 906)])
        r = self.start(stub, delay=0.05, hb=1)
        self.assertTrue(wait_for(lambda: len(stub.fails) == 3, 60), r.text())
        self.assertEqual(len(stub.submits), 1)
        time.sleep(1); self.assertIsNone(r.p.poll())             # 1 fail, 1 success, 2 fails: still running
        r.p.send_signal(signal.SIGTERM); self.assertEqual(r.wait(30), 0)

    def test_rejected_submit_is_reported_as_failure(self):
        stub = Stub([stretch(31, 331, 332)]); stub.reject_submit = True
        r = self.start(stub, delay=0.05, hb=1)
        self.assertTrue(wait_for(lambda: len(stub.fails) == 1, 30), r.text())
        self.assertIn("rejected", stub.fails[0][1])
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_server_unreachable_is_retried(self):
        stub = Stub([stretch(41, 331, 332)]); stub.start(); url = stub.url; stub.stop()   # nothing listening there now
        home = Path(tempfile.mkdtemp(prefix="ndw-home-"))
        env = dict(os.environ, ND_HOME=str(home), ND_SERVER=url, ND_TOKEN=TOKEN, ND_DRYRUN_RESULTS=str(RESULTS), ND_RETRY_MAX="1")
        p = subprocess.Popen([sys.executable, str(WORKER / "nd_worker.py"), "run", "--dry-run"], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        time.sleep(4); self.assertIsNone(p.poll())
        p.send_signal(signal.SIGINT); out = p.communicate(timeout=30)[0]
        self.assertEqual(p.returncode, 0); self.assertIn("Could not reach the server", out)

    def test_bad_token(self):
        stub = Stub([]); r = self.start(stub, extra_env={"ND_TOKEN": "wrong"})
        self.assertEqual(r.wait(30), 1); self.assertIn("did not accept this worker's token", r.text())


class UpdateTest(unittest.TestCase):
    def test_update_installs_archive(self):
        dl = Path(tempfile.mkdtemp(prefix="ndw-dl-"))
        subprocess.run(["sh", str(WORKER / "build_archive.sh"), str(dl)], check=True, capture_output=True)
        stub = Stub([], dl_dir=dl).start()
        try:
            home = Path(tempfile.mkdtemp(prefix="ndw-home-"))
            env = dict(os.environ, ND_HOME=str(home), ND_SERVER=stub.url, ND_TOKEN=TOKEN)
            r = subprocess.run([sys.executable, str(WORKER / "nd_worker.py"), "update"], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertTrue((home / "app" / "scripts" / "smallmodel" / "dun_run.py").exists())
            self.assertTrue(os.access(home / "nd-worker", os.X_OK))
            self.assertIn("Updated", r.stdout)
        finally: stub.stop()


FAKE_LLAMA = """#!/usr/bin/env python3
# stands in for llama-server: answers /v1/models on --port (only with the --api-key, if one is given) and records
# LD_LIBRARY_PATH and its arguments
import http.server, json, os, sys
a = sys.argv[1:]; port = int(a[a.index("--port") + 1])
print(json.dumps(dict(args=a, ld=os.environ.get("LD_LIBRARY_PATH"))), flush=True)
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def do_GET(self):
        key = a[a.index("--api-key") + 1] if "--api-key" in a else None
        if key and self.headers.get("Authorization") != "Bearer " + key:
            self.send_response(401); self.send_header("Content-Length", "0"); self.end_headers(); return
        b = json.dumps({"data": [{"id": a[a.index("--alias") + 1]}]}).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
http.server.HTTPServer(("127.0.0.1", port), H).serve_forever()
"""


def tgz(dest, files):
    """files: {archive path: text}; executables are the names without a dot."""
    with tarfile.open(dest, "w:gz") as t:
        for name, text in files.items():
            data = text.encode(); ti = tarfile.TarInfo(name); ti.size = len(data); ti.mode = 0o755 if "." not in Path(name).name else 0o644
            t.addfile(ti, io.BytesIO(data))


class InstallShTest(unittest.TestCase):
    """install.sh against the stub: a fake nvidia-smi, and the Python environment / Hugging Face steps skipped
    (ND_INSTALL_SKIP_ENV=1), so the checks, downloads with resume, checksums, unpacking and config are exercised.
    llama.cpp releases come from a second, public stub (like GitHub): the token must not be sent there."""
    def setUp(self):
        import hashlib
        self.dl = Path(tempfile.mkdtemp(prefix="ndw-dl-")); self.bin = Path(tempfile.mkdtemp(prefix="ndw-bin-"))
        self.rel = Path(tempfile.mkdtemp(prefix="ndw-rel-"))
        subprocess.run(["sh", str(WORKER / "build_archive.sh"), str(self.dl)], check=True, capture_output=True)
        src = Path(tempfile.mkdtemp()); (src / "ft_glm_dun_v1").mkdir(); (src / "ft_glm_dun_v1" / "config.json").write_text("{}")
        (src / "ft_glm_dun_v1" / "model.safetensors").write_bytes(os.urandom(300000))
        (self.dl / "models").mkdir()
        with tarfile.open(self.dl / "models" / "ft_glm_dun_v1.tar", "w") as t: t.add(src / "ft_glm_dun_v1", arcname="ft_glm_dun_v1")
        self.gguf = ["glm_ocr.gguf", "glm_ocr.mmproj.gguf", "ft_glm_dun_v1.gguf", "ft_glm_dun_v1.mmproj.gguf", "ft_ovis_dun_v1.gguf", "ft_ovis_dun_v1.mmproj.gguf"]
        for g in self.gguf: (self.dl / "models" / g).write_bytes(os.urandom(200000))
        models = []
        for f in ["models/ft_glm_dun_v1.tar"] + [f"models/{g}" for g in self.gguf]:
            b = (self.dl / f).read_bytes(); models.append(dict(name=Path(f).stem, path=f, sha256=hashlib.sha256(b).hexdigest(), bytes=len(b)))
        (self.rel / "dl").mkdir()
        tgz(self.rel / "dl" / "llama-b13070-bin-ubuntu-cuda-x64.tar.gz", {"llama-b13070/llama-server": "#!/bin/sh\n", "llama-b13070/libllama.so": "x"})
        tgz(self.rel / "dl" / "cudart-llama-bin-linux-cuda-x64.tar.gz", {"cudart-llama-b13070-bin-ubuntu-cuda-12.8-x64/libcudart.so.12": "x", "cudart-llama-b13070-bin-ubuntu-cuda-12.8-x64/libcublas.so.12": "x"})
        tgz(self.rel / "dl" / "llama-b13070-bin-ubuntu-vulkan-x64.tar.gz", {"llama-b13070/llama-server": "#!/bin/sh\n", "llama-b13070/libggml-vulkan.so": "x"})
        self.relstub = Stub([], dl_dir=self.rel / "dl", public=True).start(); r = self.relstub.url
        settings = {"pieces": 2, "stretch_tasks": 5,
                    "llamacpp_linux_cuda_urls": [f"{r}/dl/llama-b13070-bin-ubuntu-cuda-x64.tar.gz", f"{r}/dl/cudart-llama-bin-linux-cuda-x64.tar.gz"],
                    "llamacpp_linux_vulkan_url": f"{r}/dl/llama-b13070-bin-ubuntu-vulkan-x64.tar.gz"}
        self.stub = Stub([], dl_dir=self.dl, models=models, settings=settings).start()
        self.home = Path(tempfile.mkdtemp(prefix="ndw-home-")) / ".nd-worker"
        self.setgpu("NVIDIA GeForce RTX 3060, 12288")

    def tearDown(self): self.stub.stop(); self.relstub.stop()

    def setgpu(self, line):
        f = self.bin / "nvidia-smi"
        if line is None: f.unlink(missing_ok=True); return
        f.write_text(f"#!/bin/sh\necho '{line}'\n"); f.chmod(0o755)

    def install(self, token=TOKEN, **extra):
        env = dict(os.environ, ND_HOME=str(self.home), ND_INSTALL_SKIP_ENV="1", ND_INSTALL_PYTHON=sys.executable,
                   ND_INSTALL_GLIBC="2.39", PATH=f"{self.bin}:{os.environ['PATH']}")
        env.update(extra)
        return subprocess.run(["sh", str(WORKER / "install.sh"), token, self.stub.url + "/"], env=env, capture_output=True, text=True, timeout=120)

    def gets(self, stub, start=0): return [p for m, p in stub.calls[start:] if m == "GET"]

    def test_cuda_install_twice_and_resume(self):
        part = self.home / "models" / "ft_ovis_dun_v1.gguf.part"; part.parent.mkdir(parents=True)
        part.write_bytes((self.dl / "models" / "ft_ovis_dun_v1.gguf").read_bytes()[:70000])     # an interrupted download
        r = self.install(); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("CUDA build", r.stdout)
        for g in self.gguf: self.assertEqual((self.home / "models" / g).read_bytes(), (self.dl / "models" / g).read_bytes())
        self.assertNotIn("/dl/models/ft_glm_dun_v1.tar", self.gets(self.stub))                 # vLLM folders are not for llama.cpp
        self.assertFalse((self.home / "models" / "ft_glm_dun_v1").exists())
        exe = self.home / "llama" / "llama-b13070" / "llama-server"
        self.assertTrue(os.access(exe, os.X_OK)); cud = self.home / "llama" / "cudart-llama-b13070-bin-ubuntu-cuda-12.8-x64"
        self.assertTrue((cud / "libcudart.so.12").exists())
        self.assertEqual(nd_worker.find_llama_server(self.home), str(exe))
        self.assertEqual(nd_worker.llama_dirs(exe, self.home / "llama"), [str(exe.parent), str(cud)])
        self.assertTrue(all(a == "" for a in self.relstub.auths))                               # no token to other hosts
        self.assertTrue((self.home / "app" / "nd_worker.py").exists()); self.assertTrue(os.access(self.home / "nd-worker", os.X_OK))
        cfg = json.loads((self.home / "config.json").read_text())
        self.assertEqual((cfg["token"], cfg["server"], cfg["backend"], cfg["vram_gb"]), (TOKEN, self.stub.url, "llamacpp", 12.0))
        self.assertEqual(oct((self.home / "config.json").stat().st_mode & 0o777), "0o600")
        self.assertIn(str(self.home / "nd-worker") + " run", r.stdout); self.assertIn(str(self.home / "nd-worker") + " stop", r.stdout)
        cfg["llamacpp_extra_args"] = ["--flash-attn", "on"]; (self.home / "config.json").write_text(json.dumps(cfg))
        n, n2 = len(self.stub.calls), len(self.relstub.calls); r2 = self.install()
        self.assertEqual(r2.returncode, 0, r2.stdout + r2.stderr)
        self.assertIn("already downloaded", r2.stdout); self.assertIn("already installed", r2.stdout)
        self.assertFalse([p for p in self.gets(self.stub, n) if p.startswith("/dl/models/")])     # finished downloads are skipped
        self.assertEqual(self.gets(self.relstub, n2), [])
        self.assertEqual(json.loads((self.home / "config.json").read_text())["llamacpp_extra_args"], ["--flash-attn", "on"])

    def test_cuda_needs_libgomp(self):
        r = self.install(ND_INSTALL_NO_SYSTEM_GOMP="1"); self.assertEqual(r.returncode, 1)
        self.assertIn("libgomp", r.stderr); self.assertIn("sudo apt install libgomp1", r.stderr)
        self.setgpu(None); vk = self.bin / "vulkaninfo"; vk.write_text("#!/bin/sh\n"); vk.chmod(0o755)
        r = self.install(ND_INSTALL_NO_SYSTEM_GOMP="1"); self.assertEqual(r.returncode, 0, r.stderr)   # the Vulkan build does not need it

    def test_vulkan(self):
        self.setgpu(None)
        r = self.install(ND_INSTALL_NO_SYSTEM_VULKAN="1")
        self.assertEqual(r.returncode, 1); self.assertIn("Vulkan", r.stderr); self.assertIn("libvulkan1", r.stderr)
        vk = self.bin / "vulkaninfo"; vk.write_text("#!/bin/sh\n"); vk.chmod(0o755)
        r = self.install(ND_INSTALL_NO_SYSTEM_VULKAN="1"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Vulkan build", r.stdout)
        self.assertEqual(self.gets(self.relstub), ["/dl/llama-b13070-bin-ubuntu-vulkan-x64.tar.gz"])
        self.assertTrue((self.home / "llama" / "llama-b13070" / "libggml-vulkan.so").exists())
        cfg = json.loads((self.home / "config.json").read_text())
        self.assertEqual(cfg["backend"], "llamacpp"); self.assertNotIn("vram_gb", cfg)

    def test_vllm_opt_in(self):
        r = self.install(ND_BACKEND="vllm"); self.assertEqual(r.returncode, 1); self.assertIn("16 GB or more", r.stderr)
        self.setgpu("NVIDIA GeForce RTX 4090, 24564")
        r = self.install(ND_BACKEND="vllm"); self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue((self.home / "models" / "ft_glm_dun_v1" / "config.json").exists())
        self.assertFalse(list((self.home / "models").glob("*.gguf"))); self.assertEqual(self.relstub.calls, [])
        cfg = json.loads((self.home / "config.json").read_text()); self.assertEqual((cfg["backend"], cfg["vram_gb"]), ("vllm", 24.0))

    def test_checks(self):
        r = self.install(ND_INSTALL_GLIBC="2.35"); self.assertEqual(r.returncode, 1)
        self.assertIn("2.35", r.stderr); self.assertIn("Ubuntu 24.04", r.stderr)
        r = self.install("wrong"); self.assertEqual(r.returncode, 1); self.assertIn("did not accept the token", r.stderr)
        r = self.install(""); self.assertEqual(r.returncode, 1); self.assertIn("no token given", r.stderr)
        r = self.install(ND_BACKEND="onnx"); self.assertEqual(r.returncode, 1); self.assertIn("ND_BACKEND", r.stderr)


class BackendTests(unittest.TestCase):
    def setUp(self):
        self.models = Path(tempfile.mkdtemp(prefix="ndw-models-"))
        for d in ("ft_glm_dun_v1", "ft_ovis_dun_v1"): (self.models / d).mkdir(); (self.models / d / "config.json").write_text("{}")
        for stem in ("glm_ocr", "ft_glm_dun_v1", "ft_ovis_dun_v1"):
            (self.models / f"{stem}.gguf").write_text("x"); (self.models / f"{stem}.mmproj.gguf").write_text("x")

    def test_choose_backend(self):
        cb = nd_worker.choose_backend
        self.assertEqual(cb({}), "llamacpp"); self.assertEqual(cb({"backend": ""}), "llamacpp")
        self.assertEqual(cb({"backend": "llamacpp"}), "llamacpp"); self.assertEqual(cb({"backend": "VLLM"}), "vllm")
        with self.assertRaises(nd_worker.Fatal): cb({"backend": "onnx"})

    def test_usable_memory_fallbacks(self):
        um = nd_worker.usable_memory; G = 2**30
        nv = lambda: ("NVIDIA GeForce RTX 3060", 12288, 9830)
        never = lambda: self.fail("should not be asked")
        # (a) nvidia-smi free memory wins, on Linux and Windows, over the config
        self.assertEqual(um({"vram_gb": 24}, nvidia=nv, windows=never, win=False), (9.6, 12.0, "NVIDIA GeForce RTX 3060", "measured by nvidia-smi"))
        self.assertEqual(um({}, nvidia=nv, windows=never, win=True)[0], 9.6)
        # (b) Windows: registry size minus the dedicated usage counter
        w = lambda: {"size": 16 * G, "name": "AMD Radeon RX 6800 XT", "dedicated": 5.5 * G, "shared": 0.2 * G}
        self.assertEqual(um({}, nvidia=lambda: None, windows=w, win=True), (10.5, 16.0, "AMD Radeon RX 6800 XT", "measured by Windows"))
        self.assertEqual(um({}, nvidia=lambda: None, windows=lambda: {"size": 16 * G, "dedicated": 17 * G}, win=True)[0], 0.0)
        # (c) no counter: card size (config, else registry) minus 3 GB; probe failures fall through
        self.assertEqual(um({"vram_gb": 16}, nvidia=lambda: None, windows=lambda: {"size": 16 * G, "dedicated": None}, win=True)[0], 13.0)
        self.assertEqual(um({}, nvidia=lambda: None, windows=lambda: {"size": 8 * G, "dedicated": None}, win=True)[:2], (5.0, 8.0))
        self.assertEqual(um({"vram_gb": 16}, nvidia=lambda: None, windows=lambda: None, win=True)[0], 13.0)
        self.assertEqual(um({}, nvidia=lambda: None, windows=lambda: None, win=True), (9.0, 12.0, None, "a guess: card size from config.json minus 3 GB"))
        # Linux without an NVIDIA card (Vulkan): config minus 3, Windows probe not used
        self.assertEqual(um({"vram_gb": 8}, nvidia=lambda: None, windows=never, win=False)[0], 5.0)

    def test_slots_table(self):
        for gb, n in ((0, 2), (5.0, 2), (6.9, 2), (7, 4), (9.9, 4), (10, 6), (13.9, 6), (14, 8), (22, 8), (80, 8)):
            self.assertEqual(nd_worker.llamacpp_slots(gb), n, gb)

    def test_shared_watch(self):
        G = 2**30; vals = iter([1 * G, 1.5 * G, 2.2 * G, 5 * G])
        w = nd_worker.SharedWatch(probe=lambda: next(vals))
        self.assertFalse(w.check()); self.assertTrue(w.check()); self.assertFalse(w.check())   # warns once
        self.assertFalse(nd_worker.SharedWatch(probe=lambda: None).check())                      # no counter: silent
        def boom(): raise OSError("no counter")
        self.assertFalse(nd_worker.SharedWatch(probe=boom).check())

    def test_llama_env(self):
        h = Path(tempfile.mkdtemp()); L = h / "llama"; main = L / "llama-b13070"; cud = L / "cudart-llama-b13070-bin-ubuntu-cuda-12.8-x64"
        for d, f in ((main, "llama-server"), (main, "libllama.so"), (cud, "libcudart.so.12"), (cud, "libcublas.so.12.8.4"), (L / "docs", "README.md")):
            d.mkdir(parents=True, exist_ok=True); (d / f).write_text("")
        e = nd_worker.llama_env(main / "llama-server", {"LD_LIBRARY_PATH": "/usr/local/cuda/lib64", "X": "1"}, root=L)
        self.assertEqual(e["LD_LIBRARY_PATH"], os.pathsep.join([str(main), str(cud), "/usr/local/cuda/lib64"])); self.assertEqual(e["X"], "1")
        self.assertEqual(nd_worker.llama_env(main / "llama-server", {}, root=L)["LD_LIBRARY_PATH"], os.pathsep.join([str(main), str(cud)]))
        self.assertEqual(nd_worker.llama_env("/elsewhere/llama-server", {}, root=L)["LD_LIBRARY_PATH"], "/elsewhere")

    def test_llamacpp_servers_start_and_stop(self):
        """The real start path with a fake llama-server: one at a time, ready on /v1/models, LD_LIBRARY_PATH set, stopped."""
        for port in (8101, 8104, 8105):
            if nd_worker.port_in_use(port): self.skipTest(f"port {port} is in use")
        h = Path(tempfile.mkdtemp(prefix="ndw-home-")); d = h / "llama" / "llama-b13070"; d.mkdir(parents=True)
        cud = h / "llama" / "cudart-llama-b13070-bin-ubuntu-cuda-12.8-x64"; cud.mkdir(); (cud / "libcudart.so.12").write_text("")
        exe = d / "llama-server"; exe.write_text(FAKE_LLAMA.replace("/usr/bin/env python3", sys.executable)); exe.chmod(0o755)
        old = os.environ.get("ND_HOME"); os.environ["ND_HOME"] = str(h)
        try:
            found = nd_worker.find_llama_server(); self.assertEqual(found, str(exe))
            key = "k-" + os.urandom(6).hex()
            plan = nd_worker.llamacpp_plan({}, 6, self.models, found, key)
            st = nd_worker.State("test", "llamacpp")
            # with the wrong key the readiness check is refused (so the key really is sent and checked)
            bad = nd_worker.ModelServers(plan[:1], st, nd_worker.llama_env(found), api_key="wrong")
            p0 = nd_worker.popen(plan[0][2], h / "bad.log", h, nd_worker.llama_env(found))
            with self.assertRaises(nd_worker.Fatal): bad.wait_ready("glm-ocr", 8101, p0, h / "bad.log", timeout=4)
            nd_worker.kill_tree(p0, grace=5); self.assertTrue(wait_for(lambda: not nd_worker.port_in_use(8101), 10))
            srv = nd_worker.ModelServers(plan, st, nd_worker.llama_env(found), api_key=key)
            srv.start()
            pids = [p.pid for _, _, p, _ in srv.procs]; self.assertEqual(len(pids), 3)
            self.assertEqual(json.loads((h / "state.json").read_text())["server_pids"], pids)
            for name in ("glm-ocr", "dun", "dunb"):
                rec = json.loads([l for l in (h / "logs" / f"server-{name}.log").read_text().splitlines() if l.startswith("{")][-1])
                self.assertEqual(rec["ld"].split(os.pathsep)[:2], [str(d), str(cud)]); self.assertEqual(rec["args"][rec["args"].index("--alias") + 1], name)
                self.assertEqual(rec["args"][rec["args"].index("--api-key") + 1], key)
            self.assertIsNone(srv.dead())
            srv.stop()
            for pid in pids: self.assertFalse(nd_worker.pid_alive(pid))
            for port in (8101, 8104, 8105): self.assertFalse(nd_worker.port_in_use(port))
        finally:
            if old is None: os.environ.pop("ND_HOME", None)
            else: os.environ["ND_HOME"] = old

    def test_servers_start_together_and_fall_back(self):
        """ModelServers with an `alone` plan: all three started at once when the card has enough free memory; a server
        that fails then is named, and the servers are started again one after another; with too little free memory they
        start one after another at once."""
        for port in (8101, 8104, 8105):
            if nd_worker.port_in_use(port): self.skipTest(f"port {port} is in use")
        h = Path(tempfile.mkdtemp(prefix="ndw-home-")); d = h / "llama" / "llama-b13070"; d.mkdir(parents=True)
        exe = d / "llama-server"; exe.write_text(FAKE_LLAMA.replace("/usr/bin/env python3", sys.executable)); exe.chmod(0o755)
        old = os.environ.get("ND_HOME"); os.environ["ND_HOME"] = str(h)
        try:
            key = "k-" + os.urandom(6).hex(); st = nd_worker.State("test", "vllm"); made = []
            self.addCleanup(lambda: [m.stop() for m in made])
            good = nd_worker.llamacpp_plan({}, 4, self.models, str(exe), key)
            bad = [(n, p, [sys.executable, "-c", "import sys; print('no memory for dun'); sys.exit(3)"] if n == "dun" else c) for n, p, c in good]
            log = lambda: (h / "logs" / "worker.log").read_text()
            # enough free memory: together
            srv = nd_worker.ModelServers(good, st, None, key, alone=good, need_mib=1000, free_mib=lambda: 2000); made.append(srv)
            srv.start(); self.assertEqual(len(srv.procs), 3); self.assertIn("Starting the 3 model servers together", log())
            self.assertNotIn("Starting model server 1 of 3", log()); srv.stop()
            self.assertTrue(wait_for(lambda: not any(nd_worker.port_in_use(p) for p in (8101, 8104, 8105)), 15))
            # one fails while they start together: named, the others stopped, then one after another
            (h / "logs" / "worker.log").unlink()
            srv = nd_worker.ModelServers(bad, st, None, key, alone=good, need_mib=1000, free_mib=lambda: 2000); made.append(srv)
            srv.start(); text = log()
            self.assertIn("Starting the model servers together failed: The model server dun stopped while loading (exit code 3) (see", text)
            self.assertIn("Starting model server 3 of 3 (dunb)", text); self.assertEqual(len(srv.procs), 3); self.assertIsNone(srv.dead())
            again = srv.again(); self.assertIs(again.plan, good); self.assertIsNone(again.alone)
            srv.stop()
            self.assertTrue(wait_for(lambda: not any(nd_worker.port_in_use(p) for p in (8101, 8104, 8105)), 15))
            # too little free memory: one after another without trying together; a failure is still named
            (h / "logs" / "worker.log").unlink()
            srv = nd_worker.ModelServers(good, st, None, key, alone=bad, need_mib=1000, free_mib=lambda: 500); made.append(srv)
            with self.assertRaises(nd_worker.Fatal) as e: srv.start()
            self.assertIn("The model server dun stopped while loading (exit code 3)", str(e.exception)); self.assertIn("no memory for dun", str(e.exception))
            self.assertIn("starting them one after another", log()); self.assertNotIn("together.", log())
            srv.stop()
        finally:
            if old is None: os.environ.pop("ND_HOME", None)
            else: os.environ["ND_HOME"] = old

    def test_vllm_kv_and_plan_together(self):
        self.assertEqual(nd_worker.vllm_kv({}, 16311), nd_worker.VLLM_KV_BYTES["16 GB"])
        self.assertIsNone(nd_worker.vllm_kv({}, 24564)); self.assertIsNone(nd_worker.vllm_kv({}, 12288))
        self.assertIsNone(nd_worker.vllm_kv({"vllm_start_together": False}, 16311))
        kv = (111, 222, 333)
        _, _, plan = nd_worker.vllm_plan({}, 16311, self.models, "vllm", None, None, kv)
        for (name, _, cmd), want in zip(plan, kv):
            self.assertEqual(cmd[cmd.index("--kv-cache-memory-bytes") + 1], str(want))
            self.assertIn("--gpu-memory-utilization", cmd)
            self.assertEqual(json.loads(cmd[cmd.index("--limit-mm-per-prompt") + 1]), {"video": 0})
        self.assertNotIn("--kv-cache-memory-bytes", nd_worker.vllm_plan({}, 16311, self.models, "vllm")[2][0][2])

    def test_vllm_plan_by_card_size(self):
        for mib, shares, workers in ((22000, ("0.24", "0.30", "0.30"), 64), (24564, ("0.24", "0.30", "0.30"), 64),
                                     (81920, ("0.24", "0.30", "0.30"), 64), (16311, ("0.31", "0.31", "0.31"), 64)):
            cfg = {"vllm_extra_args": ["--enforce-eager"], "vllm_extra_args_by_server": {"dunb": ["--trust-remote-code"]}}
            label, w, plan = nd_worker.vllm_plan(cfg, mib, self.models, "/env/bin/vllm", "secret-key")
            self.assertEqual(w, workers)
            self.assertEqual([(n, p) for n, p, _ in plan], [("glm-ocr", 8101), ("dun", 8104), ("dunb", 8105)])
            for (name, port, cmd), share in zip(plan, shares):
                self.assertEqual(cmd[:2], ["/env/bin/vllm", "serve"])
                i = cmd.index("--gpu-memory-utilization"); self.assertEqual(cmd[i + 1], share)
                self.assertEqual(cmd[cmd.index("--served-model-name") + 1], name)
                self.assertEqual(cmd[cmd.index("--host") + 1], "127.0.0.1"); # the last --max-model-len wins: 4096 on the 16 GB profile
                self.assertEqual([cmd[i + 1] for i, x in enumerate(cmd) if x == "--max-model-len"][-1], "8192" if mib >= 22000 else "4096")
                self.assertEqual("--kv-cache-dtype" in cmd, mib < 22000); self.assertEqual(cmd[cmd.index("--max-num-seqs") + 1], "64")
                self.assertEqual(cmd[cmd.index("--port") + 1], str(port)); self.assertIn("--enforce-eager", cmd)
                self.assertEqual("--trust-remote-code" in cmd, name == "dunb")
                self.assertEqual(cmd[cmd.index("--api-key") + 1], "secret-key")
            self.assertEqual(plan[0][2][2], "zai-org/GLM-OCR")
            self.assertEqual(plan[1][2][2], str(self.models / "ft_glm_dun_v1")); self.assertEqual(plan[2][2][2], str(self.models / "ft_ovis_dun_v1"))
        for mib in (8192, 12288, 14999): self.assertIsNone(nd_worker.vllm_profile(mib))

    def test_servers_for_settings(self):
        self.assertEqual(nd_worker.servers_for({}), nd_worker.SERVERS)
        sv = nd_worker.servers_for({"dun_models": {"dun": "ft_glm_dun_v2", "dunb": "ft_ovis_dun_v2", "glm-ocr": "x"}})
        self.assertEqual(sv[0], nd_worker.SERVERS[0])
        self.assertEqual(sv[1], ("dun", 8104, "ft_glm_dun_v2", "ft_glm_dun_v2")); self.assertEqual(sv[2][2:], ("ft_ovis_dun_v2", "ft_ovis_dun_v2"))
        with self.assertRaises(nd_worker.Fatal): nd_worker.llamacpp_plan({}, 4, self.models, "llama-server", servers=sv)

    def test_vllm_plan_missing_model(self):
        with self.assertRaises(nd_worker.Fatal): nd_worker.vllm_plan({}, 24564, self.models / "nothing", "vllm")

    def test_llamacpp_plan(self):
        flags = ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"]
        for n in (2, 4, 6, 8):
            plan = nd_worker.llamacpp_plan({"llamacpp_extra_args": ["--threads", "4"], "llamacpp_extra_args_by_server": {"dunb": ["--ubatch-size", "512"]}},
                                           n, self.models, "C:/nd/llama/llama-server.exe", "the-key")
            self.assertEqual([(a, b) for a, b, _ in plan], [("glm-ocr", 8101), ("dun", 8104), ("dunb", 8105)])
            want = {"glm-ocr": (4, 4096), "dun": (n, 6144), "dunb": (n, 6144)}
            for (name, port, cmd), stem in zip(plan, ("glm_ocr", "ft_glm_dun_v1", "ft_ovis_dun_v1")):
                self.assertEqual(cmd[0], "C:/nd/llama/llama-server.exe")
                self.assertEqual(cmd[cmd.index("-m") + 1], str(self.models / f"{stem}.gguf"))
                self.assertEqual(cmd[cmd.index("--mmproj") + 1], str(self.models / f"{stem}.mmproj.gguf"))
                self.assertEqual(cmd[cmd.index("--alias") + 1], name); self.assertEqual(cmd[cmd.index("--port") + 1], str(port))
                slots, per = want[name]
                self.assertEqual(cmd[cmd.index("-np") + 1], str(slots)); self.assertEqual(cmd[cmd.index("-c") + 1], str(slots * per))
                self.assertEqual(cmd[cmd.index("-ngl") + 1], "99"); self.assertIn("--no-webui", cmd)
                self.assertEqual(cmd[cmd.index("--host") + 1], "127.0.0.1"); self.assertEqual(cmd[cmd.index("--api-key") + 1], "the-key")
                self.assertEqual(any(cmd[i:i + 6] == flags for i in range(len(cmd))), name == "dun")      # 8-bit cache for dun only
                self.assertEqual(cmd[cmd.index("--threads") + 1], "4"); self.assertEqual("--ubatch-size" in cmd, name == "dunb")
        self.assertNotIn("--api-key", nd_worker.llamacpp_plan({}, 4, self.models, "llama-server")[0][2])
        (self.models / "ft_ovis_dun_v1.mmproj.gguf").unlink()
        with self.assertRaises(nd_worker.Fatal): nd_worker.llamacpp_plan({}, 4, self.models, "llama-server")

    def test_find_llama_server(self):
        h = Path(tempfile.mkdtemp()); self.assertIsNone(nd_worker.find_llama_server(h))
        (h / "llama" / "build-x" / "bin").mkdir(parents=True); exe = h / "llama" / "build-x" / "bin" / "llama-server"; exe.write_text("")
        self.assertEqual(nd_worker.find_llama_server(h), str(exe))
        top = h / "llama" / "llama-server"; top.write_text(""); self.assertEqual(nd_worker.find_llama_server(h), str(top))
        w = h / "llama" / "llama-b13070-bin-win-vulkan-x64"; w.mkdir(); (w / "llama-server.exe").write_text("")
        self.assertEqual(nd_worker.find_llama_server(h, win=True), str(w / "llama-server.exe"))

    def test_dun_run_cmd(self):
        s = stretch(5, 331, 340, carry_town="COUNCIL GROVE", carry_city=None, state="KANSAS")
        cmd = nd_worker.dun_run_cmd("/env/python", s, {"pieces": 3}, 16, Path("/w/5"))
        self.assertEqual(cmd[0], "/env/python"); self.assertTrue(cmd[1].endswith(os.path.join("scripts", "smallmodel", "dun_run.py")))
        a = dict(zip(cmd[2::2], cmd[3::2]))
        self.assertEqual(a, {"--loc-id": "jan1910v167p1", "--edition": "1910-01", "--first": "331", "--last": "340", "--per-task": "2",
                             "--out": str(Path("/w/5")), "--model": "dun", "--url": "http://127.0.0.1:8104/v1", "--second-model": "dunb",
                             "--second-url": "http://127.0.0.1:8105/v1", "--ocr-model": "glm-ocr", "--ocr-url": "http://127.0.0.1:8101/v1",
                             "--pieces": "3", "--workers": "16", "--state": "KANSAS", "--carry-town": "COUNCIL GROVE"})
        s2 = dict(s, state_hint=None, carry_town=None, carry_city="DES MOINES")
        a2 = nd_worker.dun_run_cmd("py", s2, {}, 64, Path("/w"))
        self.assertNotIn("--state", a2); self.assertNotIn("--carry-town", a2); self.assertIn("DES MOINES", a2)
        self.assertEqual(a2[a2.index("--pieces") + 1], "2"); self.assertNotIn("--api-key", a2)
        a3 = nd_worker.dun_run_cmd("py", s, {}, 6, Path("/w"), "the-key")
        self.assertEqual(a3[-2:], ["--api-key", "the-key"]); self.assertEqual(a3[a3.index("--workers") + 1], "6")

    def test_task_names(self):
        self.assertEqual([n for n, _ in nd_worker.task_names(stretch(1, 331, 340))],
                         [f"Djan1910v167p1_{i:04d}" for i in (331, 333, 335, 337, 339)])


# ---------------------------------------------------------------------------------------------- reader models follow the server
V2 = {"dun": "ft_glm_dun_v2", "dunb": "ft_ovis_dun_v2"}
READERS = ("ft_glm_dun_v1", "ft_ovis_dun_v1", "ft_glm_dun_v2", "ft_ovis_dun_v2")


class ModelStub(Stub):
    """The stub server plus: callbacks run when the n-th result arrives (before it is answered), downloads that stop
    after a given number of bytes (once), and the Range header of every download."""
    def __init__(self, *a, **kw):
        super().__init__(*a, **kw); self.on_submit = {}; self.cut = {}; self.ranges = []

    def handle(self, h, method):
        path = h.path.split("?")[0]
        if method == "GET" and path.startswith("/dl/"):
            with self.lock: self.ranges.append((path, h.headers.get("Range")))
            n = self.cut.pop(path, None)
            if n is not None:                                 # announce the whole file, send only n bytes, hang up
                data = (self.dl_dir / path[4:]).read_bytes()
                h.send_response(200); h.send_header("Content-Length", str(len(data))); h.end_headers()
                h.wfile.write(data[:n]); h.wfile.flush(); h.close_connection = True; return
        if method == "POST" and path.startswith("/api/submit/"):
            fn = self.on_submit.get(len(self.submits) + 1)
            if fn: fn()
        return super().handle(h, method)

    def downloads(self): return [p for p, _ in self.ranges]


def make_models(dl, size=120000):
    """GLM-OCR and two reader versions in dl/models, as use_models.py publishes them: <stem>.gguf, <stem>.mmproj.gguf and
    <stem>.tar (the folder <stem>/ with config.json) for each reader."""
    m = Path(dl) / "models"; m.mkdir(parents=True, exist_ok=True)
    for stem in ("glm_ocr",) + READERS:
        for suf in (".gguf", ".mmproj.gguf"): (m / (stem + suf)).write_bytes(os.urandom(size))
        if stem == "glm_ocr": continue
        src = Path(tempfile.mkdtemp()) / stem; src.mkdir()
        (src / "config.json").write_text(json.dumps({"name": stem})); (src / "model.safetensors").write_bytes(os.urandom(size))
        with tarfile.open(m / f"{stem}.tar", "w") as t: t.add(src, arcname=stem)


def listing(dl, *stems, bad=()):
    """hello "models" for these stems; files named in `bad` get a wrong checksum."""
    import hashlib
    out = []
    for f in sorted((Path(dl) / "models").iterdir()):
        stem = f.name.split(".")[0]
        if stem not in stems: continue
        sha = hashlib.sha256(f.read_bytes()).hexdigest() if f.name not in bad else "0" * 64
        name = f.name[:-5] if f.name.endswith(".gguf") else stem
        out.append(dict(name=name, path=f"models/{f.name}", sha256=sha, bytes=f.stat().st_size))
    return out


def sha16(dl, name):
    import hashlib
    return hashlib.sha256((Path(dl) / "models" / name).read_bytes()).hexdigest()[:16]


def planned(home):
    p = Path(home) / "logs" / "planned-servers.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []


def args_of(plan, name, flag):
    cmd = next(c for n, _, c in plan if n == name); return cmd[cmd.index(flag) + 1]


class at_home:
    """ND_HOME set to a folder for code run in this process."""
    def __init__(self, h): self.h = str(h)
    def __enter__(self): self.old = os.environ.get("ND_HOME"); os.environ["ND_HOME"] = self.h
    def __exit__(self, *a):
        if self.old is None: os.environ.pop("ND_HOME", None)
        else: os.environ["ND_HOME"] = self.old


@unittest.skipUnless((RESULTS / "run_log.jsonl").exists(), f"no prepared results in {RESULTS}")
class ModelFollowTests(unittest.TestCase):
    """The worker in --dry-run with ND_DRYRUN_BACKEND: models really downloaded, server commands only planned."""
    def setUp(self):
        self.dl = Path(tempfile.mkdtemp(prefix="ndw-dl-")); make_models(self.dl); self.runs = []; self.stubs = []
        self.v1 = listing(self.dl, "glm_ocr", "ft_glm_dun_v1", "ft_ovis_dun_v1")
        self.v2 = listing(self.dl, "glm_ocr", "ft_glm_dun_v2", "ft_ovis_dun_v2")

    def tearDown(self):
        for r in self.runs: r.close()
        for s in self.stubs: s.stop()

    def start(self, stretches, models, settings=None, backend="llamacpp", **kw):
        stub = ModelStub(stretches, dl_dir=self.dl, models=models, settings=settings).start(); self.stubs.append(stub)
        env = dict(ND_DRYRUN_BACKEND=backend, ND_MODEL_RETRY="0.2"); env.update(kw.pop("extra_env", {}))
        r = WorkerRun(stub, delay=0.2, hb=1, extra_env=env, **kw); self.runs.append(r)
        return stub, r

    def switch(self, stub, models, readers=V2):
        def go(): stub.models = models; stub.settings = {"pieces": 2, "stretch_tasks": 5, "dun_models": dict(readers)}
        return go

    def gguf_models(self, v):
        return {n: sha16(self.dl, n + ".gguf") for n in ("glm_ocr", "glm_ocr.mmproj", f"ft_glm_dun_v{v}", f"ft_glm_dun_v{v}.mmproj",
                                                          f"ft_ovis_dun_v{v}", f"ft_ovis_dun_v{v}.mmproj")}

    def test_fresh_worker_downloads_then_switches_between_stretches(self):
        stub, r = self.start([stretch(1, 331, 334), stretch(2, 335, 338)], self.v1)
        stub.on_submit[1] = self.switch(stub, self.v2)
        self.assertTrue(wait_for(lambda: len(stub.submits) == 2, 90), r.text())
        md = r.home / "models"
        # a fresh worker fetched exactly the llama.cpp files of v1 (no vLLM folders), checked and stamped
        first = [p for p in stub.downloads()][:6]
        self.assertEqual(sorted(first), sorted(f"/dl/models/{s}{e}" for s in ("glm_ocr", "ft_glm_dun_v1", "ft_ovis_dun_v1") for e in (".gguf", ".mmproj.gguf")))
        self.assertFalse([p for p in stub.downloads() if p.endswith(".tar")])
        # each stretch was done with the readers named when it started: summary and planned server commands
        self.assertEqual(stub.submits[0]["summary"]["models"], self.gguf_models(1))
        self.assertEqual(stub.submits[1]["summary"]["models"], self.gguf_models(2))
        p = planned(r.home); self.assertEqual(len(p), 2, r.text())
        self.assertEqual(args_of(p[0], "dun", "-m"), str(md / "ft_glm_dun_v1.gguf"))
        self.assertEqual(args_of(p[0], "dunb", "--mmproj"), str(md / "ft_ovis_dun_v1.mmproj.gguf"))
        self.assertEqual(args_of(p[1], "dun", "-m"), str(md / "ft_glm_dun_v2.gguf"))
        self.assertEqual(args_of(p[1], "dunb", "-m"), str(md / "ft_ovis_dun_v2.gguf"))
        self.assertEqual(args_of(p[1], "glm-ocr", "-m"), str(md / "glm_ocr.gguf"))
        for f in ("ft_glm_dun_v2.gguf", "ft_ovis_dun_v2.mmproj.gguf", "glm_ocr.gguf"):
            self.assertEqual((md / f).read_bytes(), (self.dl / "models" / f).read_bytes())
        # the old readers were deleted once the new ones ran; GLM-OCR stays
        self.assertFalse([f.name for f in md.iterdir() if "_v1" in f.name])
        self.assertTrue((md / "glm_ocr.gguf").exists() and (md / ".glm_ocr.gguf.sha256").exists())
        self.assertEqual(json.loads((md / ".readers.json").read_text()), {"dun_models": V2})
        t = r.text()
        self.assertIn("downloading 6 files", t); self.assertIn("Switching to the new readers (ft_glm_dun_v2 and ft_ovis_dun_v2)", t)
        self.assertIn("Now working with the readers ft_glm_dun_v2 and ft_ovis_dun_v2.", t); self.assertIn("Deleted the previous readers", t)
        self.assertLess(t.index("Now working with"), t.index("Got stretch 2"))
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_fresh_vllm_worker_unpacks_folders(self):
        stub, r = self.start([stretch(1, 331, 334)], self.v1, backend="vllm")
        self.assertTrue(wait_for(lambda: len(stub.submits) == 1, 60), r.text())
        md = r.home / "models"
        self.assertEqual(sorted(stub.downloads()), ["/dl/models/ft_glm_dun_v1.tar", "/dl/models/ft_ovis_dun_v1.tar"])
        for s in ("ft_glm_dun_v1", "ft_ovis_dun_v1"):
            self.assertEqual(json.loads((md / s / "config.json").read_text()), {"name": s})
        self.assertFalse(list(md.glob("*.gguf"))); self.assertFalse(list((r.home / "dl").glob("*.tar*")))
        p = planned(r.home)[0]
        self.assertEqual([c[:3] for _, _, c in p], [["vllm", "serve", "zai-org/GLM-OCR"], ["vllm", "serve", str(md / "ft_glm_dun_v1")],
                                                    ["vllm", "serve", str(md / "ft_ovis_dun_v1")]])
        self.assertEqual(stub.submits[0]["summary"]["models"], {s: sha16(self.dl, s + ".tar") for s in ("ft_glm_dun_v1", "ft_ovis_dun_v1")})
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_failed_download_keeps_old_readers_then_retries(self):
        stub, r = self.start([stretch(1, 331, 334), stretch(2, 335, 338), stretch(3, 339, 342)], self.v1)
        stub.on_submit[1] = self.switch(stub, listing(self.dl, "glm_ocr", "ft_glm_dun_v2", "ft_ovis_dun_v2", bad=("ft_ovis_dun_v2.gguf",)))
        stub.on_submit[2] = self.switch(stub, self.v2)
        self.assertTrue(wait_for(lambda: len(stub.submits) == 3, 120), r.text())
        ms = [s["summary"]["models"] for s in stub.submits]
        self.assertEqual(ms[0], self.gguf_models(1)); self.assertEqual(ms[1], self.gguf_models(1)); self.assertEqual(ms[2], self.gguf_models(2))
        t = r.text()
        self.assertIn("The download of ft_ovis_dun_v2.gguf is damaged", t)
        self.assertIn("Keeping the current readers (ft_glm_dun_v1 and ft_ovis_dun_v1) for now. Trying again in 0 s.", t)
        self.assertEqual(stub.downloads().count("/dl/models/ft_ovis_dun_v2.gguf"), 2)          # rejected, then fetched again
        self.assertEqual(stub.downloads().count("/dl/models/ft_glm_dun_v2.gguf"), 1)           # what was good is not fetched twice
        self.assertEqual([len(x) for x in planned(r.home)], [3, 3])
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_new_readers_that_do_not_start_fall_back(self):
        stub, r = self.start([stretch(1, 331, 334), stretch(2, 335, 338)], self.v1, extra_env={"ND_DRYRUN_START_FAIL": "ft_ovis_dun_v2"})
        stub.on_submit[1] = self.switch(stub, self.v2)
        self.assertTrue(wait_for(lambda: len(stub.submits) == 2, 90), r.text())
        self.assertEqual(stub.submits[1]["summary"]["models"], self.gguf_models(1))
        p = planned(r.home)[:3]; self.assertEqual([args_of(x, "dunb", "-m").split(os.sep)[-1] for x in p],
                                              ["ft_ovis_dun_v1.gguf", "ft_ovis_dun_v2.gguf", "ft_ovis_dun_v1.gguf"])
        self.assertIn("Going back to the previous readers (ft_glm_dun_v1 and ft_ovis_dun_v1)", r.text())
        self.assertTrue((r.home / "models" / "ft_ovis_dun_v1.gguf").exists())        # nothing deleted
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_restart_with_unavailable_new_readers_uses_previous(self):
        home = Path(tempfile.mkdtemp(prefix="ndw-home-")); md = home / "models"; md.mkdir()
        for e in self.v1:                                       # installed earlier, as the installer leaves them
            f = Path(e["path"]).name
            if f.endswith(".gguf"): (md / f).write_bytes((self.dl / e["path"]).read_bytes()); (md / f".{f}.sha256").write_text(e["sha256"])
        new = listing(self.dl, "ft_glm_dun_v2", "ft_ovis_dun_v2")
        (self.dl / "models" / "ft_glm_dun_v2.gguf").unlink()    # listed, but the server cannot hand it out
        stub, r = self.start([stretch(1, 331, 334)], self.v1 + new, {"dun_models": V2}, home=home)
        self.assertTrue(wait_for(lambda: len(stub.submits) == 1, 60), r.text())
        self.assertEqual(stub.submits[0]["summary"]["models"]["ft_glm_dun_v1"], sha16(self.dl, "ft_glm_dun_v1.gguf"))
        self.assertIn("The server does not have ft_glm_dun_v2.gguf.", r.text())
        self.assertIn("Working with the previous readers (ft_glm_dun_v1 and ft_ovis_dun_v1) for now.", r.text())
        self.assertFalse([p for p in stub.downloads() if "_v1" in p or "glm_ocr" in p])  # stamped files are not fetched again
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)

    def test_external_backend_only_logs(self):
        cfg = {"backend": "external", "external": {"urls": {}, "workers": 4, "gpu": "shared box"}}
        stub, r = self.start([stretch(1, 331, 334), stretch(2, 335, 338)], self.v1, backend="external", config=cfg)
        stub.on_submit[1] = self.switch(stub, self.v2)
        self.assertTrue(wait_for(lambda: len(stub.submits) == 2, 90), r.text())
        self.assertTrue(wait_for(lambda: stub.calls.count(("GET", "/api/hello")) >= 5, 30))
        t = r.text()
        self.assertEqual(t.count("The server now names other readers (ft_glm_dun_v2 and ft_ovis_dun_v2) than the model servers "
                                 "this worker uses (ft_glm_dun_v1 and ft_ovis_dun_v1)"), 1, t)
        self.assertEqual(stub.downloads(), []); self.assertEqual(planned(r.home), [])
        self.assertEqual(stub.submits[0]["summary"]["models"], stub.submits[1]["summary"]["models"])
        self.assertEqual(stub.submits[1]["summary"]["models"], {"ft_glm_dun_v1": sha16(self.dl, "ft_glm_dun_v1.gguf"),
                                                                "ft_ovis_dun_v1": sha16(self.dl, "ft_ovis_dun_v1.gguf")})
        r.p.send_signal(signal.SIGINT); self.assertEqual(r.wait(30), 0)


class ModelFileTests(unittest.TestCase):
    """Downloads, checksums and unpacking in this process, against the stub server."""
    def setUp(self):
        self.dl = Path(tempfile.mkdtemp(prefix="ndw-dl-")); make_models(self.dl, size=300000)
        self.home = Path(tempfile.mkdtemp(prefix="ndw-home-")); self.md = self.home / "models"
        self.stub = ModelStub([], dl_dir=self.dl).start(); self.api = nd_worker.Api({"server": self.stub.url, "token": TOKEN})
        self.ctx = at_home(self.home); self.ctx.__enter__()

    def tearDown(self): self.ctx.__exit__(); self.stub.stop()

    def items(self, backend="llamacpp", bad=()):
        sv = nd_worker.servers_for({"dun_models": V2})
        return nd_worker.model_items(sv, backend, listing(self.dl, "glm_ocr", "ft_glm_dun_v2", "ft_ovis_dun_v2", bad=bad), self.md)

    def test_model_items(self):
        it = self.items()
        self.assertEqual([i["base"] for i in it], [f"{s}{e}" for s in ("glm_ocr", "ft_glm_dun_v2", "ft_ovis_dun_v2") for e in (".gguf", ".mmproj.gguf")])
        self.assertTrue(all(i["path"] and len(i["sha256"]) == 64 and i["bytes"] == 300000 for i in it))
        self.assertEqual(it[3]["name"], "ft_glm_dun_v2.mmproj")
        v = self.items("vllm"); self.assertEqual([(i["base"], i["kind"], i["dest"]) for i in v],
                                                 [("ft_glm_dun_v2.tar", "folder", self.md / "ft_glm_dun_v2"), ("ft_ovis_dun_v2.tar", "folder", self.md / "ft_ovis_dun_v2")])
        un = nd_worker.model_items(nd_worker.SERVERS, "llamacpp", [], self.md)
        self.assertTrue(all(i["path"] is None for i in un)); self.assertFalse(nd_worker.item_ok(un[0]))
        self.md.mkdir(); (self.md / "glm_ocr.gguf").write_text("x"); self.assertTrue(nd_worker.item_ok(un[0]))    # unlisted but there
        with self.assertRaises(nd_worker.ModelError): nd_worker.fetch_model(self.api, un[1])

    def test_interrupted_download_resumes(self):
        it = self.items()[2]; src = (self.dl / "models" / "ft_glm_dun_v2.gguf").read_bytes(); self.md.mkdir()
        part = self.md / "ft_glm_dun_v2.gguf.part"; part.write_bytes(src[:40000])              # left by an earlier run
        staged = nd_worker.fetch_model(self.api, it)
        self.assertEqual(self.stub.ranges, [("/dl/models/ft_glm_dun_v2.gguf", "bytes=40000-")])
        self.assertEqual(staged.read_bytes(), src)
        staged.unlink(); self.stub.cut["/dl/models/ft_glm_dun_v2.gguf"] = 100000                 # the connection drops
        with self.assertRaises(nd_worker.ModelError) as e: nd_worker.fetch_model(self.api, it)
        self.assertIn("part already downloaded is kept", str(e.exception)); self.assertEqual(part.stat().st_size, 100000)
        nd_worker.place_model(it, nd_worker.fetch_model(self.api, it))
        self.assertEqual(self.stub.ranges[-1], ("/dl/models/ft_glm_dun_v2.gguf", "bytes=100000-"))
        self.assertEqual((self.md / "ft_glm_dun_v2.gguf").read_bytes(), src); self.assertFalse(part.exists())
        self.assertTrue(nd_worker.item_ok(it)); self.assertEqual((self.md / ".ft_glm_dun_v2.gguf.sha256").read_text(), it["sha256"])

    def test_wrong_checksum_rejected_then_retried(self):
        bad = self.items(bad=("ft_ovis_dun_v2.gguf",))[4]
        with self.assertRaises(nd_worker.ModelError) as e: nd_worker.fetch_model(self.api, bad)
        self.assertIn("damaged", str(e.exception)); self.assertFalse((self.md / "ft_ovis_dun_v2.gguf.part").exists())
        self.assertFalse((self.md / "ft_ovis_dun_v2.gguf").exists())
        good = self.items()[4]; nd_worker.place_model(good, nd_worker.fetch_model(self.api, good)); self.assertTrue(nd_worker.item_ok(good))
        # a file in place whose content no longer matches (same name, changed on the server) counts as missing
        (self.md / "ft_ovis_dun_v2.gguf").write_bytes(b"y" * 300000); (self.md / ".ft_ovis_dun_v2.gguf.sha256").unlink()
        self.assertFalse(nd_worker.item_ok(good))

    def test_folder_download_and_unpack(self):
        it = self.items("vllm")[0]; nd_worker.place_model(it, nd_worker.fetch_model(self.api, it))
        self.assertEqual(json.loads((self.md / "ft_glm_dun_v2" / "config.json").read_text()), {"name": "ft_glm_dun_v2"})
        self.assertTrue(nd_worker.item_ok(it)); self.assertFalse(list((self.home / "dl").iterdir()))

    def test_unsafe_tar_entries_refused(self):
        out = Path(tempfile.mkdtemp()); dest = out / "models" / "m"; dest.parent.mkdir()
        def tar(name, add):
            p = out / name
            with tarfile.open(p, "w") as t: add(t)
            return p
        def f(t, name, data=b"x"):
            ti = tarfile.TarInfo(name); ti.size = len(data); t.addfile(ti, io.BytesIO(data))
        def link(kind, target):
            def add(t):
                f(t, "m/config.json", b"{}"); ti = tarfile.TarInfo("m/w"); ti.type = kind; ti.linkname = target; t.addfile(ti)
            return add
        bad = {"abs.tar": lambda t: (f(t, "m/config.json", b"{}"), f(t, "/tmp/ndw-evil")),
               "dotdot.tar": lambda t: (f(t, "m/config.json", b"{}"), f(t, "m/../../evil")),
               "sym.tar": link(tarfile.SYMTYPE, "/etc/passwd"), "hard.tar": link(tarfile.LNKTYPE, "m/config.json"),
               "drive.tar": lambda t: f(t, "C:/evil")}
        for name, add in bad.items():
            with self.assertRaises(nd_worker.ModelError, msg=name) as e: nd_worker.extract_folder(tar(name, add), dest)
            self.assertIn("was not unpacked", str(e.exception))
            self.assertFalse(dest.exists()); self.assertFalse((out / "evil").exists()); self.assertEqual(sorted(p.name for p in dest.parent.iterdir()), [])
        self.assertFalse(Path("/tmp/ndw-evil").exists())
        nd_worker.extract_folder(tar("flat.tar", lambda t: (f(t, "config.json", b"{}"), f(t, "w.bin"))), dest)   # files at the top
        self.assertEqual(sorted(p.name for p in dest.iterdir()), ["config.json", "w.bin"])
        with self.assertRaises(nd_worker.ModelError): nd_worker.extract_folder(tar("empty.tar", lambda t: f(t, "x/readme")), dest)
        self.assertTrue((dest / "config.json").exists())                                          # the folder in place is kept

    def test_remove_readers_never_glm_ocr(self):
        self.md.mkdir()
        for n in ("glm_ocr.gguf", "glm_ocr.mmproj.gguf", "ft_glm_dun_v1.gguf", ".ft_glm_dun_v1.gguf.sha256", "ft_glm_dun_v1.mmproj.gguf.part", "ft_glm_dun_v10.gguf"):
            (self.md / n).write_text("x")
        (self.md / "ft_glm_dun_v1").mkdir(); (self.md / "ft_glm_dun_v1" / "config.json").write_text("{}")
        nd_worker.remove_readers(self.md, ["glm_ocr", "zai-org/GLM-OCR", "ft_glm_dun_v1", ""])
        self.assertEqual(sorted(p.name for p in self.md.iterdir()), ["ft_glm_dun_v10.gguf", "glm_ocr.gguf", "glm_ocr.mmproj.gguf"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
