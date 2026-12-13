#!/usr/bin/env python3
"""nd-worker: volunteer worker for the distributed Dun Reference Book transcription (see nd/SPEC.md).

Usage: nd-worker run [--dry-run] | status | stop | update | version

run     checks the graphics card, starts three local model servers, then asks the server for work, runs
        scripts/smallmodel/dun_run.py on it, sends the rows back, and repeats until stopped (Ctrl-C or `nd-worker stop`).
status  says whether the worker is running and what it is doing.
stop    asks a running worker to finish cleanly.
update  fetches the current worker archive from the server.

Settings: <ND_HOME>/config.json (ND_HOME defaults to ~/.nd-worker):
  server, token                      ND_SERVER and ND_TOKEN override them
  backend                            "llamacpp" (default) or "vllm" (opt-in, NVIDIA cards of 16 GB or more; much faster)
  vllm_extra_args, llamacpp_extra_args                 extra flags for every model server (lists)
  vllm_extra_args_by_server, llamacpp_extra_args_by_server   {"glm-ocr"|"dun"|"dunb": [flags]}
  vram_gb, gpu_name                  llamacpp: card size in GB when it cannot be measured (default 12), name to report
  slots                              llamacpp: requests at a time per reader, overriding the choice by free card memory
  models_dir                         default <ND_HOME>/models
  keep_old_models                    true: keep the files of readers the server no longer names (default: delete them)
Runs on Linux and Windows. Standard library only.

Reader models follow the server: before the model servers start, and again between stretches, the worker asks the
server which readers it names (hello settings "dun_models", files in hello "models"), downloads what is missing (resumable,
checksum checked) and restarts the model servers on the new readers. If that fails it keeps the readers it has and tries
again later (ND_MODEL_RETRY seconds at first, default 600, doubling up to ND_MODEL_RETRY_MAX, default 3 hours).

--dry-run (testing without a GPU): no GPU check, no model servers; instead of dun_run.py the finished task folders in
ND_DRYRUN_RESULTS are copied, one task every ND_DRYRUN_DELAY seconds (default 1). ND_DRYRUN_BACKEND=llamacpp|vllm|external
also brings the models up to date for that backend and writes the server commands to logs/planned-servers.jsonl instead
of running them. Testing knobs: ND_HEARTBEAT_SECONDS (default 60), ND_FAIL_PAUSE (seconds after a failed stretch, default
120), ND_RETRY_MAX (longest wait between network retries, default 300)."""
import argparse, csv, hashlib, http.client, io, json, os, re, secrets, shutil, signal, socket, subprocess, sys, tarfile, time, uuid
import urllib.error, urllib.parse, urllib.request
from pathlib import Path

APP = Path(__file__).resolve().parent
try: VERSION = (APP / "VERSION").read_text().strip()
except OSError: VERSION = "0.0.0"
WIN = os.name == "nt"
DEFAULT_SERVER = "https://nd.tteles.dev"
VLLM_MIN_MIB = 15000                     # vLLM needs about 5 GB a server: three fit in 16 GB, not in 12 GB
MAX_RESULTS_BYTES = 50 * 1024 * 1024
TASK_FILES = ("rows.csv", "review.csv", "check_report.txt", "carry.json")
TRACE_FILE = "trace.json.gz"            # both readers' text, confidences and strip boxes; sent with the results when present
# rows.csv header written by scripts/dun/build_rows.py (used only when a task produced an empty rows.csv: no firm lines)
ROWS_HEADER = ("edition_date,loc_id,image,side,column,segment,line,state,town,county,town_population_if_given,banking_note,"
               "margin_trade_symbol,firm_name,line_of_trade,capital_rating_code,credit_rating_code,divided_liability_d,"
               "worth_low_usd,worth_high_usd,credit_grade,notes,check_flag,key_id")
# vLLM: (smallest card in MiB, label, memory shares for glm-ocr / dun / dunb, requests in flight, extra flags)
# Measured with vLLM 0.35 on 2026-12-10: RTX 4090 with the first profile, 30-55 s a task; RTX 5060 Ti 16 GB with the
# second, 1 min 35-45 s a task (three servers, 13-15 GB used). The 16 GB profile halves the context and keeps the cache
# at 8 bits (the longest request is about 3,200 tokens); fp8 needs the Triton attention backend, as on the GB10.
# --max-num-seqs: the default 256 asks OvisOCR3 for more state blocks than a small share holds.
# --mm-encoder-attn-backend TORCH_SDPA: vLLM's own compiled attention for the image encoder stops with "the provided PTX
# was compiled with an unsupported toolchain" on some drivers (seen 2026-12-10, RTX 5060 Ti, driver 590.48). PyTorch's
# built-in attention runs everywhere; on one task read both ways 99.8% of the rows came out the same.
# --limit-mm-per-prompt video 0: the workers send images only. Without it GLM-OCR and the dun reader size their image
# encoder with a dummy video at start, which took 30-40 s each and 7-8 GB of host memory each (two servers doing it at
# once ran out of a rented container's 21 GB, 2026-12-10).
VLLM_COMMON = ["--max-num-seqs", "64", "--mm-encoder-attn-backend", "TORCH_SDPA", "--limit-mm-per-prompt", '{"video": 0}']
VLLM_PROFILES = [(22000, "24 GB or more", (0.24, 0.30, 0.30), 64, []),
                 (VLLM_MIN_MIB, "16 GB", (0.31, 0.31, 0.31), 64,
                  ["--max-model-len", "4096", "--kv-cache-dtype", "fp8", "--attention-backend", "TRITON_ATTN"])]
# Starting the three vLLM servers at the same time (about three times faster than one after another). With memory
# shares alone that is not safe: each server sizes its cache from the drop in the card's free memory while it loads, so
# it would count the other servers' memory as its own (vLLM 0.35, extensible_kv_cache.measure_kv_cache_bytes). So the
# servers that start together get a fixed cache size each (--kv-cache-memory-bytes, which skips that measurement): the
# sizes vLLM itself reported as equal to its share ("Replace gpu_memory_utilization config with --kv-cache-memory=...")
# on an RTX 5060 Ti 16 GB, 2026-12-10, readers ft_*_dun_v3. Profiles without sizes start one after another as before.
VLLM_KV_BYTES = {"16 GB": (1744403682, 1759083746, 1536243426)}
# served name, port, vLLM model (released id, or folder under models_dir), llama.cpp file stem under models_dir
SERVERS = [("glm-ocr", 8101, "zai-org/GLM-OCR", "glm_ocr"),
           ("dun", 8104, "ft_glm_dun_v1", "ft_glm_dun_v1"),
           ("dunb", 8105, "ft_ovis_dun_v1", "ft_ovis_dun_v1")]
# llama.cpp memory plan, per server: (slots or None for "N", tokens per slot, extra flags). N comes from free card memory.
# dun keeps its cache at 8 bits (same accuracy on the held-out tasks, half the cache memory). Measured on a 12 GB RTX 3060:
# 8 slots x 6144 for dun and dunb without cache flags took 9.6 GB in all.
# Flash attention is forced on for all three: without it the image encoder took 10 to 23 s a crop on a Radeon (Vulkan).
LLAMA_PLAN = {"glm-ocr": (4, 4096, ["-fa", "on"]),
              "dun": (None, 6144, ["-fa", "on", "-ctk", "q8_0", "-ctv", "q8_0"]),
              "dunb": (None, 6144, ["-fa", "on"])}
# (usable GB below which, slots)
LLAMA_SLOTS = [(7, 2), (10, 4), (14, 6)]
LLAMA_SLOTS_MAX = 8
WIN_GUESS_MARGIN_GB = 3                  # config vram_gb minus this, when free memory cannot be measured
SHARED_WARN_BYTES = 1 << 30
SHARED_WARNING = ("Warning: the graphics card is out of its own memory, so this will be very slow; close other programs that "
                  "use the card or set a smaller \"slots\" in config.json.")


def envf(name, default):
    try: return float(os.environ.get(name, default))
    except ValueError: return float(default)


def home(): return Path(os.environ.get("ND_HOME") or Path.home() / ".nd-worker")
def launcher(): return str(home() / ("nd-worker.cmd" if WIN else "nd-worker"))


# ---------------------------------------------------------------------------------------------------------- output
def say(msg):
    line = f"[{time.strftime('%H:%M:%S')}] {msg}"
    try: print(line, flush=True)
    except UnicodeEncodeError: print(line.encode("ascii", "replace").decode(), flush=True)
    try:
        (home() / "logs").mkdir(parents=True, exist_ok=True)
        with open(home() / "logs" / "worker.log", "a", encoding="utf-8") as f: f.write(time.strftime("%Y-%m-%d ") + line + "\n")
    except OSError: pass


class Fatal(Exception): pass             # stop the worker with a message for the volunteer
class Stopped(Exception): pass           # the volunteer asked to stop
class ModelError(Exception): pass        # the reader models could not be brought up to date (tried again later)


# ---------------------------------------------------------------------------------------------------------- processes
class Stop:
    flag = False
    children = []                        # Popen objects started in their own process group


def stop_file(): return home() / "stop.request"


def stopping():
    """True once a stop was asked for: Ctrl-C / SIGTERM, or `nd-worker stop` (which leaves a stop file; that works on
    Windows too, where one process cannot send another a catchable signal)."""
    if not Stop.flag and stop_file().exists():
        Stop.flag = True; say("Stop requested: finishing cleanly, this takes a few seconds.")
    return Stop.flag


