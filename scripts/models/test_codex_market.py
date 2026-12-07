"""Offline integration/fixture tests. No network, model, production queue or tokens."""
from collections import Counter
import copy
from pathlib import Path
import json
import os
from subprocess import CompletedProcess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import replay_codex_market as replay
import replay_codex_sweep as sweep
import codex_reader as reader
import feeder
from market_evidence import Evidence, read, tiles, write


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.work = Path(self.temp.name)
        self.tid = next(iter(replay.CASES))
        self.params = self.work / "params.json"
        self.reg = self.work / "regions.json"
        write(self.params, read(replay.KIT / f"{self.tid}.json"))
        self.gold = read(replay.GOLD / f"{self.tid}.json")
        self.box = [.1, .1, .28, .35]
        self.regions = [{"page_seq": 2, "box": self.box},
                        {"page_seq": 2, "box": [.5, .1, .7, .4], "distant_hint": True}]
        write(self.reg, {"issue": self.tid, "regions": self.regions, "pages_without_ocr": [3]})
        self.requests = []
        def zoom(svc, dims, box, dest):
            self.requests.append(("zoom", box))
            Path(dest).write_bytes(b"fixture zoom")
            return 1.0
        def overview(svc, dest):
            self.requests.append(("overview", None))
            Path(dest).write_bytes(b"fixture overview")
            return True
        for target, kwargs in (
            ("page_service", {"return_value": ("example", "")}),
            ("resolve_service", {"return_value": ("example", (1000, 1000), "")}),
            ("fetch_region", {"side_effect": zoom}),
            ("overview", {"side_effect": overview}),
        ):
            p = patch.object(tiles, target, **kwargs)
            p.start()
            self.addCleanup(p.stop)

    def reply(self):
        return {"reports": self.gold["reports"], "pages_checked": [2, 3], "notes": "référence", "more": []}

    def mock_cli(self, returns):
        replies = iter(returns)
        calls = []
        def call(cmd, args, **kw):
            calls.append((args, kw))
            ix = args.index("--output-last-message")
            write(Path(args[ix + 1]), next(replies))
            return CompletedProcess([], 0, '{"type":"turn.started"}\n{"type":"turn.completed","usage":'
                                    '{"input_tokens":600,"cached_input_tokens":100,"output_tokens":10}}\n', "")
        return calls, patch.object(reader, "cli", side_effect=call)

