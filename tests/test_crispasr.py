import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from computecheck.crispasr import PINS, build, decode, digest, measure, source


def handle(count):
    """Protocol examples for parser tests only. Live checks use actual binaries."""
    return dict(status=0, arithmetic=True, tasks=[[i, count, 100 + i] for i in range(count)])


def payload(*handles, mode="auto", requested=3):
    return json.dumps(dict(mode=mode, requested=requested, handles=handles))


class ProtocolTests(unittest.TestCase):
    def test_incomplete_extracted_cache_cannot_impersonate_a_verified_pin(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            project, rev, _ = PINS["before"]
            (work / "downloads").mkdir()
            archive = work / "downloads" / f"{rev}.tar.gz"
            archive.write_bytes(b"test archive")
            (work / rev).mkdir()
            (work / rev / "extra.cpp").write_text("unexpected")
            with patch.dict(PINS, before=(project, rev, digest(archive))):
                with self.assertRaisesRegex(ValueError, "source tree"):
                    source(work, "before")

    def test_last_handle_is_the_primary_not_the_first(self):
        for first, last in [(3, 4), (4, 3)]:
            data = payload(handle(first), handle(last))
            self.assertEqual(decode(data, "auto", 3)["observed"], last)

    def test_rejects_missing_or_extra_handles_and_wrong_mode(self):
        bad = [payload(), payload(handle(3)), payload(handle(1), handle(2), handle(3)),
               payload(handle(4), handle(3), mode="cpu"),
               payload(handle(4), handle(3), requested=1)]
        for s in bad:
            with self.assertRaises(ValueError):
                decode(s, "auto", 3)
        with self.assertRaises(ValueError):
            decode(payload(handle(3), handle(4), mode="cpu"), "cpu", 3)

    def test_refuses_invalid_tasks_and_failed_graphs(self):
        bad_tasks = [[], [[0, 2, 99]], [[0, 2, 38], [0, 2, 54]],
                     [[0, 2, 38], [1, 2, 38]], [[0, 1, 12], [1, 2, 13]],
                     [[0, True, 1]], [[0, 1, 0]], [[0, 1]]]
        bad = [dict(handle(1), tasks=t) for t in bad_tasks]
        bad += [dict(handle(3), arithmetic=False), dict(handle(3), status=1), {}, None]
        for obj in bad:
            with self.subTest(obj=obj), self.assertRaises(ValueError):
                decode(payload(handle(4), obj), "auto", 3)

    def test_malformed_output_is_not_a_result(self):
        for data in ("", "not json", "{}", "[]", '{"handles":null}'):
            with self.assertRaises(ValueError):
                decode(data, "cpu", 3)

    def test_corrupt_archive_never_reaches_compilation(self):
        with tempfile.TemporaryDirectory() as d:
            downloads = Path(d) / "downloads"
            downloads.mkdir()
            (downloads / ("1d447874d9d67e5938875db848feaf44797a4101.tar.gz")).write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                source(Path(d), "before")


@unittest.skipUnless(os.environ.get("COMPUTECHECK_LIVE") == "1", "opt in to native compilation")
class NativeTests(unittest.TestCase):
    def test_primary_changes_while_explicit_cpu_remains_correct(self):
        workspace = Path(os.environ.get("COMPUTECHECK_WORK", ".computecheck"))
        bins = build(workspace, 2)
        for side, count in (("before", 4), ("after", 3)):
            auto = measure(bins[side], "auto", 3)
            self.assertEqual(auto["observed"], count)
            self.assertEqual([len(h["tasks"]) for h in auto["handles"]],
                             [3, 4] if side == "before" else [4, 3])
            self.assertEqual(measure(bins[side], "cpu", 3)["observed"], 3)