def popen(cmd, log_path, cwd, env=None):
    """Start cmd in its own process group (so Ctrl-C in the terminal reaches only the worker), output to log_path."""
    kw = dict(stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, cwd=str(cwd), env=env)
    if WIN: kw["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else: kw["start_new_session"] = True
    with open(log_path, "ab") as lf:
        lf.write(("\n==== " + time.strftime("%Y-%m-%d %H:%M:%S") + " " + " ".join(cmd) + "\n").encode("utf-8", "replace"))
        lf.flush()
        p = subprocess.Popen(cmd, stdout=lf, **kw)
    Stop.children.append(p)
    return p


def _signal_tree(p, hard):
    if WIN:
        if hard: subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
        else:
            try: p.send_signal(signal.CTRL_BREAK_EVENT)
            except (OSError, ValueError): pass
    else:
        try: os.killpg(p.pid, signal.SIGKILL if hard else signal.SIGTERM)
        except (ProcessLookupError, PermissionError, OSError): pass


def kill_tree(p, grace=20):
    """Stop a child started by popen() and everything it started: politely, then by force after `grace` seconds."""
    if p is None: return
    if p.poll() is None:
        if grace > 0:
            _signal_tree(p, hard=False)
            try: p.wait(grace)
            except subprocess.TimeoutExpired: pass
        if p.poll() is None:
            _signal_tree(p, hard=True)
            try: p.wait(10)
            except subprocess.TimeoutExpired: pass
    elif not WIN:
        _signal_tree(p, hard=True)              # the leader is gone; make sure nothing of its group is left
    if p in Stop.children: Stop.children.remove(p)


def on_signal(sig, frame):
    if Stop.flag:
        print("\nStopping at once.", flush=True)
        for p in list(Stop.children):
            try: _signal_tree(p, hard=True)
            except Exception: pass
        try: (home() / "nd-worker.pid").unlink()
        except OSError: pass
        os._exit(1)
    Stop.flag = True
    print("", flush=True)
    say("Stopping: finishing cleanly, this takes a few seconds (press Ctrl-C again to quit at once).")


def nap(seconds):
    """Sleep, but wake up at once when a stop was asked for."""
    end = time.time() + seconds
    while time.time() < end:
        if stopping(): raise Stopped()
        time.sleep(min(0.5, max(0, end - time.time())))


def pid_alive(pid):
    if not pid or pid <= 0: return False
    if WIN:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)              # PROCESS_QUERY_LIMITED_INFORMATION
        if not h: return False
        code = ctypes.c_ulong(); ok = k.GetExitCodeProcess(h, ctypes.byref(code)); k.CloseHandle(h)
        return bool(ok) and code.value == 259              # STILL_ACTIVE
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    except PermissionError: return True
    try: return b"nd_worker" in Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError: return True


def read_pid():
    try: pid = int((home() / "nd-worker.pid").read_text().split()[0])
    except (OSError, ValueError, IndexError): return None
    return pid if pid_alive(pid) else None


# ---------------------------------------------------------------------------------------------------------- config
def load_config():
    cfg = {"server": DEFAULT_SERVER, "token": "", "vllm_extra_args": [], "llamacpp_extra_args": []}
    p = home() / "config.json"
    if p.exists():
        try: cfg.update(json.loads(p.read_text(encoding="utf-8-sig")))
        except (OSError, ValueError) as e: raise Fatal(f"Could not read {p}: {e}")
    if os.environ.get("ND_SERVER"): cfg["server"] = os.environ["ND_SERVER"]
    if os.environ.get("ND_TOKEN"): cfg["token"] = os.environ["ND_TOKEN"]
    cfg["server"] = cfg["server"].rstrip("/")
    return cfg


def vkey(v): return tuple(int(x) for x in re.findall(r"\d+", v or "0")[:3])


def choose_backend(cfg):
    """llama.cpp unless config.json says "vllm"."""
    b = str(cfg.get("backend") or "llamacpp").strip().lower()
    if b in ("vllm", "llamacpp", "external"): return b
    raise Fatal(f"Unknown backend {b!r} in config.json; use \"llamacpp\" or \"vllm\".")


def read_json(p, default):
    try: return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError): return default


def write_json(p, obj):
    p = Path(p); tmp = p.with_name(p.name + ".tmp"); tmp.write_text(json.dumps(obj, indent=1), encoding="utf-8"); os.replace(tmp, p)


# ---------------------------------------------------------------------------------------------------------- HTTP
class NetError(Exception): pass          # try again later
class Rejected(Exception):               # the server answered 4xx
    def __init__(self, status, body): super().__init__(f"HTTP {status}: {body[:300]}"); self.status = status; self.body = body