class ReplayTests(Fixture):
    def test_prefetch_cached_and_batch_no_tools(self):
        evidence = Evidence(self.params, self.work)
        images = evidence.initial()
        self.assertEqual(len(images), 3)
        self.assertEqual(tiles.resolve_service.call_count, 2)
        calls, mock = self.mock_cli([self.reply()])
        with mock:
            result = reader.run_read("codex", ["--ignore-user-config"], self.params, self.work)
        self.assertIn("24 local price rows", result)
        self.assertEqual(len(calls), 1)
        argv, kwargs = calls[0]
        self.assertEqual(argv[argv.index("--sandbox") + 1], "read-only")
        self.assertEqual(len(argv[argv.index("--image") + 1].split(",")), 3)
        self.assertIn("Local", kwargs["input"])
        self.assertNotIn("fetch_page_tiles", kwargs["input"])
        self.assertNotIn("regions.json", kwargs["input"])
        self.assertEqual(len(self.requests), 3)
        issue = read(self.work / "out/issue.json")
        self.assertEqual(issue["schema"], "market_local/v1")
        self.assertNotIn("more", issue)
        self.assertEqual(issue["notes"], "référence")

    def test_fallback_only_fetches_needed_and_repairs(self):
        first, second, third = self.reply(), self.reply(), self.reply()
        first["more"] = [{"page_seq": 2, "box": [.1, .35, .28, .48], "reason": "clipped"},
                         {"page_seq": 3, "box": [.4, .5, .55, .7], "reason": "missing_ocr"}]
        second["reports"] = copy.deepcopy(second["reports"])
        second["reports"][0]["bbox"] = [.3, .3, .1, .5]
        calls, mock = self.mock_cli([first, second, third])
        events = []
        with mock:
            reader.run_read("codex", [], self.params, self.work, observer=events.append)
        self.assertEqual(len(self.requests), 5)
        self.assertEqual([e["purpose"] for e in events], ["initial", "fallback", "repair"])
        self.assertIn("bbox", calls[-1][1]["input"].split("Previous response was rejected.")[-1])
        self.assertEqual(events[0]["input_tokens"], 600)

    def test_reject_unrelated_and_duplicate_fallback(self):
        evidence = Evidence(self.params, self.work)
        images = evidence.initial()
        for req in ({"page_seq": 2, "box": self.box, "reason": "illegible"},
                    {"page_seq": 2, "box": [0, 0, 1, 1], "reason": "clipped"},
                    {"page_seq": 1, "box": self.box, "reason": "missing_ocr"},
                    {"page_seq": 2, "box": [0, 0, .02, .02], "reason": "illegible"}):
            with self.assertRaises(ValueError):
                evidence.extra(req, images)
        self.assertEqual(len(self.requests), 3)

    def test_cold_and_warm_crop_request_counts(self):
        Evidence(self.params, self.work).initial()
        self.assertEqual(len(self.requests), 3)
        # Two flagged crops on page 2 share one service lookup. The missing
        # OCR overview on page 3 needs its own service.
        self.assertEqual(tiles.resolve_service.call_count, 2)
        self.requests.clear()
        tiles.resolve_service.reset_mock()
        Evidence(self.params, self.work).initial()
        self.assertEqual(self.requests, [])
        tiles.resolve_service.assert_not_called()

    def test_inline_rules_smaller_without_losing_semantic_rules(self):
        rules = reader.compact_rules()
        canonical = reader.SPEC.read_bytes()
        self.assertLess(len(rules.encode()), len(canonical) / 2)
        for text in ("retail ads", "distant", "never infer", "buying and selling", "unclear character"):
            self.assertIn(text, rules)

    def test_failed_image_is_not_cached(self):
        with patch.object(tiles, "fetch_region", return_value=None):
            with self.assertRaises(OSError):
                Evidence(self.params, self.work).initial()
        self.assertFalse(list((self.work / "reader-images").glob("*.jpg")))

    def test_retry_transport_and_defer_limits_without_busy_loop(self):
        action = Mock(side_effect=[RuntimeError("connection reset"), "ok"])
        with patch.object(reader.time, "sleep") as pause:
            self.assertEqual(reader.retry_operation("read", action, (RuntimeError,)), "ok")
            pause.assert_called_once_with(5)
            with self.assertRaises(reader.DeferredFailure):
                reader.retry_operation("read", Mock(side_effect=RuntimeError("429 usage limit")), (RuntimeError,))
            pause.assert_called_once_with(5)

    def test_real_permission_failure_is_not_retried(self):
        action = Mock(side_effect=PermissionError("permission denied"))
        with patch.object(reader.time, "sleep") as pause:
            with self.assertRaises(PermissionError):
                reader.retry_operation("read", action, (OSError,))
            pause.assert_not_called()
        self.assertEqual(action.call_count, 1)

    def test_blocked_lane_does_not_stop_healthy_siblings(self):
        lanes = replay.module(replay.ROOT / "scripts/lanes.py")
        state = {"handed": {"a": {"owner": "1"}, "b": {"owner": "2"}}}
        blocked, deferred = {1}, {2: 10}
        self.assertFalse(lanes.managed_launch_allowed(state, 1, blocked, deferred, 5))
        self.assertFalse(lanes.managed_launch_allowed(state, 2, blocked, deferred, 5))
        self.assertTrue(lanes.managed_launch_allowed(state, 3, blocked, deferred, 5))
        state["stopping"] = True
        self.assertFalse(lanes.managed_launch_allowed(state, 3, blocked, deferred, 11))
        self.assertTrue(lanes.managed_launch_allowed(state, 2, blocked, deferred, 11))

    def test_cli_feature_negotiation_and_subscription_gate(self):
        def fake(cmd, args, **kw):
            text = {"login": "Logged in using ChatGPT", "exec": "--ignore-user-config",
                    "features": "shell_tool stable true\nplugins stable true\nhypothetical_tool stable true"}
            return CompletedProcess([], 0, text[args[0]], "")
        with patch.object(reader, "cli", side_effect=fake):
            self.assertIn("plugins", reader.cli_setup("codex", True, False))
            flags = reader.cli_setup("codex", True, True)
            self.assertIn("shell_tool", flags)
            self.assertNotIn("hypothetical_tool", flags)
            self.assertNotIn("--ignore-rules", flags)
        with patch.object(reader, "cli", return_value=CompletedProcess([], 0, "Logged in using an API key", "")):
            with self.assertRaisesRegex(ValueError, "ChatGPT"):
                reader.cli_setup("codex", False, False)

    def test_verified_rows_and_report_recall(self):
        score = replay.quality(self.gold, self.gold)
        self.assertEqual(score["verified_rows"], 24)
        self.assertEqual(score["matched_local_reports"], 1)
        self.assertEqual(score["matched_distant_reports"], 2)
        for field, value in (("price_text", "987654"), ("per_text", "per imaginary ton"),
                             ("grade_text", "unprinted grade"), ("side", "unexpected side")):
            got = copy.deepcopy(self.gold)
            got["reports"][0]["rows"][0][field] = value
            scores = replay.quality(self.gold, got)
            self.assertEqual(scores["verified_rows"], 23)
            self.assertEqual(scores["missed_rows"], 1)
            self.assertEqual(scores["extra_rows"], 1)
        self.assertEqual(replay.quality(self.gold, {"reports": []})["matched_local_reports"], 0)

    def test_fixture_suite_reference_and_meter_edges(self):
        total = Counter()
        for tid in replay.CASES:
            self.assertTrue((replay.KIT / f"{tid}.json").exists())
            gold = read(replay.GOLD / f"{tid}.json")
            total.update(replay.quality(gold, gold))
        self.assertEqual(total["verified_rows"], 126)
        before = {"seven_day": {"resets_at": "tomorrow", "used_pct": 12}}
        after = {"seven_day": {"resets_at": "tomorrow", "used_pct": 14}}
        self.assertEqual(replay.delta(before, after, 50)["seven_day"]["points_per_100_verified_rows"], 4)
        after["seven_day"]["resets_at"] = "next week"
        self.assertFalse(replay.delta(before, after, 50))

    def test_model_catalog_matrix(self):
        catalog = [{"model": "gpt-6.1-sol", "inputModalities": ["image"], "supportedReasoningEfforts":
                    [{"reasoningEffort": "low"}, {"reasoningEffort": "medium"}]},
                   {"model": "gpt-no-vision", "inputModalities": ["text"]},
                   {"model": "other-provider"}]
        self.assertEqual(sweep.matrix(catalog)[0]["effort"], "medium")
        self.assertEqual(len(sweep.matrix(catalog, True)), 3)
        self.assertEqual(sweep.matrix(catalog)[1]["skipped"], "catalog lacks image input")


