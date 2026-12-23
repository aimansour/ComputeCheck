# ComputeCheck CPU preflight implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Give reviewers a one-command CPU experiment that catches CrispASR #706 on its parent and verifies the repair.

**Architecture:** A Python adapter builds a single C++ probe against two upstream revisions with a shared ggml. The same decision function checks both sets of observations. A separate experiment contract decides whether the historical change was reproduced.

**Tech Stack:** Python 3.10+ standard library, Linux or WSL2, CMake, GNU C++17, GitHub Actions.

**Spec:** [Experiment design](../specs/2026-12-23-computecheck-design.md)

## Global constraints

* One command, `python3 -m computecheck reproduce`. No GPU, weights or advance installation of a Python package.
* Use all three revision IDs in the spec. Never edit the upstream sources or substitute recorded data for execution.
* Test 1, 3, 8 and the default requested as 0, in automatic and explicit CPU modes. Default to three repetitions.
* Plain English text and JSON must agree. Include measured setup and probe times. Exit 0 for a satisfied contract, 1 for valid contrary evidence, 2 for an inconclusive check or operational error.

## Review focus

1. A missing trial must not yield success.
2. Repeated observations that disagree must be inconclusive.
3. The discarded CPU may reflect the requested setting while the primary ignores it.
4. Fewer native threads than reported by a callback must invalidate a measurement.
5. A failed build must exit 2 without triggering a fabricated diagnosis.

---

### Task 1. Measurement contract

**Files:** `computecheck/core.py`, `computecheck/__init__.py`, `tests/test_core.py`.

**Interface:** `assess(expected: int, measurements: list[int], repeats: int) -> str`. Return `match`, `mismatch` or `inconclusive` from observed values alone.

- [ ] Test `assess(3, [4,4], 2) == "mismatch"`, `assess(4, [4,4], 2) == "match"` and incomplete, nonpositive, boolean or conflicting counts as inconclusive.
- [ ] Run `python3 -m unittest discover -s tests` and confirm failure on the missing module.
- [ ] Implement the decision function. Require complete, positive and stable integer measurements.
- [ ] Re-run the suite and require all tests to pass.
- [ ] Commit the core and tests by path.

### Task 2. Native measurement and adapter

**Files:** `native/probe.cpp`, `CMakeLists.txt`, `computecheck/crispasr.py`, `tests/test_crispasr.py`, `.gitignore`.

**Interface:** `build(work: Path, jobs: int) -> dict[str, Path]` maps before and after to executables. `measure(binary: Path, mode: str, requested: int) -> dict` returns validated evidence including `observed` and `handles`.

- [ ] Write checks for `[3,4] -> 4`, `[4,3] -> 3`, wrong handle count, invalid arithmetic, duplicate participation and malformed output. Add a live integration check for both binaries on the same host.
- [ ] Confirm the adapter and live cases fail before implementation.
- [ ] Pin source inputs and build the two CPU binaries. Wrap backend release. Check graph status, arithmetic, task indices, reported team size and distinct thread IDs. Require two handles for automatic selection and one for explicit CPU.
- [ ] Run the adapter tests and native probe. Require automatic 3 to produce 4 then 3, and explicit 3 to produce 3 on each.
- [ ] Commit the native code, adapter and checks by path.

### Task 3. Experiment, reports and CLI

**Files:** `computecheck/experiment.py`, `computecheck/report.py`, `computecheck/__main__.py`, `tests/test_cli.py`.

**Interface:** `python3 -m computecheck reproduce` verifies the historical pair. `python3 -m computecheck check --revision before|after` gates one revision. Accept `--format json`, `--output PATH`, `--jobs N` and `--repeats N`.

- [ ] Test missing records, an incorrect control, a fixed build with the wrong count, a clean parent, an interrupted build and text/JSON equivalence. Verify exit codes 0, 1 and 2.
- [ ] Run the suite and confirm failures for missing CLI behavior.
- [ ] Implement the full matrix, evaluate all cells with `assess` and require exactly the three historical mismatches in a successful reproduction. Record provenance, timings and every trial. Keep diagnostics on stderr.
- [ ] Run the full suite and both real single-revision checks. Expect 1 for before, 0 for after, and 0 for the pair.
- [ ] Commit the CLI and tests.

### Task 4. Independent reproduction and publication

**Files:** `.github/workflows/check.yml`, `README.md`, `LICENSE`, `evidence/`, `tests/test_evidence.py`.

- [ ] Write independent assertions for a complete report with all 16 conditions, raw trials, matching counts, pinned revisions and measured durations. Confirm failure without a report.
- [ ] Run from a clean build, verify the JSON and generate the accompanying text from that run. Add CI that exercises the live path without local caches.
- [ ] Document the exact environment, observations, scope, failure semantics, extension points and limits. Include the MIT license and attribution.
- [ ] Run all tests and review the complete branch. Publish the approved repository and verify a fresh hosted run in Actions. Distinguish the hosted result from the local measurements.
- [ ] Verify the public URL, clean tree, commit attribution, and absence of private inputs.