class Api:
    def __init__(self, cfg): self.base = cfg["server"]; self.token = cfg["token"]

    def raw(self, method, path, data=None, headers=None, timeout=60):
        h = {"Authorization": "Bearer " + self.token, "User-Agent": f"nd-worker/{VERSION}"}
        h.update(headers or {})
        req = urllib.request.Request(self.base + path, data=data, headers=h, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r: return r.read()
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", "replace") if e.fp else ""
            if e.code in (401, 403):
                raise Fatal("The server did not accept this worker's token. Check the token in "
                            f"{home() / 'config.json'} (or run the install command again with the token you were given).")
            if 400 <= e.code < 500: raise Rejected(e.code, body)
            raise NetError(f"server error {e.code}")
        except (urllib.error.URLError, OSError, ValueError) as e:   # timeouts, refused connections, DNS, broken replies
            raise NetError(str(getattr(e, "reason", e)) or e.__class__.__name__)

    def json(self, method, path, body=None, timeout=60):
        data = json.dumps(body).encode() if body is not None else None
        out = self.raw(method, path, data, {"Content-Type": "application/json"} if data is not None else None, timeout)
        try: return json.loads(out or b"{}")
        except ValueError: raise NetError("the server's answer was not readable")

    def download(self, path, part, start=0, size=0, every=15):
        """GET path into the file `part`, from byte `start` on (HTTP Range; a server that ignores the range sends it all
        again). Shows progress every `every` seconds. Raises ModelError (the part is kept), Fatal (token) or Stopped."""
        name = Path(path).name
        h = {"Authorization": "Bearer " + self.token, "User-Agent": f"nd-worker/{VERSION}"}
        if start: h["Range"] = f"bytes={start}-"
        req = urllib.request.Request(self.base + urllib.parse.quote(path), headers=h)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                if start and r.status != 206: start = 0
                got, last = start, time.time()
                with open(part, "ab" if start else "wb") as f:
                    while True:
                        b = r.read(1 << 20)
                        if not b: break
                        f.write(b); got += len(b)
                        if time.time() - last >= every:
                            last = time.time()
                            say(f"  {name}: {got / 1e9:.1f} of {size / 1e9:.1f} GB ({100 * got // size}%)" if size else f"  {name}: {got / 1e9:.1f} GB")
                        if stopping(): raise Stopped()
        except urllib.error.HTTPError as e:
            if e.code in (401, 403): raise Fatal("The server did not accept this worker's token. Check the token in "
                                                 f"{home() / 'config.json'} (or run the install command again with the token you were given).")
            if e.code == 416: Path(part).unlink(missing_ok=True); raise ModelError(f"The download of {name} did not fit the part already downloaded; it starts again next time.")
            if e.code == 404: raise ModelError(f"The server does not have {name}.")
            raise ModelError(f"The download of {name} stopped (server error {e.code}); the part already downloaded is kept.")
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as e:   # network, cut off, disk full
            raise ModelError(f"The download of {name} stopped ({getattr(e, 'reason', e)}); the part already downloaded is kept.")
        if size and Path(part).stat().st_size < size:
            raise ModelError(f"The download of {name} ended early; the part already downloaded is kept.")

    def retry(self, what, fn, interruptible=True, max_tries=None):
        """fn() with retries on network trouble, waiting longer each time (capped at ND_RETRY_MAX seconds)."""
        wait, cap, n = 5.0, envf("ND_RETRY_MAX", 300), 0
        while True:
            try: return fn()
            except NetError as e:
                n += 1
                if max_tries and n >= max_tries: raise
                say(f"Could not reach the server while {what} ({e}). Trying again in {int(wait)} s.")
                if interruptible: nap(wait)
                else: time.sleep(wait)
                wait = min(cap, wait * 2)


def multipart(fields, files):
    """fields: {name: JSON text}; files: {name: (filename, bytes, content type)} -> (body, content type header)."""
    b = uuid.uuid4().hex; out = io.BytesIO()
    for k, v in fields.items():
        out.write(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\nContent-Type: application/json\r\n\r\n'.encode())
        out.write(v.encode() + b"\r\n")
    for k, (fn, data, ct) in files.items():
        out.write(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\nContent-Type: {ct}\r\n\r\n'.encode())
        out.write(data + b"\r\n")
    out.write(f"--{b}--\r\n".encode())
    return out.getvalue(), f"multipart/form-data; boundary={b}"


# ---------------------------------------------------------------------------------------------------------- state for `status`
class State:
    def __init__(self, gpu, backend):
        self.path = home() / "state.json"; self.stats_path = home() / "stats.json"
        self.stats = read_json(self.stats_path, {"stretches": 0, "tasks": 0, "rows": 0})
        self.s = dict(pid=os.getpid(), version=VERSION, started=time.strftime("%Y-%m-%d %H:%M:%S"), gpu=gpu, backend=backend,
                      activity="starting", session=dict(stretches=0, tasks=0, rows=0), server_pids=[])
        self.save()

    def set(self, **kw): self.s.update(kw); self.save()

    def save(self):
        self.s["updated"] = time.strftime("%Y-%m-%d %H:%M:%S"); self.s["totals"] = self.stats
        try: write_json(self.path, self.s)
        except OSError: pass

    def add(self, tasks, rows):
        for d in (self.stats, self.s["session"]):
            d["stretches"] += 1; d["tasks"] += tasks; d["rows"] += rows
        try: write_json(self.stats_path, self.stats)
        except OSError: pass
        self.save()


# ---------------------------------------------------------------------------------------------------------- GPU and model servers
def gpu_info():
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        raise Fatal("No NVIDIA driver found (the command nvidia-smi is missing). The vLLM backend needs an NVIDIA graphics card "
                    "with 16 GB or more and its driver installed.")
    except subprocess.TimeoutExpired:
        raise Fatal("nvidia-smi did not answer. Check that the NVIDIA driver works (run nvidia-smi yourself).")
    line = next((l for l in r.stdout.splitlines() if l.strip()), "")
    if r.returncode or "," not in line:
        raise Fatal("nvidia-smi could not read the graphics card: " + (r.stderr or r.stdout).strip()[:300])
    name, mem = line.rsplit(",", 1)
    try: mib = int(float(mem.strip()))
    except ValueError: raise Fatal(f"Could not read the card's memory size from nvidia-smi: {line!r}")
    return name.strip(), mib


def servers_for(settings):
    """SERVERS, with the two reader models replaced by the ones the coordinator names in its settings
    ("dun_models": {"dun": "ft_glm_dun_v2", "dunb": "ft_ovis_dun_v2"}): a new model version for everyone, e.g. after
    fine-tuning on a further edition (nd/EDITIONS.md). The worker downloads the files itself (Worker.update_readers)."""
    m = (settings or {}).get("dun_models") or {}
    return [(n, p, str(m[n]) if n in m and n != "glm-ocr" else model, str(m[n]) if n in m and n != "glm-ocr" else stem)
            for n, p, model, stem in SERVERS]


def vllm_profile(mib):
    for lo, label, shares, workers, flags in VLLM_PROFILES:
        if mib >= lo: return label, shares, workers, flags
    return None


def vllm_kv(cfg, mib):
    """Fixed cache sizes (bytes per server) that let the three vLLM servers start together on a card of `mib` MiB, or
    None (start them one after another). config.json "vllm_start_together": false turns it off."""
    if cfg.get("vllm_start_together", True) is False: return None
    p = vllm_profile(mib)
    return VLLM_KV_BYTES.get(p[0]) if p else None


def vllm_plan(cfg, mib, models_dir, exe, api_key=None, servers=None, kv=None):
    """(label, requests in flight, [(name, port, command)]) for three vLLM servers on a card of `mib` MiB.
    kv (from vllm_kv): a fixed cache size per server, for starting them together."""
    label, shares, workers, flags = vllm_profile(mib)
    extra = VLLM_COMMON + flags + [str(x) for x in cfg.get("vllm_extra_args") or []]; per = cfg.get("vllm_extra_args_by_server") or {}
    plan = []
    for i, ((name, port, model, _), share) in enumerate(zip(servers or SERVERS, shares)):
        extra_kv = ["--kv-cache-memory-bytes", str(int(kv[i]))] if kv else []
        if "/" not in model:
            p = Path(models_dir) / model
            if not (p / "config.json").exists():
                raise Fatal(f"The model folder {p} is missing or incomplete. Run the install command again.")
            model = str(p)
        plan.append((name, port, [exe, "serve", model, "--served-model-name", name, "--host", "127.0.0.1", "--port", str(port),
                                  "--max-model-len", "8192", "--gpu-memory-utilization", f"{share:.2f}"] + extra_kv
                     + (["--api-key", api_key] if api_key else []) + extra + [str(x) for x in per.get(name, [])]))
    return label, workers, plan


def llamacpp_slots(free_gb):
    for below, n in LLAMA_SLOTS:
        if free_gb < below: return n
    return LLAMA_SLOTS_MAX


def nvidia_memory():
    """(card name, total MiB, free MiB) of the first NVIDIA card, or None."""
    if not shutil.which("nvidia-smi"): return None
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=60)
        name, tot, free = next(l for l in r.stdout.splitlines() if l.strip()).rsplit(",", 2)
        return name.strip(), int(float(tot)), int(float(free))
    except Exception: return None


WIN_MEM_PS = r"""
$ErrorActionPreference = 'Stop'
$size = 0; $name = ''
Get-ItemProperty 'HKLM:\SYSTEM\ControlSet001\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue |
  ForEach-Object {
    $v = $_.'HardwareInformation.qwMemorySize'
    if ($v -is [byte[]]) { $v = [BitConverter]::ToInt64($v, 0) }
    if ($v -and [int64]$v -gt $size) { $size = [int64]$v; $name = $_.DriverDesc }
  }
$ded = $null; $sh = $null
try { $ded = ((Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage').CounterSamples | Measure-Object CookedValue -Sum).Sum } catch { }
try { $sh = ((Get-Counter '\GPU Adapter Memory(*)\Shared Usage').CounterSamples | Measure-Object CookedValue -Sum).Sum } catch { }
@{ size = $size; name = $name; dedicated = $ded; shared = $sh } | ConvertTo-Json -Compress
"""


def windows_memory():
    """{"size", "name", "dedicated", "shared"} in bytes from the registry and the GPU performance counters, or None.
    (The counter names are English; on other Windows languages the usage parts come back empty.)"""
    if not WIN: return None
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", WIN_MEM_PS],
                           capture_output=True, text=True, timeout=90)
        return json.loads(r.stdout.strip().splitlines()[-1])
    except Exception: return None


def usable_memory(cfg, nvidia=nvidia_memory, windows=windows_memory, win=None):
    """(usable GB, card size GB or None, card name or None, how it was found): free card memory measured by nvidia-smi;
    on Windows otherwise the registry size minus the dedicated usage counter; else config vram_gb (default 12) minus 3."""
    win = WIN if win is None else win
    nv = nvidia() if nvidia else None
    if nv: return round(nv[2] / 1024, 1), round(nv[1] / 1024, 1), nv[0], "measured by nvidia-smi"
    if win and windows:
        m = windows() or {}
        size, used = m.get("size") or 0, m.get("dedicated")
        if size and used is not None:
            return round(max(0, size - used) / 2**30, 1), round(size / 2**30, 1), m.get("name") or None, "measured by Windows"
        if size and not cfg.get("vram_gb"):
            gb = size / 2**30
            return round(max(0.0, gb - WIN_GUESS_MARGIN_GB), 1), round(gb, 1), m.get("name") or None, "a guess: card size minus 3 GB"
    gb = float(cfg.get("vram_gb") or 12)
    return round(max(0.0, gb - WIN_GUESS_MARGIN_GB), 1), gb, None, "a guess: card size from config.json minus 3 GB"


class SharedWatch:
    """Windows: warns once when the GPU's shared (system) memory use has grown by more than 1 GB since the baseline,
    i.e. the model servers no longer fit in the card's own memory."""
    def __init__(self, probe=None):
        self.probe = probe if probe is not None else ((lambda: (windows_memory() or {}).get("shared")) if WIN else None)
        self.base = None; self.warned = False
        if self.probe:
            try: self.base = self.probe()
            except Exception: self.base = None

    def check(self):
        if self.warned or self.base is None or not self.probe: return False
        try: now = self.probe()
        except Exception: return False
        if now is not None and now - self.base > SHARED_WARN_BYTES:
            self.warned = True; say(SHARED_WARNING); return True
        return False


def llama_dirs(exe, root=None):
    """Folders llama-server loads shared libraries from: its own folder first, then every other folder under the llama
    folder that holds .so files (the CUDA runtime archive unpacks beside the main one, e.g.
    llama/cudart-llama-b13070-bin-ubuntu-cuda-12.8-x64/ with libcudart.so.12)."""
    exe = Path(exe); root = Path(root) if root else home() / "llama"
    try: exe.relative_to(root)
    except ValueError: root = exe.parent
    out = [str(exe.parent)]
    if root.is_dir():
        for d in sorted({f.parent for f in root.rglob("*.so*") if f.is_file() and re.search(r"\.so(\.\d+)*$", f.name)}):
            if str(d) not in out: out.append(str(d))
    return out


THREAD_VARS = ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS", "RAYON_NUM_THREADS")


def cpu_threads():
    """Threads a model server may use on the processor. The card does the work; on rented many-core machines the
    default (one thread per core, in every server) ran into the host's limit on processes: a 128-core host with a limit
    of 1,536 killed the third vLLM server while it compiled a kernel (2026-12-10)."""
    return max(2, min(8, os.cpu_count() or 4))


def server_env(base=None):
    """Environment for a model server: the caller's, with the thread counts capped unless already set."""
    e = dict(os.environ if base is None else base)
    for k in THREAD_VARS: e.setdefault(k, str(cpu_threads()))
    e.setdefault("TOKENIZERS_PARALLELISM", "false")
    return e


def llama_env(exe, base=None, root=None):
    """Environment for llama-server: on Linux the folders of llama_dirs() go first on LD_LIBRARY_PATH."""
    e = dict(os.environ if base is None else base)
    if not WIN:
        old = e.get("LD_LIBRARY_PATH")
        e["LD_LIBRARY_PATH"] = os.pathsep.join(llama_dirs(exe, root) + ([old] if old else []))
    return e


def llamacpp_plan(cfg, slots, models_dir, exe, api_key=None, servers=None):
    """[(name, port, command)] for three llama-server processes, dun and dunb with `slots` slots each (LLAMA_PLAN)."""
    extra = [str(x) for x in cfg.get("llamacpp_extra_args") or []]; per = cfg.get("llamacpp_extra_args_by_server") or {}
    plan = []
    for name, port, _, stem in servers or SERVERS:
        m, mm = Path(models_dir) / f"{stem}.gguf", Path(models_dir) / f"{stem}.mmproj.gguf"
        for f in (m, mm):
            if not f.exists(): raise Fatal(f"The model file {f} is missing. Run the install command again.")
        n, per_slot, flags = LLAMA_PLAN[name]; n = n or slots
        plan.append((name, port, [exe, "-m", str(m), "--mmproj", str(mm), "--host", "127.0.0.1", "--port", str(port),
                                  "--alias", name, "-c", str(n * per_slot), "-ngl", "99", "-np", str(n), "--no-webui", "--cache-ram", "0",
                                  "-t", str(cpu_threads())]
                     + flags + (["--api-key", api_key] if api_key else []) + extra + [str(x) for x in per.get(name, [])]))
    return plan


def find_llama_server(h=None, win=None):
    """llama-server(.exe) anywhere under <ND_HOME>/llama (release archives put it in a sub-folder such as
    llama-b13070/ or build/bin/); the shallowest one wins."""
    d = Path(h or home()) / "llama"; win = WIN if win is None else win
    if not d.is_dir(): return None
    name = "llama-server.exe" if win else "llama-server"
    hits = sorted((p for p in d.rglob(name) if p.is_file()), key=lambda p: (len(p.relative_to(d).parts), str(p)))
    return str(hits[0]) if hits else None


def port_in_use(port):
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


def log_tail(path, n=25):
    try: return "\n".join(Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[-n:])
    except OSError: return "(no log)"


class ModelServers:
    """plan: [(name, port, command)], started one after another, each when the one before is ready (each measures the
    free card memory when it starts). With `alone` (vLLM, see VLLM_KV_BYTES) `plan` starts all servers at the same time
    instead, and `alone` is the same servers started one after another: used when the card has less than need_mib MiB
    free, or when starting them together fails."""
    def __init__(self, plan, state, env=None, api_key=None, alone=None, need_mib=0, free_mib=None):
        self.plan, self.state, self.env, self.api_key = plan, state, env, api_key; self.procs = []   # (name, port, Popen, log)
        self.alone, self.need_mib = alone, need_mib
        self.free_mib = free_mib or (lambda: (nvidia_memory() or (None, 0, 0))[2])

    def again(self):
        """A fresh, not yet started copy (to start the same servers again)."""
        return ModelServers(self.plan, self.state, self.env, self.api_key, self.alone, self.need_mib, self.free_mib)

    def start(self):
        if self.alone is not None:
            free = self.free_mib()
            if free >= self.need_mib:
                try: return self.launch(self.plan, together=True)
                except Fatal as e:
                    self.stop(); nap(5)                    # let the card release their memory
                    why = str(e).splitlines()[0].split(" Last lines of ")[0].rstrip(". ")
                    say(f"Starting the model servers together failed: {why} (see its log in {home() / 'logs'}). Starting "
                        "them one after another instead.")
            else:
                say(f"The card has {free / 1024:.1f} GB free, {self.need_mib / 1024:.1f} GB are needed to start the model "
                    "servers together: starting them one after another.")
            self.plan, self.alone = self.alone, None
        self.launch(self.plan, together=False)

    def launch(self, plan, together):
        logs = home() / "logs"; logs.mkdir(parents=True, exist_ok=True)
        for _, port, _ in plan:
            if port_in_use(port):
                raise Fatal(f"Port {port} on this computer is already in use (another nd-worker or model server still "
                            f"running?). Run `{launcher()} stop`, or close that program, and start again.")
        if together: say(f"Starting the {len(plan)} model servers together. Logs: {logs / 'server-*.log'}")
        for i, (name, port, cmd) in enumerate(plan, 1):
            log = logs / f"server-{name}.log"
            if not together: say(f"Starting model server {i} of {len(plan)} ({name}). Log: {log}")
            p = popen(cmd, log, home(), env=server_env(self.env)); self.procs.append((name, port, p, log))
            self.state.set(server_pids=[q.pid for _, _, q, _ in self.procs])
            if not together: self.wait_ready(name, port, p, log)
        if together: self.wait_all()
        say("All model servers are ready.")

    def is_ready(self, name, port, p, log):
        """True once the server answers; Fatal if it has stopped."""
        if p.poll() is not None:
            raise Fatal(f"The model server {name} stopped while loading (exit code {p.returncode}). Last lines of {log}:\n"
                        + log_tail(log))
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/models",
                                         headers={"Authorization": "Bearer " + self.api_key} if self.api_key else {})
            with urllib.request.urlopen(req, timeout=5) as r: return r.status == 200
        except Exception: return False

    def wait_all(self, timeout=900):
        """Wait until every started server answers; Fatal naming the first one that stops or takes too long."""
        t0 = time.time(); last = t0; pending = list(self.procs)
        while pending:
            for s in list(pending):
                if self.is_ready(*s): pending.remove(s); say(f"Model server {s[0]} is ready ({int(time.time() - t0)} s).")
            if not pending: return
            if time.time() - t0 > timeout:
                name, _, _, log = pending[0]
                raise Fatal(f"The model server {name} did not get ready within {timeout // 60} minutes. Last lines of {log}:\n"
                            + log_tail(log))
            if time.time() - last >= 30:
                last = time.time(); el = int(last - t0)
                say(f"  still loading {', '.join(s[0] for s in pending)} ({el // 60} min {el % 60} s so far; the first start takes longest)")
            nap(2)

    def wait_ready(self, name, port, p, log, timeout=900):
        t0 = time.time(); last = t0
        while True:
            if self.is_ready(name, port, p, log): say(f"Model server {name} is ready ({int(time.time() - t0)} s)."); return
            if time.time() - t0 > timeout:
                raise Fatal(f"The model server {name} did not get ready within {timeout // 60} minutes. Last lines of {log}:\n"
                            + log_tail(log))
            if time.time() - last >= 30:
                last = time.time(); el = int(last - t0)
                say(f"  still loading {name} ({el // 60} min {el % 60} s so far; the first start takes longest)")
            nap(2)

    def dead(self):
        for name, port, p, log in self.procs:
            if p.poll() is not None: return name, log
        return None

    def stop(self):
        if not self.procs: return
        say("Stopping the model servers.")
        for _, _, p, _ in self.procs: _signal_tree(p, hard=False)
        for _, _, p, _ in self.procs: kill_tree(p, grace=30)
        self.procs = []; self.state.set(server_pids=[])