class FeederTests(Fixture):
    # Keep feeder tests separate but use the same real checked issue fixture.
    def setUp(self):
        super().setUp()
        self.who = "Unit test only"
        env = patch.dict(os.environ, {"MARKET_FEED_DIR": str(self.work / "feed")})
        env.start()
        self.addCleanup(env.stop)
        self.d = feeder.sdir(self.who)
        self.out = self.work / "out"
        self.out.mkdir()
        write(self.out / "issue.json", self.gold)
        self.item = {"task_id": self.tid, "params_file": str(self.params),
                     "workdir": str(self.work), "regions": 2}
        self.next_item = {**self.item, "task_id": "second"}
        feeder.save(self.d, {"handed": {}, "ready": [self.item, self.next_item], "finished": [],
                             "width": 1, "stopping": False, "done": False, "empty_done": 0})

    def args(self, **kw):
        return SimpleNamespace(**{"id": self.tid, "who": self.who, "notes": "", "tokens": 0,
                                  "next": True, "wait": 0, **kw})

    def handoff_legacy(self):
        feeder.cmd_next(SimpleNamespace(who=self.who, one=True, wait=0))

    def test_finish_next_validation_and_push_failures_keep_current(self):
        self.handoff_legacy()
        invalid = copy.deepcopy(self.gold)
        invalid["reports"][0]["bbox"] = ["x", "y", "z", "w"]
        write(self.out / "issue.json", invalid)
        with patch.object(feeder, "q") as q:
            with self.assertRaisesRegex(SystemExit, "FIX NEEDED"):
                feeder.cmd_finish(self.args())
            q.assert_not_called()
        write(self.out / "issue.json", self.gold)
        with patch.object(feeder, "q", return_value=CompletedProcess([], 1, "", "network")):
            with self.assertRaisesRegex(SystemExit, "done failed"):
                feeder.cmd_finish(self.args())
        self.assertIn(self.tid, feeder.load(self.d)["handed"])
        self.assertEqual(feeder.load(self.d)["ready"], [self.next_item])

    def test_finish_next_success_and_duplicate_protection(self):
        self.handoff_legacy()
        with patch.object(feeder, "q", return_value=CompletedProcess([], 0, "", "")) as q:
            feeder.cmd_finish(self.args())
            with self.assertRaisesRegex(SystemExit, "already be done"):
                feeder.cmd_finish(self.args())
            q.assert_called_once()
        self.assertIn("second", feeder.load(self.d)["handed"])
        self.assertEqual(feeder.load(self.d)["finished"], [self.tid])

    def test_lane_restart_resumes_lease(self):
        item = feeder.take_owned(self.d, "lane-1")
        self.assertEqual(item, feeder.take_owned(self.d, "lane-1"))
        self.assertEqual(feeder.take_owned(self.d, "lane-2")["task_id"], "second")
        with patch.object(feeder, "q") as q:
            with self.assertRaises(SystemExit):
                feeder.cmd_finish(self.args(owner="lane-2"))
            q.assert_not_called()

    def test_empty_issue_still_finishes_without_images(self):
        write(self.reg, {"issue": self.tid, "regions": [], "pages_without_ocr": []})
        stub = {**self.gold, "reports": [], "pages_checked": []}
        write(self.out / "issue.json", stub)
        state = feeder.load(self.d)
        state["ready"] = []
        feeder.save(self.d, state)
        reply = {"tasks": [{"claimed": self.tid, "params": {"params_file": str(self.params),
                                                             "workdir": str(self.work)}}]}
        def q(cmd, *args):
            return CompletedProcess([], 0, json.dumps(reply) if cmd == "claim" else "", "")
        with patch.object(feeder, "q", side_effect=q) as queue, \
             patch.object(feeder, "bulk_record", return_value=None), \
             patch.object(feeder, "page_filter", side_effect=lambda _, reg: reg), \
             patch.object(feeder.subprocess, "run", return_value=CompletedProcess([], 0, "", "")):
            feeder.fill(self.who, "", self.d, [], prefetch=True)
        self.assertEqual([c.args[0] for c in queue.call_args_list], ["claim", "done-many"])
        self.assertFalse(self.requests)
        self.assertEqual(feeder.load(self.d)["empty_done"], 1)

    def test_managed_restart_reuses_validated_result_without_another_read(self):
        state = feeder.load(self.d)
        state["ready"] = [self.item]
        feeder.save(self.d, state)
        stage = self.work / "reader-stage"
        stage.mkdir()
        a = SimpleNamespace(who=self.who, lane="1", cmd="codex", issues_per_run=1)

        def fake_read(cmd, flags, params, work, observer):
            observer({"input_tokens": 800, "output_tokens": 400})
            return "one validated response"

        with patch.object(reader, "cli_setup", return_value=[]), \
             patch.object(reader, "run_read", side_effect=fake_read) as model, \
             patch.object(feeder, "q", side_effect=[CompletedProcess([], 1, "", "failed"),
                                                    CompletedProcess([], 0, "", "")]) as q:
            with self.assertRaisesRegex(SystemExit, "done failed"):
                reader.managed(a)
            self.assertEqual(reader.managed(a), 0)
            self.assertEqual(model.call_count, 1)
            self.assertEqual(q.call_count, 2)
        self.assertEqual(read(stage / "validated.json")["tokens"], 1200)
        self.assertEqual(feeder.load(self.d)["finished"], [self.tid])

    def test_queue_transport_retry_finishes_same_issue(self):
        state = feeder.load(self.d)
        state["ready"] = [self.item]
        feeder.save(self.d, state)
        (self.work / "reader-stage").mkdir()
        a = SimpleNamespace(who=self.who, lane="1", cmd="codex", issues_per_run=1)
        with patch.object(reader, "cli_setup", return_value=[]), \
             patch.object(reader, "run_read", return_value="validated") as model, \
             patch.object(feeder, "q", side_effect=[CompletedProcess([], 1, "", "connection reset"),
                                                    CompletedProcess([], 0, "", "")]) as q, \
             patch.object(reader.time, "sleep") as pause:
            self.assertEqual(reader.managed(a), 0)
            self.assertEqual(model.call_count, 1)
            self.assertEqual(q.call_count, 2)
            pause.assert_called_once_with(5)
        self.assertEqual(feeder.load(self.d)["finished"], [self.tid])

    def test_queue_ack_is_idempotent_and_conflict_fails_closed(self):
        q = replay.module(replay.ROOT / "scripts/queue.py")
        wt = self.work / "fake-remote"
        result = wt / "results/market_local" / self.tid
        result.mkdir(parents=True)
        done = wt / "done"
        done.mkdir()
        write(result / "issue.json", self.gold)
        write(done / f"{self.tid}.json", {"who": self.who})
        args = SimpleNamespace(who=self.who, id=self.tid, results=str(self.out))
        with patch.object(q, "WT", wt), patch.object(q, "ensure_worktree"), \
             patch.object(q, "own_claim", return_value={"type": "market_local"}), \
             patch.object(q, "push_change") as push:
            q.cmd_done(args)
            write(self.out / "issue.json", {**self.gold, "notes": "not the acknowledged content"})
            with self.assertRaisesRegex(SystemExit, "refusing overwrite"):
                q.cmd_done(args)
            push.assert_not_called()
        self.assertEqual(read(result / "issue.json"), self.gold)

    def test_prefetch_before_ready(self):
        write(self.reg, {"issue": self.tid, "regions": self.regions, "pages_without_ocr": [3]})
        s = feeder.load(self.d)
        s["ready"] = []
        feeder.save(self.d, s)
        reply = {"tasks": [{"claimed": self.tid, "params": {"params_file": str(self.params),
                                                             "workdir": str(self.work)}}]}
        with patch.object(feeder, "q", return_value=CompletedProcess([], 0, json.dumps(reply), "")), \
             patch.object(feeder, "bulk_record", return_value=None), \
             patch.object(feeder.subprocess, "run", return_value=CompletedProcess([], 0, "", "")), \
             patch.object(feeder, "page_filter", side_effect=lambda _, reg: reg):
            feeder.fill(self.who, "", self.d, [], prefetch=True)
        self.assertEqual(len(self.requests), 3)
        self.assertEqual(feeder.load(self.d)["ready"][0]["task_id"], self.tid)


if __name__ == "__main__":
    unittest.main()

