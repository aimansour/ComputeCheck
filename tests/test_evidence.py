"""Independent acceptance checks. No imports from the producer."""

import itertools
import json
import math
import os
from pathlib import Path
import unittest

PINS = {
    "before": "1d447874d9d67e5938875db848feaf44797a4101",
    "after": "c4ade0fd565b02de066645358c04f9933e9b1fb7",
    "ggml": "b2c04a757044b418009c9ec7b36485429f0b714e",
}


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        default = Path(__file__).resolve().parents[1] / "evidence" / "reference.json"
        cls.report = json.loads(Path(os.environ.get("COMPUTECHECK_REPORT", default)).read_text())

    def test_provenance_and_time(self):
        data = self.report
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["experiment"], "crispasr-706")
        self.assertEqual(data["command"], "reproduce")
        self.assertEqual(data["result"], "reproduced")
        for side, commit in PINS.items():
            self.assertEqual(data["sources"][side]["commit"], commit)
            self.assertRegex(data["sources"][side]["archive_sha256"], r"^[a-f0-9]{64}$")
        for rev in ("before", "after"):
            self.assertRegex(data["binary_sha256"][rev], r"^[a-f0-9]{64}$")
        self.assertNotEqual(data["binary_sha256"]["before"], data["binary_sha256"]["after"])
        self.assertTrue(data["environment"]["compiler"])
        self.assertGreater(data["environment"]["allowed_logical_cpus"], 0)
        times = [t["seconds"] for c in data["cases"] for t in c["trials"]]
        for seconds in times + [data["setup_seconds"], data["probe_seconds"]]:
            self.assertTrue(math.isfinite(seconds) and seconds > 0)
        self.assertGreaterEqual(data["probe_seconds"], sum(times))

    def test_all_48_trials_and_72_graphs(self):
        data = self.report
        self.assertEqual(data["repeats"], 3)
        remaining = set(itertools.product(("before", "after"), ("auto", "cpu"), (1, 3, 8, 0)))
        graphs = 0
        for case in data["cases"]:
            rev, mode, n = case["revision"], case["mode"], case["requested"]
            remaining.remove((rev, mode, n))
            expected = n or 4
            self.assertEqual(case["expected"], expected)
            counts = [expected]
            if mode == "auto":
                counts = [expected, 4] if rev == "before" else [4, expected]
            self.assertEqual(case["status"], "match" if counts[-1] == expected else "mismatch")
            self.assertEqual(len(case["trials"]), 3)
            for trial in case["trials"]:
                self.assertEqual(trial["observed"], counts[-1])
                self.assertEqual(len(trial["handles"]), len(counts))
                for handle, count in zip(trial["handles"], counts):
                    graphs += 1
                    self.assertEqual(handle["status"], 0)
                    self.assertIs(handle["arithmetic"], True)
                    tasks = handle["tasks"]
                    self.assertEqual(sorted(t[0] for t in tasks), list(range(count)))
                    self.assertEqual({t[1] for t in tasks}, {count})
                    self.assertEqual(len({t[2] for t in tasks}), count)
                    self.assertTrue(all(type(t[2]) is int and t[2] > 0 for t in tasks))
        self.assertFalse(remaining)
        self.assertEqual(graphs, 72)