class DryServers:
    """--dry-run with ND_DRYRUN_BACKEND: the planned commands go to logs/planned-servers.jsonl (one line per start)
    instead of being run. ND_DRYRUN_START_FAIL=<text>: a start whose commands contain <text> fails (testing)."""
    def __init__(self, plan, state): self.plan, self.state, self.procs = plan, state, []

    def start(self):
        (home() / "logs").mkdir(parents=True, exist_ok=True)
        with open(home() / "logs" / "planned-servers.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps([[n, p, c] for n, p, c in self.plan]) + "\n")
        bad = os.environ.get("ND_DRYRUN_START_FAIL")
        if bad and any(bad in " ".join(c) for _, _, c in self.plan): raise Fatal(f"Dry run: the model servers did not start ({bad}).")
        say("Dry run: model servers not started (their commands are in logs/planned-servers.jsonl).")

    def dead(self): return None
    def stop(self): pass


# ---------------------------------------------------------------------------------------------------------- reader models
# The coordinator names the readers in hello settings "dun_models" and lists every model file in hello "models"
# ({name, path, sha256, bytes}). A file is in place when it is there and its stamp (.<file>.sha256 beside it, the same
# stamp the installers write) holds the listed checksum.
FOLDER_EXTS = (".tar", ".tar.gz", ".tgz")
SPACE_MARGIN = 2 * 10**9                 # bytes kept free on the disk after a download or an unpacking


def reader_names(servers):
    """{"dun": model, "dunb": model} of a server list from servers_for()."""
    return {n: model for n, _, model, _ in servers if n != "glm-ocr"}


def names_text(servers): return " and ".join(reader_names(servers).values())


def model_items(servers, backend, listed, models_dir):
    """What `backend` needs on disk to run `servers`: one dict per file (llama.cpp: <stem>.gguf and <stem>.mmproj.gguf)
    or per model folder (vLLM: <model>/ from <model>.tar). "path" is None when the coordinator does not list it; such a
    file can only be used if it is already there. vLLM fetches the released GLM-OCR from Hugging Face itself."""
    by_base = {Path(str(m["path"])).name: m for m in listed or [] if isinstance(m, dict) and m.get("path")}
    md = Path(models_dir); out = []
    for name, _, model, stem in servers:
        if backend == "vllm":
            if "/" in model: continue
            wants = [[(model + e, "folder", md / model) for e in FOLDER_EXTS]]
        else: wants = [[(stem + e, "file", md / (stem + e))] for e in (".gguf", ".mmproj.gguf")]
        for cands in wants:
            base, kind, dest = next((c for c in cands if c[0] in by_base), cands[0]); m = by_base.get(base) or {}
            try: size = int(m.get("bytes") or 0)
            except (TypeError, ValueError): size = 0
            out.append(dict(server=name, base=base, kind=kind, dest=dest, stamp=md / f".{base}.sha256", path=m.get("path"),
                            sha256=str(m.get("sha256") or "").strip().lower(), bytes=size,
                            name=str(m.get("name") or (model if kind == "folder" else base[:-5]))))
    return out


def read_text(p):
    try: return Path(p).read_text(encoding="utf-8").strip().lower()
    except OSError: return ""


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 22), b""): h.update(b)
    return h.hexdigest()


def item_ok(it):
    """True when the file or folder is in place and matches the listing (stamp and size; when the stamp is missing, a
    model file's checksum is worked out once and stamped)."""
    have = (it["dest"] / "config.json").is_file() if it["kind"] == "folder" else it["dest"].is_file()
    if not have: return False
    if not it["path"] or not it["sha256"]: return True               # not listed: nothing to check it against
    if it["kind"] == "file" and it["bytes"] and it["dest"].stat().st_size != it["bytes"]: return False
    if read_text(it["stamp"]) == it["sha256"]: return True
    if it["kind"] == "folder": return False                          # cannot check an unpacked folder: fetch it again
    say(f"Checking {it['base']} (it has no checksum stamp yet).")
    if sha256_file(it["dest"]) != it["sha256"]: return False
    it["stamp"].write_text(it["sha256"], encoding="utf-8"); return True


