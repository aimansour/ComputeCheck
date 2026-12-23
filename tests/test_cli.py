from contextlib import redirect_stderr, redirect_stdout
from http.client import IncompleteRead
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from computecheck.__main__ import main
from computecheck.experiment import decide


def invoke(*args, **environment):
    return subprocess.run([sys.executable, "-m", "computecheck", *args],
                          env={**os.environ, **environment}, capture_output=True,
                          text=True, timeout=1200)


def matrix():
    """Small decision fixtures. Only integration tests run the detector."""
    cases = []
    for rev in ("before", "after"):
        for mode in ("auto", "cpu"):
            for n in (1, 3, 8, 0):
                expected = n or 4
                counts = [expected]
                if mode == "auto":
                    counts = [expected, 4] if rev == "before" else [4, expected]
                trials = [dict(observed=counts[-1], handles=[dict(tasks=range(k)) for k in counts])
                          for _ in range(3)]
                cases.append(dict(revision=rev, mode=mode, requested=n, trials=trials))
    return cases


class DecisionTests(unittest.TestCase):
    def test_unstable_discarded_cpu_is_inconclusive_despite_stable_primary(self):
        cases = matrix()
        cases[1]["trials"][0]["handles"][0]["tasks"] = [0]
        self.assertEqual(decide(cases, None, 3), "inconclusive")
        self.assertEqual(cases[1]["status"], "mismatch")

    def test_unexpected_stable_discarded_cpu_refutes_historical_explanation(self):
        cases = matrix()
        for trial in cases[9]["trials"]:
            trial["handles"][0]["tasks"] = [0]
        self.assertEqual(decide(cases, None, 3), "not_reproduced")
        self.assertEqual(cases[9]["status"], "match")

    def test_requires_every_case_once(self):
        cases = matrix()
        for incomplete in [[], cases[1:], cases + cases[:1], cases[1:] + cases[-1:]]:
            self.assertEqual(decide(incomplete, None, 3), "inconclusive")

    def test_missing_or_conflicting_trials_override_other_findings(self):
        cases = matrix()
        cases[-1]["trials"][0]["observed"] = 2
        self.assertEqual(decide(cases, None, 3), "inconclusive")
        cases[-1]["trials"].pop(0)
        self.assertEqual(decide(cases, None, 3), "inconclusive")

    def test_reproducing_and_checking_have_different_contracts(self):
        self.assertEqual(decide(matrix(), None, 3), "reproduced")
        self.assertEqual(decide(matrix()[:8], "before", 3), "mismatch")
        self.assertEqual(decide(matrix()[8:], "after", 3), "match")

    def test_wrong_signature_control_or_fix_invalidates_reproduction(self):
        for i, count in ((0, 6), (3, 3), (6, 4), (8, 4), (15, 8)):
            cases = matrix()
            for trial in cases[i]["trials"]:
                trial["observed"] = count
            self.assertEqual(decide(cases, None, 3), "not_reproduced")

    def test_clean_parent_is_good_for_check_but_fails_reproduction(self):
        cases = matrix()
        for row in cases[:3]:
            for trial in row["trials"]:
                trial["observed"] = row["requested"]
        self.assertEqual(decide(cases, None, 3), "not_reproduced")
        self.assertEqual(decide(cases[:8], "before", 3), "match")


class CommandTests(unittest.TestCase):
    def test_interrupted_download_is_inconclusive(self):
        out, err = io.StringIO(), io.StringIO()
        with (tempfile.TemporaryDirectory() as tmp,
              patch.dict(os.environ, COMPUTECHECK_WORK=tmp),
              patch.object(sys, "argv", ["computecheck", "reproduce", "--format", "json"]),
              patch("shutil.which", return_value="cmake"),
              patch("urllib.request.urlopen") as download,
              redirect_stdout(out), redirect_stderr(err)):
            stream = download.return_value.__enter__.return_value
            stream.read.side_effect = IncompleteRead(b"part")
            self.assertEqual(main(), 2)
            self.assertFalse(list((Path(tmp) / "downloads").iterdir()))
        self.assertEqual(json.loads(out.getvalue())["result"], "inconclusive")
        self.assertIn("download", err.getvalue().lower())
        self.assertNotIn("Traceback", err.getvalue())

    def test_unavailable_build_tool_returns_inconclusive_json(self):
        p = invoke("reproduce", "--format", "json", PATH="")
        self.assertEqual(p.returncode, 2)
        self.assertEqual(json.loads(p.stdout)["result"], "inconclusive")
        self.assertIn("CMake", p.stderr)
        self.assertNotIn("Traceback", p.stderr)

    def test_invalid_options_cannot_pass(self):
        for args in (("check",), ("reproduce", "--repeats", "0"), ("check", "--revision", "x"),
                     ("reproduce", "--jobs", "-1")):
            self.assertEqual(invoke(*args).returncode, 2)


@unittest.skipUnless(os.environ.get("COMPUTECHECK_LIVE") == "1", "requires a native toolchain")
class LiveCommandTests(unittest.TestCase):
    def test_text_and_json_describe_the_same_trials(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "results" / "run.json"
            run = invoke("reproduce", "--output", str(path))
            self.assertEqual(run.returncode, 0, run.stderr)
            data = json.loads(path.read_text())
            self.assertEqual(data["result"], "reproduced")
            self.assertEqual(len(data["cases"]), 16)
            self.assertEqual(data["repeats"], 3)
            self.assertNotIn("\x1b", run.stdout)
            self.assertIn("Reproduced", run.stdout)
            for c in data["cases"]:
                observed = ", ".join(str(t["observed"]) for t in c["trials"])
                expected = (f"{c['revision']}, {c['mode']}. Requested {c['requested']}. "
                            f"Expected {c['expected']}. Observed {observed}. {c['status']}.")
                self.assertIn(expected, run.stdout)
            for key in ("compiler", "cmake", "cpu"):
                self.assertTrue(data["environment"][key])

    def test_both_revision_gates_measure_on_demand(self):
        for rev, code, result in (("before", 1, "mismatch"), ("after", 0, "match")):
            p = invoke("check", "--revision", rev, "--format", "json", "--repeats", "2")
            self.assertEqual(p.returncode, code, p.stderr)
            report = json.loads(p.stdout)
            self.assertEqual(report["result"], result)
            self.assertEqual(len(report["cases"]), 8)
            self.assertEqual(report["repeats"], 2)
            self.assertEqual({c["revision"] for c in report["cases"]}, {rev})
            self.assertTrue(all(len(c["trials"]) == 2 for c in report["cases"]))
