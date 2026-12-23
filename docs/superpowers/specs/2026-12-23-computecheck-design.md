# ComputeCheck 0.1 design

## What a reviewer should be able to do

Run `python3 -m computecheck reproduce` in a clean checkout on a Linux CPU, including Ubuntu on WSL2. See one real regression, its fix, and a control that works in both revisions. Read the observations as plain text or inspect the same evidence in JSON. No paid account, GPU, model weights, prebuilt probe or bundled measurements should be needed.

The first case is [CrispASR #706](https://github.com/CrispStrobe/CrispASR/pull/706). The Cohere v2 initializer configured one CPU handle and could select a different one with the default worker count. Both handles exist on the affected path. Observing the setter, process thread count or elapsed time alone would miss the distinction.

## Approaches

* Choose the approved weight-free path. Compile both versions and use the upstream lifetime invariant to exercise the final CPU backend with a small, checked graph. This isolates the worker setting and makes the experiment portable to constrained runners.
* A full transcription replay also evaluates end-to-end performance, but requires weights, licensed audio and timing controls. Defer it. This probe makes no claim about transcription speed.
* A log parser or simulated backend is quick to demo but cannot demonstrate a fault in execution. Reject it as evidence.

## Experiment contract

1. Pin the merged fix `c4ade0fd565b02de066645358c04f9933e9b1fb7`, its direct parent `1d447874d9d67e5938875db848feaf44797a4101` and their shared ggml revision `b2c04a757044b418009c9ec7b36485429f0b714e`. Use unchanged engine sources. Keep generated files out of Git.
2. Use identical build settings and probe code with both versions. Request 1, 3 and 8 workers through automatic selection on a CPU-only build and through explicit CPU selection. Include a default-count case as a negative control. Repeat the trials.
3. Let the real initializer reach model loading with a deliberately absent file. In these revisions cleanup frees the primary CPU last. Observe the CPU handles at release, execute a ggml operation, check its arithmetic and count participating native threads. Require evidence that the path was exercised. Record discarded handles to make an incorrect choice of handle auditable.
4. Compare observed and expected workers without using revision labels to make the diagnosis. A valid reproduction requires the specific historical signature on the parent, correct explicit CPU controls, and no mismatch on the fix. Missing, inconsistent, failed or incomplete evidence must never count as a clean run.
5. Record the toolchain, pinned inputs, settings, per-trial observations and elapsed setup and probe times. Measure wall time separately from any prospective savings. A nonzero exit signals failed acceptance or an operational error. Support scanning one side for use as a preflight gate.

## Components and limits

Python owns the CLI, build orchestration, decision logic, reporting and exit codes. A small native adapter is needed to observe the C++ backend itself. Keep the adapter-specific validity rules out of the shared comparison logic. Reports must use labeled lines, meaningful errors, stable keys and no dependence on color. Make the published reference results traceable to actual runs. No reading those results in the execution path.

GitHub Actions runs fast software tests and the real reproduction from a fresh checkout. The English README includes prerequisites, a single launch command, observations, limitations, and links to the evidence. This is a public open-source project. The application text and personal grant materials stay outside the repository.

LocalAI, llama.cpp and GPU telemetry are later adapters. Each needs an independent observation and positive and negative controls appropriate to its hardware. Do not equate worker participation with physical core occupancy, utilization, overall efficiency, or time saved. The builder may choose build caching, packaging, filenames and test layout within these constraints.