def free_bytes(d):
    d = Path(d)
    while not d.exists() and d != d.parent: d = d.parent
    return shutil.disk_usage(d).free


def need_space(d, n, what):
    free = free_bytes(d)
    if free < n + SPACE_MARGIN:
        raise ModelError(f"Not enough free disk space for {what}: {free / 1e9:.1f} GB free on the disk holding {d}, "
                         f"{(n + SPACE_MARGIN) / 1e9:.1f} GB needed. Please free some space.")


def fetch_model(api, it):
    """Download a listed file or folder archive, resuming a partial download (kept across restarts), and check its
    checksum. Returns the checked file: <models>/<file>.part for a model file, <ND_HOME>/dl/<archive> for a folder."""
    if not it["path"]: raise ModelError(f"{it['dest'].name} is missing and the server does not offer it. Please tell the project.")
    if not it["sha256"]: raise ModelError(f"The server offers {it['base']} without a checksum. Please tell the project.")
    if it["kind"] == "folder": part, done = home() / "dl" / (it["base"] + ".part"), home() / "dl" / it["base"]
    else: part = done = it["dest"].with_name(it["base"] + ".part")
    if done != part and done.is_file():
        if sha256_file(done) == it["sha256"]: return done
        done.unlink()
    part.parent.mkdir(parents=True, exist_ok=True)
    have = part.stat().st_size if part.is_file() else 0
    if it["bytes"] and have > it["bytes"]: part.unlink(); have = 0
    if not it["bytes"] or have < it["bytes"]:
        need_space(part.parent, it["bytes"] - have + (it["bytes"] if it["kind"] == "folder" else 0), f"downloading {it['base']}")
        size = f"{it['bytes'] / 1e9:.1f} GB" if it["bytes"] else "size not given"
        say(f"Downloading {it['base']} ({size}" + (f", resuming at {have / 1e9:.1f} GB" if have else "") + ").")
        api.download("/dl/" + str(it["path"]).lstrip("/"), part, have, it["bytes"])
    say(f"Checking {it['base']}.")
    if sha256_file(part) != it["sha256"]:
        part.unlink(missing_ok=True)
        raise ModelError(f"The download of {it['base']} is damaged (its checksum does not match); it was deleted and will be "
                         "downloaded again.")
    if done != part: os.replace(part, done)
    return done


def unsafe_member(m):
    """Why a tar member must not be unpacked, or None."""
    n = m.name.replace("\\", "/")
    if not (m.isfile() or m.isdir()): return "a link or special file"
    if n.startswith("/") or re.match(r"^[A-Za-z]:", n) or ".." in n.split("/"): return "a path outside its folder"
    return None


