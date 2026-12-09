"""Offline tests: python3 -m unittest discover -s scripts/experiments -p test_openai_readers.py"""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import openai_readers as r


def meter(short=20, week=30, reset="same"):
    return {"five_hour": {"used_pct": short, "resets_at": reset},
            "seven_day": {"used_pct": week, "resets_at": reset}}


class BenchmarkTest(unittest.TestCase):
    def test_guard(self):
        self.assertIsNone(r.guard(meter(), meter(21, 31), 15))
        self.assertEqual(r.guard(meter(), meter(21, 45), 15), "Weekly budget reached")
        self.assertEqual(r.guard(meter(), meter(99, 31), 15), "5-hour limit reached")
        self.assertIsNotNone(r.guard(meter(), meter(reset="changed"), 15))
        self.assertIsNotNone(r.guard(meter(), None, 15))

    def test_weekly_only_meter(self):
        before = {"seven_day": meter()["seven_day"]}
        after = {"seven_day": meter(20, 31)["seven_day"]}
        self.assertIsNone(r.guard(before, after, 15))
        self.assertIsNone(r.guard(meter(), after, 15))

    def test_alignment(self):
        targets = [{"key": "wheat|spring", "val": "1 1/2 to 2 c"},
                   {"key": "eggs|", "val": "2?"}]
        rows = [{"key": "wheatspring|", "val": "1½@2¢", "bucket": "local"},
                {"key": "eggs|", "val": "23", "bucket": "local"},
                {"key": "oats|", "val": "30", "bucket": "nonlocal"}]
        score = r.align(targets, rows)
        self.assertEqual((score["matched"], score["differ"], score["missed"], score["extra"]), (1, 1, 0, 0))
        self.assertEqual(score["doubtful_filled"], 1)
        self.assertEqual(score["nonlocal_rows"], 1)

    def test_screen_batch_and_deferred_retry(self):
        def fake(model, effort, structure, tid, item, attempt, *args):
            return ("bad" if tid == r.SCREEN[0] and attempt == 1 else "P\t1"), dict(returncode=0)

        args = type("Args", (), dict(only=None, screen=True, model="fake",
                                     effort="low", structure="single", budget=15, rep=1))
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(r, "RUNS", Path(d)),
            patch.object(r.nc, "parts", return_value=("prompt", [])),
            patch.object(r, "codex_probe", return_value=meter()),
            patch.object(r, "errors", side_effect=lambda text, _: ["invalid"] if text == "bad" else []),
            patch.object(r, "codex", side_effect=fake),
        ):
            r.run(args)
            records = [json.loads(p.read_text()) for p in Path(d).glob("*/*/result.json")]
            self.assertTrue(all(o["done"] and not o["invalid"] for o in records))
            self.assertEqual(sorted(len(o["attempts"]) for o in records), [1, 1, 2])
            snapshot, = Path(d).glob("*/meter-*.json")
            self.assertCountEqual(json.loads(snapshot.read_text())["ids"], r.SCREEN)

    def test_retry_and_resume(self):
        calls = []

        def fake(*args):
            calls.append(args)
            return ("bad" if args[5] == 1 else "P\t1"), dict(returncode=0)

        args = type("Args", (), dict(only=["test"], screen=False, model="fake",
                                     effort="low", structure="single", budget=15, rep=1))
        with (
            tempfile.TemporaryDirectory() as d,
            patch.object(r, "RUNS", Path(d)),
            patch.object(r.nc, "parts", return_value=("prompt", [])),
            patch.object(r, "codex_probe", return_value=meter()),
            patch.object(r, "errors", side_effect=lambda text, _: ["invalid"] if text == "bad" else []),
            patch.object(r, "codex", side_effect=fake),
        ):
            r.run(args)
            r.run(args)
            record = json.loads(next(Path(d).glob("*/*/result.json")).read_text())
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1][-2:], ("bad", ["invalid"]))
        self.assertTrue(record["done"])
        self.assertFalse(record["invalid"])


if __name__ == "__main__":
    unittest.main()
