import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
import lanes
import feeder


class SupervisorTests(unittest.TestCase):
    def test_cap_decisions(self):
        now = dt.datetime.now(dt.timezone.utc)
        check = lambda m: lanes.codex_verdict(m, 95, 60, now.timestamp())[0]
        self.assertEqual(check({}), "unknown")
        meter = {"observed_at": now.isoformat(), "seven_day": {"used_pct": 60}}
        self.assertEqual(check(meter), "week")
        meter.update(seven_day={"used_pct": 55}, five_hour={"used_pct": 96})
        self.assertEqual(check(meter), "pause")
        meter["five_hour"]["used_pct"] = 1
        self.assertEqual(check(meter), "go")
        meter["observed_at"] = (now - dt.timedelta(minutes=6)).isoformat()
        self.assertEqual(check(meter), "unknown")

    def test_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for folder, tid, who in [("claims", "T1", "a"), ("claims", "T2", "b"), ("done", "T3", "a")]:
                (root / folder).mkdir(exist_ok=True)
                (root / folder / (tid + ".json")).write_text(json.dumps({"who": who}))
            state = dict(finished=[], ready=[], handed={t: {"task_id": t} for t in ("T1","T2","T3")})
            for _ in range(2):
                feeder.reconcile("a", state, root)
            self.assertEqual(state, dict(handed={}, finished=["T3"], ready=[{"task_id":"T1"}]))

    def test_entry_point_stops_before_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            reader = root / "reader"
            reader.write_text('#!/bin/sh\nif [ "$1" = login ]; then echo "Logged in using ChatGPT"; else exit 10; fi\n')
            reader.chmod(0o755)
            env = dict(os.environ, LANES_STATE_DIR=tmp, LANES_METER_FILE=str(root / "missing"),
                       LANES_FEEDER=str(root / "no-feeder"))
            args = [sys.executable, str(SCRIPTS / "lanes.py"), "--engine", "codex", "--who",
                    "Example Person (GPT-6.1 Sol, medium)", "--cmd", str(reader), "--week-stop-at", "60"]
            for extra, rc, reason in [([], 2, "weekly meter unavailable or stale"),
                                      (["--until", "2000-01-01T08:00:00-05:00"], 0, "deadline")]:
                result = subprocess.run(args + extra, env=env, capture_output=True, text=True, timeout=15)
                self.assertEqual(result.returncode, rc, result.stderr)
                self.assertEqual(json.loads(next(root.glob("status-*.json")).read_text())["reason"], reason)

    def test_controller_pause_resume_and_week_stop(self):
        from unittest.mock import Mock, patch
        now = dt.datetime.now(dt.timezone.utc)
        def meter(short, weekly):
            return dict(observed_at=now.isoformat(), five_hour=dict(used_pct=short, resets_at=now.isoformat()),
                        seven_day=dict(used_pct=weekly))
        clock = Mock()
        clock.time.side_effect = lambda: clock.elapsed
        clock.elapsed = now.timestamp()
        def advance(seconds):
            clock.elapsed += seconds
        clock.sleep.side_effect = advance
        def limits(*args):
            return dict(next(samples), observed_at=dt.datetime.fromtimestamp(clock.elapsed, dt.timezone.utc).isoformat())
        samples = iter([meter(100, 20), meter(1, 20), meter(1, 60)])
        proc = Mock()
        proc.poll.return_value = None
        state = dict(ready=[{"task_id": "T1"}], handed={}, finished=[], idle_stop=True)
        with tempfile.TemporaryDirectory() as tmp, patch.object(lanes, "LOGS", Path(tmp)), \
                patch.object(lanes, "time", clock), patch.object(lanes, "feeder_state", return_value=state), \
                patch.object(lanes, "read_meters", side_effect=limits), patch.object(lanes.signal, "signal"), patch.object(os, "killpg", create=True), \
                patch.object(lanes.shutil, "which", return_value="codex"), \
                patch.object(lanes.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "ChatGPT", "")), \
                patch.object(lanes.subprocess, "Popen", return_value=proc) as spawn, \
                patch.object(sys, "argv", ["lanes", "--who", "Example Person (GPT-6.1 Sol, medium)",
                                           "--engine", "codex", "--week-stop-at", "60"]), \
                patch.dict(os.environ):
            lanes.main()
            self.assertEqual(len(spawn.call_args_list), 2)
            report = json.loads(next(Path(tmp).glob("status-*.json")).read_text())
            self.assertEqual(report["reason"], "weekly limit")
            self.assertEqual(report["readers"], 0)

    def test_headless_readiness_requires_cli(self):
        from types import SimpleNamespace
        from unittest.mock import Mock, patch
        import doctor
        with patch.object(doctor.shutil, "which", return_value=None), patch.object(doctor, "fail") as fail:
            self.assertFalse(doctor.check_agent(Mock(agent_kind=lambda: "codex"), SimpleNamespace(
                engine="codex", headless=True), "codex"))
            self.assertIn("not installed", fail.call_args.args[0])

    def test_subscription_rpc(self):
        from unittest.mock import patch
        import codex_limits
        with tempfile.TemporaryDirectory() as tmp:
            fake = Path(tmp) / "codex"
            fake.write_text("""#!/usr/bin/env python3
import sys,json
for line in sys.stdin:
    req=json.loads(line)
    if req.get('method') == 'initialize':
        print(json.dumps(dict(id=1,result={})), flush=True)
    if req.get('method') == 'account/rateLimits/read':
        print(json.dumps(dict(id=2,result=dict(rateLimits=dict(secondary=dict(
            windowDurationMins=10080,usedPercent=58,resetsAt=2000000000))))), flush=True)
""")
            fake.chmod(0o755)
            with patch.dict(os.environ, PATH=tmp + os.pathsep + os.environ["PATH"]):
                self.assertEqual(codex_limits.account_limits()["seven_day"]["used_pct"], 58)

    def test_week_stop_survives_restart(self):
        from unittest.mock import patch
        deadline = "2035-01-02T08:00:00-05:00"
        who = "Returning Volunteer (GPT-6.1 Sol, medium)"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            status = root / ("status-" + lanes._slug(who) + ".json")
            status.write_text(json.dumps(dict(reason="weekly limit", deadline=lanes.until_dt(deadline).timestamp())))
            with patch.object(lanes, "LOGS", root), patch.object(sys, "argv", [
                    "lanes", "--engine", "codex", "--until", deadline, "--who", who]), \
                    patch.object(lanes.subprocess, "Popen", side_effect=AssertionError("unexpected launch")):
                lanes.main()