def extract_folder(archive, dest):
    """Unpack a model folder archive into `dest` as the installer does (the archive holds one folder, or the files
    themselves). Refuses absolute paths, "..", links and special files; the old folder is replaced only at the end."""
    archive, dest = Path(archive), Path(dest); tmp = dest.parent / f".unpack-{dest.name}"
    shutil.rmtree(tmp, ignore_errors=True); tmp.mkdir(parents=True)
    try:
        try:
            with tarfile.open(archive, "r:*") as t:
                ms = t.getmembers()
                for m in ms:
                    why = unsafe_member(m)
                    if why: raise ModelError(f"{archive.name} holds {why} ({m.name}), so it was not unpacked. Please tell the project.")
                t.extractall(tmp, members=ms, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        except (tarfile.TarError, OSError) as e: raise ModelError(f"Could not unpack {archive.name} ({e}).")
        kids = list(tmp.iterdir()); src = kids[0] if len(kids) == 1 and kids[0].is_dir() else tmp
        if not (src / "config.json").is_file(): raise ModelError(f"{archive.name} does not hold a model folder (no config.json).")
        old = dest.with_name(dest.name + ".old"); shutil.rmtree(old, ignore_errors=True)
        if dest.exists(): dest.rename(old)
        src.rename(dest); shutil.rmtree(old, ignore_errors=True)
    finally: shutil.rmtree(tmp, ignore_errors=True)


def place_model(it, staged):
    """Put a checked download in place (rename, or unpack a folder) and stamp it."""
    try:
        it["stamp"].unlink(missing_ok=True)
        if it["kind"] == "folder":
            need_space(it["dest"].parent, it["bytes"], f"unpacking {it['base']}")
            say(f"Unpacking {it['base']}.")
            extract_folder(staged, it["dest"]); Path(staged).unlink(missing_ok=True)
        else: os.replace(staged, it["dest"])
        it["stamp"].write_text(it["sha256"], encoding="utf-8")
    except OSError as e: raise ModelError(f"Could not put {it['base']} in place ({e}).")


def reader_files(models_dir, model):
    """Everything a reader called `model` may have left in models_dir (both backends, stamps and partial downloads)."""
    md = Path(models_dir); out = [md / model, md / f".unpack-{model}", md / f"{model}.old"]
    for base in [model + e for e in (".gguf", ".mmproj.gguf") + FOLDER_EXTS]:
        out += [md / base, md / f"{base}.part", md / f".{base}.sha256", home() / "dl" / base, home() / "dl" / f"{base}.part"]
    return out


def remove_readers(models_dir, models):
    """Delete the files of readers no longer named. Never the stock GLM-OCR."""
    freed = 0; gone = []
    for model in models:
        if model in (SERVERS[0][2], SERVERS[0][3]) or "/" in model or not model: continue
        for p in reader_files(models_dir, model):
            try:
                if p.is_dir(): n = sum(f.stat().st_size for f in p.rglob("*") if f.is_file()); shutil.rmtree(p)
                elif p.is_file(): n = p.stat().st_size; p.unlink()
                else: continue
                freed += n
                if model not in gone: gone.append(model)
            except OSError: pass                 # e.g. still open on Windows: tried again after the next switch
    if gone: say(f"Deleted the previous readers ({' and '.join(gone)}), {freed / 1e9:.1f} GB freed.")


def wait_text(sec): return f"{sec / 60:.0f} min" if sec >= 90 else f"{sec:.0f} s"


# ---------------------------------------------------------------------------------------------------------- one stretch
def task_names(s):
    per = int(s.get("per_task") or 2); imgs = list(range(int(s["first_image"]), int(s["last_image"]) + 1))
    return [(f"D{s['loc_id']}_{imgs[i]:04d}", imgs[i:i + per]) for i in range(0, len(imgs), per)]


LOCAL_URLS = {"dun": "http://127.0.0.1:8104/v1", "dunb": "http://127.0.0.1:8105/v1", "glm-ocr": "http://127.0.0.1:8101/v1"}


def dun_run_cmd(py, s, settings, workers, work, api_key=None, urls=None):
    u = dict(LOCAL_URLS); u.update(urls or {})
    cmd = [py, str(APP / "scripts" / "smallmodel" / "dun_run.py"), "--loc-id", str(s["loc_id"]), "--edition", str(s["edition_date"]),
           "--first", str(s["first_image"]), "--last", str(s["last_image"]), "--per-task", str(s.get("per_task") or 2),
           "--out", str(work), "--model", "dun", "--url", u["dun"], "--second-model", "dunb",
           "--second-url", u["dunb"], "--ocr-model", "glm-ocr", "--ocr-url", u["glm-ocr"],
           "--pieces", str((settings or {}).get("pieces", 2)), "--workers", str(workers)]
    if s.get("state_hint"): cmd += ["--state", str(s["state_hint"])]
    if s.get("carry_town"): cmd += ["--carry-town", str(s["carry_town"])]
    if s.get("carry_city"): cmd += ["--carry-city", str(s["carry_city"])]
    if api_key: cmd += ["--api-key", api_key]
    return cmd


def count_lines(p):
    try:
        with open(p, "rb") as f: return sum(1 for l in f if l.strip())
    except OSError: return 0


def read_run_log(p):
    out = {}
    try:
        with open(p, encoding="utf-8") as f:
            for l in f:
                try: d = json.loads(l)
                except ValueError: continue
                if isinstance(d, dict) and d.get("task"): out[d["task"]] = d       # the last line of a task wins
    except OSError: pass
    return out


def csv_rows(p):
    with open(p, newline="", encoding="utf-8") as f: return max(0, sum(1 for _ in csv.reader(f)) - 1)


def check_and_summarise(work, s):
    """(summary without the worker fields, problems). A task without rows.csv or one of the other files is a problem."""
    logs = read_run_log(work / "run_log.jsonl"); tasks, problems = [], []
    for name, imgs in task_names(s):
        d = work / name
        missing = [f for f in TASK_FILES if not (d / f).exists()]
        if missing:
            err = (logs.get(name) or {}).get("error", "")
            problems.append(f"task {name}: no {', '.join(missing)}" + (f" ({err.strip()[-200:]})" if err else "")); continue
        if (d / "rows.csv").stat().st_size == 0: (d / "rows.csv").write_text(ROWS_HEADER + "\n", encoding="utf-8")
        info = logs.get(name, {})
        m = re.search(r"HARD ERRORS \((\d+)\)", info.get("build_rows", ""))
        if not m:
            try: m = re.search(r"HARD ERRORS \((\d+)\)", (d / "check_report.txt").read_text(encoding="utf-8"))
            except OSError: m = None
        review = info.get("review_lines")
        if review is None: review = csv_rows(d / "review.csv")
        tasks.append(dict(task=name, rows=csv_rows(d / "rows.csv"), hard_errors=int(m.group(1)) if m else 0,
                          review_lines=int(review), sec=float(info.get("sec") or 0), trace=(d / TRACE_FILE).is_file()))
    if not (work / "city_headings.json").exists(): problems.append("city_headings.json was not written (city heading step failed)")
    if not (work / "run_log.jsonl").exists(): problems.append("run_log.jsonl was not written")
    carry = {"carry_town": None, "carry_city": None}
    if tasks and not problems:
        c = read_json(work / tasks[-1]["task"] / "carry.json", {})
        carry = {"carry_town": c.get("carry_town"), "carry_city": c.get("carry_city")}
    return dict(tasks=tasks, **carry), problems


def results_archive(work, s, dest):
    """One folder per task with the four result files and the trace (both readers' text, confidences, strip boxes), plus
    run_log.jsonl and city_headings.json. No images."""
    with tarfile.open(dest, "w:gz") as t:
        for name, _ in task_names(s):
            for f in TASK_FILES: t.add(work / name / f, arcname=f"{name}/{f}")
            if (work / name / TRACE_FILE).is_file(): t.add(work / name / TRACE_FILE, arcname=f"{name}/{TRACE_FILE}")
        for f in ("run_log.jsonl", "city_headings.json"): t.add(work / f, arcname=f)
    return Path(dest)


def child_env():
    e = dict(os.environ); e["PYTHONUTF8"] = "1"; e["PYTHONIOENCODING"] = "utf-8"   # the scripts read UTF-8 with the default encoding
    return e


class Worker:
    def __init__(self, cfg, dry):
        self.cfg, self.dry = cfg, dry; self.api = Api(cfg); self.servers = None; self.child = None; self.held = None
        self.settings = {}; self.workers = 16; self.gpu = "?"; self.state = None; self.api_key = None; self.watch = None
        self.work_sec = 0.0; self.work_tasks = 0; self.work_rows = 0           # for the tasks-per-hour estimate
        self.hb_every = envf("ND_HEARTBEAT_SECONDS", 60); self.fail_pause = envf("ND_FAIL_PAUSE", 120)
        self.backend = None; self.listed = []; self.models = None; self.models_dir = Path(cfg.get("models_dir") or home() / "models")
        self.loaded = None; self.loaded_servers = None        # the reader set the running model servers were started with
        self.retry_at = 0.0; self.retry_wait = 0.0; self.ext_readers = None; self.ext_seen = None
        self.alone = None; self.need_mib = 0                  # see plan_for

    def take_hello(self, hello):
        self.settings = hello.get("settings") or {}
        self.listed = [m for m in hello.get("models") or [] if isinstance(m, dict)]

    def check_in(self):
        """Between stretches: ask the server again, and switch to new readers if it names others."""
        try: self.take_hello(self.api.json("GET", "/api/hello", timeout=30))
        except (NetError, Rejected): return            # the claim that follows says so if the server stays away
        self.update_readers()

    def plan_for(self, servers):
        """The model servers' commands; for vLLM on a card with fixed cache sizes (vllm_kv) the plan to start them
        together, with the one-after-another plan in self.alone."""
        self.alone = None; self.need_mib = 0
        if self.backend == "vllm":
            _, self.workers, plan = vllm_plan(self.cfg, self.mib, self.models_dir, self.exe, self.api_key, servers)
            kv = vllm_kv(self.cfg, self.mib)
            if kv:
                self.alone = plan; self.need_mib = int(sum(vllm_profile(self.mib)[1]) * self.mib)
                plan = vllm_plan(self.cfg, self.mib, self.models_dir, self.exe, self.api_key, servers, kv)[2]
            return plan
        return llamacpp_plan(self.cfg, self.workers, self.models_dir, self.exe, self.api_key, servers)

    def new_servers(self, plan):
        if self.dry: return DryServers(plan, self.state)
        return ModelServers(plan, self.state, self.env, self.api_key, self.alone, self.need_mib)

    def update_readers(self, first=False):
        """Bring the reader models in line with what the server names and (re)start the model servers on them when they
        changed. Called before the first stretch and between stretches, never during one. When that fails the running
        readers stay and it is tried again later, waiting longer each time; a worker that has none waits for them."""
        if self.backend == "external": return self.note_external()
        if self.backend not in ("llamacpp", "vllm") or (not first and time.time() < self.retry_at): return
        while True:
            want = servers_for(self.settings)
            try: self.switch_to(want); self.retry_wait = 0; return
            except ModelError as e: why = str(e)
            except OSError as e: why = f"Could not update the reading models ({e})."
            self.retry_wait = min(envf("ND_MODEL_RETRY_MAX", 3 * 3600), max(envf("ND_MODEL_RETRY", 600), 2 * self.retry_wait))
            self.retry_at = time.time() + self.retry_wait; later = f"Trying again in {wait_text(self.retry_wait)}."
            if self.servers is not None:
                say(f"{why} Keeping the current readers ({names_text(self.loaded_servers)}) for now. {later}"); return
            prev = servers_for(read_json(self.models_dir / ".readers.json", {}))      # the readers used last time
            if prev != want:
                try: self.switch_to(prev, fetch=False)
                except (ModelError, OSError): pass
                else: say(f"{why} Working with the previous readers ({names_text(prev)}) for now. {later}"); return
            say(f"{why} The worker has no usable reading models yet, so it waits. {later}")
            self.state.set(activity="waiting to download the reading models"); nap(self.retry_wait)
            try: self.take_hello(self.api.json("GET", "/api/hello", timeout=30))
            except (NetError, Rejected): pass

    def switch_to(self, want, fetch=True):
        """Download what `want` lacks and, if it is not what the servers run now, restart them on it. Raises ModelError."""
        items = model_items(want, self.backend, self.listed, self.models_dir)
        key = (tuple(want), tuple(i["sha256"] or read_text(i["stamp"]) for i in items))
        if key == self.loaded and self.servers is not None: return
        todo = [i for i in items if not item_ok(i)]
        if todo and not fetch: raise ModelError("not all files are here")
        pending = []
        if todo:
            gb = sum(i["bytes"] for i in todo) / 1e9
            say(f"The server names reading models this computer does not have yet ({names_text(want)}): downloading "
                f"{len(todo)} file{'s' if len(todo) != 1 else ''}, {gb:.1f} GB in all.")
            self.state.set(activity="downloading reading models")
            busy = {str(i["dest"]) for i in model_items(self.loaded_servers, self.backend, [], self.models_dir)} if self.servers else set()
            for it in todo:
                staged = fetch_model(self.api, it)
                if str(it["dest"]) in busy: pending.append((it, staged))    # in use (Windows cannot replace it): after the stop
                else: place_model(it, staged)
            say("Reading models downloaded and checked.")
        self.start_servers(want, items, pending, key)

    def start_servers(self, want, items, pending, key):
        try: plan = self.plan_for(want)
        except Fatal as e: raise ModelError(str(e))
        old, old_want = self.servers, self.loaded_servers
        if old is not None:
            say(f"Switching to the new readers ({names_text(want)}); the previous ones were {names_text(old_want)}.")
            old.stop(); self.servers = None
            if not self.dry: nap(5)                       # let the card release the old servers' memory
        new = None
        try:
            for it, staged in pending: place_model(it, staged)
            new = self.servers = self.new_servers(plan)
            self.state.set(activity="starting the model servers"); new.start()
        except (Fatal, ModelError) as e:
            if new is not None: new.stop()
            self.servers = None
            if old is None: raise ModelError(f"The model servers did not start with the readers {names_text(want)}: {e}")
            say(f"The new readers did not start: {e} Going back to the previous readers ({names_text(old_want)}).")
            self.servers = DryServers(old.plan, self.state) if self.dry else old.again()
            self.servers.start()                          # if even that fails, nothing usable is left: Fatal stops the worker
            raise ModelError(f"The new readers ({names_text(want)}) did not start.")
        before = servers_for(read_json(self.models_dir / ".readers.json", {}))
        self.loaded, self.loaded_servers = key, want
        self.models = {i["name"]: (i["sha256"] or read_text(i["stamp"]))[:16] for i in items}
        try: write_json(self.models_dir / ".readers.json", {"dun_models": reader_names(want)})
        except OSError: pass
        if old is not None: say(f"Now working with the readers {names_text(want)}.")
        if not self.cfg.get("keep_old_models"):
            keep = set(reader_names(want).values())
            remove_readers(self.models_dir, [m for s in (old_want or [], before) for m in reader_names(s).values() if m not in keep])

    def note_external(self):
        """The external backend cannot switch models: it says once per change that the server names other readers."""
        want = reader_names(servers_for(self.settings))
        if want != self.ext_readers and want != self.ext_seen:
            say(f"The server now names other readers ({' and '.join(want.values())}) than the model servers this worker uses "
                f"({' and '.join(self.ext_readers.values())}). Those servers are run separately, so the worker cannot switch "
                "them; it keeps working with them. Whoever runs them should load the new readers.")
        self.ext_seen = want

    def report_fail(self, sid, reason, stopping_now=False):
        try:
            self.api.retry("reporting a failed stretch", lambda: self.api.json("POST", f"/api/fail/{sid}", {"reason": reason[:2000]}),
                           interruptible=not stopping_now, max_tries=3 if stopping_now else 8)
        except (NetError, Rejected, Stopped) as e:
            say(f"Could not tell the server (it will hand the work out again when the lease runs out): {e}")
        self.held = None

    def heartbeat(self, sid, done, note):
        """True if the server says to cancel. Network trouble is only reported; the next minute tries again."""
        try:
            r = self.api.json("POST", "/api/heartbeat", {"stretch_id": sid, "tasks_done": done, "note": note}, timeout=30)
            return bool(r.get("cancel"))
        except NetError as e: say(f"(could not reach the server for the progress report: {e}; will try again)")
        except Rejected as e: say(f"(the server refused the progress report: {e})")
        return False

    def start_child(self, s, work, log):
        if self.dry:
            src = os.environ.get("ND_DRYRUN_RESULTS")
            if not src: raise Fatal("--dry-run needs ND_DRYRUN_RESULTS (a folder of finished task folders)")
            cmd = [sys.executable, str(APP / "nd_worker.py"), "_dryrun", src, str(work), json.dumps(s)]
        else: cmd = dun_run_cmd(sys.executable, s, self.settings, self.workers, work, self.api_key, getattr(self, "urls", None))
        self.child = popen(cmd, log, APP, env=child_env())
        return self.child

    def stop_child(self):
        if self.child is not None: kill_tree(self.child, grace=15); self.child = None

    def do_stretch(self, s):
        """'ok', 'cancelled' or ('failed', reason). Raises Stopped / Fatal."""
        sid = s["stretch_id"]; names = task_names(s); n = len(names); self.held = sid
        work = home() / "work" / str(sid); work.mkdir(parents=True, exist_ok=True)
        log = home() / "logs" / f"stretch-{sid}.log"
        carry = s.get("carry_city") or s.get("carry_town")
        say(f"Got stretch {sid}: volume {s['loc_id']} ({s.get('edition_date')}), scan images {s['first_image']}-{s['last_image']}, "
            f"{n} task{'s' if n != 1 else ''}{', ' + s['state_hint'] if s.get('state_hint') else ''}{', starting in ' + carry if carry else ''}.")
        self.state.set(activity=f"working on stretch {sid}", stretch=sid, tasks_done=0, tasks_total=n)
        t0 = time.time(); p = self.start_child(s, work, log); last_hb = time.time(); shown = 0
        while True:
            rc = p.poll()
            done = count_lines(work / "run_log.jsonl")
            if done > shown:
                for k, (name, d) in enumerate(list(read_run_log(work / "run_log.jsonl").items())[shown:done], shown + 1):
                    rows = re.search(r"rows: (\d+)", d.get("build_rows", ""))
                    if d.get("error") and not rows: say(f"  task {k} of {n} ({name}) had a problem; see {log}"); continue
                    nr = int(rows.group(1)) if rows else 0; self.work_tasks += 1; self.work_rows += nr
                    sec = float(d.get("sec") or 0); el = self.work_sec + time.time() - t0
                    ph = self.work_tasks * 3600 / el if el > 0 else 0
                    rate = f"; at this pace about {ph:.1f} tasks an hour" if ph < 10 else f"; at this pace about {ph:.0f} tasks an hour"
                    say(f"  task {k} of {n} done: {nr:,} rows in {sec // 60:.0f} min {sec % 60:.0f} s{rate if ph else ''} "
                        f"({self.work_tasks} task{'s' if self.work_tasks != 1 else ''}, {self.work_rows:,} rows since start)")
                shown = done; self.state.set(tasks_done=done)
            if rc is not None: break
            if stopping(): self.stop_child(); raise Stopped()
            dead = self.servers.dead() if self.servers else None
            if dead:
                self.stop_child()
                raise Fatal(f"The model server {dead[0]} stopped unexpectedly. Last lines of {dead[1]}:\n" + log_tail(dead[1]))
            if time.time() - last_hb >= self.hb_every:
                last_hb = time.time()
                if self.watch: self.watch.check()
                if self.heartbeat(sid, done, f"task {min(done + 1, n)} of {n} running"):
                    say(f"The server withdrew stretch {sid} (it took too long or was handed out again). Dropping it.")
                    self.stop_child(); shutil.rmtree(work, ignore_errors=True); self.held = None
                    return "cancelled"
            time.sleep(0.5)
        kill_tree(p, grace=0); self.child = None; self.work_sec += time.time() - t0
        if rc != 0: return ("failed", f"dun_run.py exited with code {rc}: " + log_tail(log, 15)[-1500:])
        summary, problems = check_and_summarise(work, s)
        if problems: return ("failed", "; ".join(problems)[:2000])
        summary.update(worker_version=VERSION, gpu=self.gpu, seconds=round(time.time() - t0, 1),
                       backend=getattr(self, "backend", None), models=getattr(self, "models", None),
                       pieces=(self.settings or {}).get("pieces", 2))
        arch = results_archive(work, s, home() / "work" / f"{sid}.results.tar.gz"); size = arch.stat().st_size
        if size > MAX_RESULTS_BYTES: arch.unlink(); return ("failed", f"results archive too large ({size} bytes)")
        rows = sum(t["rows"] for t in summary["tasks"])
        say(f"Sending the results of stretch {sid} ({rows:,} rows, {size / 1e6:.1f} MB).")
        self.state.set(activity=f"sending stretch {sid}")
        body, ct = multipart({"summary": json.dumps(summary)}, {"results": (f"stretch-{sid}.tar.gz", arch.read_bytes(), "application/gzip")})
        try:
            self.api.retry("sending results", lambda: self.api.raw("POST", f"/api/submit/{sid}", body, {"Content-Type": ct}, timeout=300))
        except Rejected as e:
            arch.unlink(missing_ok=True); return ("failed", f"the server rejected the results: {e}")
        self.held = None
        arch.unlink(missing_ok=True); shutil.rmtree(work, ignore_errors=True)
        self.state.add(len(summary["tasks"]), rows); tot = self.state.s["session"]
        say(f"Stretch {sid} sent: {len(summary['tasks'])} tasks, {rows:,} rows in {(time.time() - t0) / 60:.0f} min. "
            f"Since start: {tot['tasks']} tasks, {tot['rows']:,} rows. Thank you!")
        return "ok"

    def prepare(self):
        """GPU check, reader models brought up to date, model servers started; returns vram_gb for the claim.
        --dry-run: no GPU and no servers; with ND_DRYRUN_BACKEND=llamacpp|vllm|external the models are still fetched and
        the server commands planned (DryServers), as that backend would."""
        dry_backend = os.environ.get("ND_DRYRUN_BACKEND") if self.dry else None
        if self.dry and dry_backend != "external":
            self.gpu, self.workers = "dry-run", 16; self.state = State(self.gpu, "dry-run")
            if dry_backend:
                self.backend = choose_backend({"backend": dry_backend}); self.mib = 24564; self.env = None
                self.exe = "vllm" if self.backend == "vllm" else "llama-server"; self.api_key = secrets.token_hex(16)
                self.update_readers(first=True)
            return 0.0
        backend = choose_backend({"backend": dry_backend} if dry_backend else self.cfg); self.backend = backend; env = None
        if backend == "external":
            # The three model servers are run by someone else (the project's own machine); config.json:
            # "external": {"urls": {"dun": ..., "dunb": ..., "glm-ocr": ...}, "workers": 16, "api_key": "", "gpu": "name", "vram_gb": 0}
            x = self.cfg.get("external") or {}
            self.urls = dict(x.get("urls") or {}); self.workers = int(x.get("workers") or 8); self.api_key = x.get("api_key") or None
            self.gpu = str(x.get("gpu") or "external model servers"); self.state = State(self.gpu, backend)
            # the readers those servers run: "readers": {"dun": ..., "dunb": ...} in "external", else the ones named now
            self.ext_readers = reader_names(servers_for({"dun_models": x.get("readers")} if x.get("readers") else self.settings))
            sha = {}
            for m in self.listed: sha.setdefault(str(m.get("name")), str(m.get("sha256") or "")[:16])
            self.models = {m: sha.get(m, "") for m in self.ext_readers.values()}
            say(f"Using model servers that are already running ({self.gpu}, {self.workers} requests at a time).")
            self.note_external()
            return float(x.get("vram_gb") or 0)
        if backend == "vllm":
            name, mib = gpu_info()
            if mib < VLLM_MIN_MIB:
                raise Fatal(f"Your graphics card ({name}) has {mib / 1024:.1f} GB of memory; the vLLM backend needs 16 GB or more. "
                            f"Set \"backend\": \"llamacpp\" in {home() / 'config.json'} (or run the install command again without "
                            "ND_BACKEND=vllm) to use llama.cpp, which runs on this card.")
            exe = shutil.which("vllm", path=str(Path(sys.executable).parent)) or shutil.which("vllm")
            if not exe: raise Fatal("The vllm program was not found in the worker's environment. Run the install command again.")
            self.api_key = secrets.token_hex(16)                 # only this worker can call its model servers
            self.mib, self.workers = mib, vllm_profile(mib)[2]
            self.gpu, vram = name, round(mib / 1024, 1)
            say(f"Graphics card: {self.gpu}, {vram:g} GB (vLLM, {self.workers} requests at a time).")
        else:
            exe = find_llama_server()
            if not exe: raise Fatal(f"llama-server was not found in {home() / 'llama'}. Run the install command again.")
            free, size, card, how = usable_memory(self.cfg)
            self.workers = int(self.cfg.get("slots") or llamacpp_slots(free))
            self.api_key = secrets.token_hex(16); env = llama_env(exe)
            self.gpu = str(self.cfg.get("gpu_name") or card or "graphics card"); vram = size or free
            chosen = "set in config.json" if self.cfg.get("slots") else "chosen from the free memory"
            say(f"Graphics card: {self.gpu}. Free card memory: {free:g} GB ({how}), so {self.workers} requests at a time "
                f"({chosen}).")
            if WIN: self.watch = SharedWatch()                 # baseline before the servers take their memory
        self.exe, self.env = exe, env
        self.state = State(self.gpu, backend)
        self.update_readers(first=True)
        if self.watch: self.watch.check()
        return vram

    def run(self):
        if not self.cfg.get("token"):
            raise Fatal(f"No worker token. Put it in {home() / 'config.json'} or run the install command with your token.")
        say(f"nd-worker {VERSION}{' (dry run: no GPU, no model servers)' if self.dry else ''}. Server: {self.cfg['server']}")
        say("Checking in with the server.")
        hello = self.api.retry("checking in", lambda: self.api.json("GET", "/api/hello"))
        if vkey(VERSION) < vkey(hello.get("worker_version_min")):
            raise Fatal(f"This worker ({VERSION}) is older than the server accepts ({hello.get('worker_version_min')}). "
                        f"Run `{launcher()} update`, then start it again.")
        self.take_hello(hello)
        say(f"Hello, {hello.get('worker', 'volunteer')}.")
        vram = self.prepare()
        fails = 0; first = True
        while True:
            if stopping(): raise Stopped()
            if not first: self.check_in()                       # between stretches: new readers named?
            first = False
            self.state.set(activity="asking for work", stretch=None)
            s = self.api.retry("asking for work", lambda: self.api.json(
                "POST", "/api/claim", {"worker_version": VERSION, "gpu": self.gpu, "vram_gb": vram}))
            if "stretch_id" not in s:
                w = float(s.get("wait_seconds") or 300); why = s.get("reason") or "nothing to hand out"
                say(f"No work right now ({why}). Asking again in {max(1, round(w / 60))} min.")
                self.state.set(activity=f"waiting for work ({why})"); nap(w); continue
            r = self.do_stretch(s)
            if r == "ok": fails = 0
            elif r == "cancelled": pass
            else:
                fails += 1; reason = r[1]; sid = s["stretch_id"]
                say(f"Stretch {sid} failed: {reason[:400]}")
                self.report_fail(sid, reason); shutil.rmtree(home() / "work" / str(sid), ignore_errors=True)
                if fails >= 3:
                    raise Fatal(f"Three stretches in a row failed, so the worker is stopping. The logs in {home() / 'logs'} "
                                "(stretch-*.log) show what went wrong; please send them to the project if it keeps happening.")
                say(f"Waiting {self.fail_pause:.0f} s before asking for more work.")
                self.state.set(activity="pausing after a failed stretch"); nap(self.fail_pause)

    def shutdown(self, reason):
        self.stop_child()
        if self.held is not None:
            sid = self.held; say(f"Giving stretch {sid} back to the server ({reason}).")
            self.report_fail(sid, reason, stopping_now=True); shutil.rmtree(home() / "work" / str(sid), ignore_errors=True)
        if self.servers: self.servers.stop()


# ---------------------------------------------------------------------------------------------------------- commands
def cmd_run(a):
    h = home(); (h / "logs").mkdir(parents=True, exist_ok=True)
    other = read_pid()
    if other and other != os.getpid():
        print(f"The worker is already running (process {other}). Use `{launcher()} status` or `{launcher()} stop`."); return 1
    try: stop_file().unlink()
    except OSError: pass
    pidf = h / "nd-worker.pid"; pidf.write_text(str(os.getpid()))
    signal.signal(signal.SIGINT, on_signal)
    for name in ("SIGTERM", "SIGBREAK"):
        if hasattr(signal, name): signal.signal(getattr(signal, name), on_signal)
    w = None; code = 0
    try:
        w = Worker(load_config(), a.dry_run); w.run()
    except Stopped:
        if w: w.shutdown("stopped by user")
        say("Stopped. Thank you!")
    except Fatal as e:
        say(str(e))
        if w: w.shutdown("worker error: " + str(e).splitlines()[0][:300])
        code = 1
    except Exception as e:
        import traceback; traceback.print_exc()
        say(f"Unexpected error: {e!r}")
        if w: w.shutdown(f"worker crashed: {e!r}"[:300])
        code = 2
    finally:
        try:
            st = read_json(h / "state.json", {}); st.update(activity="stopped", pid=None, server_pids=[]); write_json(h / "state.json", st)
        except OSError: pass
        for f in (pidf, stop_file()):
            try:
                if f != pidf or f.read_text().strip() == str(os.getpid()): f.unlink()
            except OSError: pass
    return code


def cmd_status(a):
    pid = read_pid(); st = read_json(home() / "state.json", {}); tot = st.get("totals") or read_json(home() / "stats.json", {})
    if pid:
        print(f"The worker is running (process {pid}, version {st.get('version', '?')}, since {st.get('started', '?')}).")
        act = st.get("activity", "?")
        if st.get("stretch") and act.startswith("working"): act += f", {st.get('tasks_done', 0)} of {st.get('tasks_total', '?')} tasks finished"
        print(f"Now: {act}. Graphics card: {st.get('gpu', '?')}.")
        se = st.get("session") or {}
        print(f"Since it started: {se.get('stretches', 0)} stretches, {se.get('tasks', 0)} tasks, {se.get('rows', 0):,} rows.")
    else:
        print(f"The worker is not running. Start it with: {launcher()} run")
    if tot: print(f"All time on this computer: {tot.get('stretches', 0)} stretches, {tot.get('tasks', 0)} tasks, {tot.get('rows', 0):,} rows.")
    print(f"Logs: {home() / 'logs'}")
    return 0


def cmd_stop(a):
    pid = read_pid()
    if not pid:
        print("The worker is not running.")
        if not WIN:                                    # model servers left behind by a worker that was killed hard
            for sp in read_json(home() / "state.json", {}).get("server_pids") or []:
                try:
                    cl = Path(f"/proc/{sp}/cmdline").read_bytes()
                    if b"vllm" in cl or b"llama-server" in cl:
                        os.killpg(sp, signal.SIGTERM); print(f"Stopped a leftover model server (process {sp}).")
                except (OSError, ProcessLookupError): pass
        for f in (home() / "nd-worker.pid", stop_file()):
            try: f.unlink()
            except OSError: pass
        return 0
    print(f"Asking the worker (process {pid}) to stop...")
    stop_file().write_text(str(time.time()))
    if not WIN:
        try: os.kill(pid, signal.SIGTERM)
        except OSError: pass
    for _ in range(240):
        if not pid_alive(pid): print("The worker has stopped."); return 0
        time.sleep(0.5)
    print(f"The worker is still shutting down; check again with `{launcher()} status` in a minute.")
    return 1


def cmd_update(a):
    if read_pid(): print(f"Stop the worker first (`{launcher()} stop`), then run the update."); return 1
    cfg = load_config(); api = Api(cfg); h = home(); (h / "dl").mkdir(parents=True, exist_ok=True)
    arch = h / "dl" / "nd-worker.tar.gz"
    try:
        api.retry("checking in", lambda: api.json("GET", "/api/hello"), interruptible=False, max_tries=5)
        print("Downloading the current worker...")
        arch.write_bytes(api.retry("downloading the worker", lambda: api.raw("GET", f"/dl/nd-worker.tar.gz?v={int(time.time())}", timeout=600),
                                   interruptible=False, max_tries=5))
        try:
            want = api.raw("GET", "/dl/nd-worker.tar.gz.sha256").decode().split()[0]
            if hashlib.sha256(arch.read_bytes()).hexdigest() != want:
                print("The download is damaged (checksum does not match). Nothing changed; try again later."); return 1
        except Rejected: pass                                      # no checksum file on the server
    except (Fatal, NetError, Rejected) as e:
        print(f"Update failed: {e}"); return 1
    new = h / "app.new"; shutil.rmtree(new, ignore_errors=True); new.mkdir()
    with tarfile.open(arch) as t: t.extractall(new, filter="data")
    if not (new / "nd_worker.py").exists(): print("The downloaded archive does not hold a worker. Nothing changed."); return 1
    old, bak = h / "app", h / "app.old"; shutil.rmtree(bak, ignore_errors=True)
    if old.exists(): old.rename(bak)
    new.rename(old); shutil.rmtree(bak, ignore_errors=True)
    for f in ("nd-worker", "nd-worker.cmd"):
        if (old / f).exists(): shutil.copy2(old / f, h / f)
    if not WIN: os.chmod(h / "nd-worker", 0o755)
    print(f"Updated: {VERSION} -> {(old / 'VERSION').read_text().strip()}. Start it with: {launcher()} run")
    return 0


def cmd_dryrun_child(src, out, stretch_json):
    """Stands in for dun_run.py in --dry-run: copies this stretch's finished task folders from src, one at a time."""
    s = json.loads(stretch_json); src, out = Path(src), Path(out); out.mkdir(parents=True, exist_ok=True)
    delay = envf("ND_DRYRUN_DELAY", 1.0); logs = read_run_log(src / "run_log.jsonl")
    if (src / "city_headings.json").exists(): shutil.copy(src / "city_headings.json", out / "city_headings.json")
    print(f"crops: dry run from {src}", flush=True)
    with open(out / "run_log.jsonl", "a", encoding="utf-8") as log:
        for name, imgs in task_names(s):
            time.sleep(delay); d = src / name
            if d.is_dir():
                (out / name).mkdir(exist_ok=True)
                for f in TASK_FILES + (TRACE_FILE,):
                    if (d / f).is_file(): shutil.copy(d / f, out / name / f)
                info = logs.get(name) or dict(task=name, images=imgs, sec=delay)
            else: info = dict(task=name, images=imgs, sec=delay, error="dry run: no prepared result for this task")
            log.write(json.dumps(info) + "\n"); log.flush(); print(json.dumps(info), flush=True)
    return 0


def main():
    if len(sys.argv) == 5 and sys.argv[1] == "_dryrun": return cmd_dryrun_child(*sys.argv[2:])
    ap = argparse.ArgumentParser(prog="nd-worker", description="Volunteer worker for the Dun Reference Book transcription.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="start working (stop with Ctrl-C or `nd-worker stop`)")
    r.add_argument("--dry-run", action="store_true", help="test without a GPU: no model servers, copies ND_DRYRUN_RESULTS")
    sub.add_parser("status", help="is the worker running, and what is it doing")
    sub.add_parser("stop", help="stop a running worker")
    sub.add_parser("update", help="fetch the current worker from the server")
    sub.add_parser("version", help="print the version")
    a = ap.parse_args()
    if a.cmd == "version": print(VERSION); return 0
    return {"run": cmd_run, "status": cmd_status, "stop": cmd_stop, "update": cmd_update}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
