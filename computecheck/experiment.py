"""Run the CrispASR case. Keep the historical assertion separate from detection."""

from datetime import datetime, timezone
from itertools import product
import os
from pathlib import Path
import platform
from time import perf_counter

from . import crispasr
from .core import assess


def conditions(revision: str | None):
    sides = (revision,) if revision else ("before", "after")
    return product(sides, ("auto", "cpu"), (1, 3, 8, 0))


def decide(cases: list[dict], revision: str | None, repeats: int) -> str:
    """Annotate rows with independent decisions, then check the selected contract."""
    remaining = set(conditions(revision))
    mismatches = {}
    control_failed = False
    incomplete = False
    for case in cases:
        key = (case["revision"], case["mode"], case["requested"])
        if key not in remaining:
            return "inconclusive"
        remaining.remove(key)
        expected = case["expected"] = case["requested"] or 4
        counts = [t["observed"] for t in case["trials"]]
        status = case["status"] = assess(expected, counts, repeats)
        if status == "inconclusive":
            incomplete = True
        if status == "mismatch":
            mismatches[key] = counts[0]
        # The first handle is a separate control for the historical explanation.
        # It cannot change the primary worker-setting decision.
        if case["mode"] == "auto":
            other = [len(t["handles"][0]["tasks"]) for t in case["trials"]]
            target = expected if case["revision"] == "before" else 4
            control = assess(target, other, repeats)
            if control == "inconclusive":
                incomplete = True
            if control == "mismatch":
                control_failed = True
            if control != "match":
                case["control_issue"] = (f"First CPU handle expected {target}. "
                                         f"Observed {', '.join(map(str, other))}. {control}.")
    if remaining or incomplete:
        return "inconclusive"
    if revision:
        return "mismatch" if mismatches else "match"
    historical = {("before", "auto", n): 4 for n in (1, 3, 8)}
    return "reproduced" if mismatches == historical and not control_failed else "not_reproduced"


def environment(work: Path) -> dict:
    compiler, cmake = (work / "build" / "toolchain.txt").read_text().splitlines()
    cpu = platform.machine()
    if Path("/proc/cpuinfo").is_file():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.partition(":")[2].strip()
                break
    return {
        "system": f"{platform.system()} {platform.release()}",
        "architecture": platform.machine(),
        "cpu": cpu,
        "allowed_logical_cpus": len(os.sched_getaffinity(0)),
        "python": platform.python_version(),
        "compiler": compiler,
        "cmake": cmake,
    }


def run(work: Path, jobs: int, repeats: int, revision: str | None) -> dict:
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    start = perf_counter()
    binaries = crispasr.build(work, jobs)
    setup_seconds = perf_counter() - start
    cases = []
    start = perf_counter()
    for side, mode, requested in conditions(revision):
        trials = []
        for _ in range(repeats):
            trial_start = perf_counter()
            trial = crispasr.measure(binaries[side], mode, requested)
            trial["seconds"] = perf_counter() - trial_start
            trials.append(trial)
        cases.append(dict(revision=side, mode=mode, requested=requested, trials=trials))
    probe_seconds = perf_counter() - start
    return {
        "schema_version": 1,
        "experiment": "crispasr-706",
        "command": "check" if revision else "reproduce",
        "revision": revision,
        "result": decide(cases, revision, repeats),
        "started_utc": started,
        "environment": environment(work),
        "sources": {
            key: dict(repository=f"CrispStrobe/{repo}", commit=commit, archive_sha256=sha)
            for key, (repo, commit, sha) in crispasr.PINS.items()
        },
        "binary_sha256": {side: crispasr.digest(path) for side, path in binaries.items()},
        "jobs": jobs,
        "repeats": repeats,
        "setup_seconds": setup_seconds,
        "probe_seconds": probe_seconds,
        "cases": cases,
    }
