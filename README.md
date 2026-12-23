# ComputeCheck

[![Build, reproduce and verify](https://github.com/aimansour/ComputeCheck/actions/workflows/check.yml/badge.svg)](https://github.com/aimansour/ComputeCheck/actions/workflows/check.yml)
[Read the measured output](evidence/reference.txt) · [Inspect the raw trials](evidence/reference.json) · [How the probe works](docs/method.md)

**Ask for one CPU worker and get four. Ask for eight and still get four.** The speech engine applies each setting to one CPU backend, then chooses a different one.

ComputeCheck is a Python CLI that checks an inference setting against work executed on the selected backend. Its first experiment reproduces a bug [I fixed in CrispASR #706](https://github.com/CrispStrobe/CrispASR/pull/706). It builds the original code and the repair, executes a small graph on each CPU handle and counts the Linux threads that actually perform the calculation.

## Run the experiment

From the repository root on Linux or WSL2, run one command.

```bash
python3 -m computecheck reproduce
```

The first run downloads about 72 MiB of pinned sources from GitHub, checks their SHA-256 digests and builds two CPU probes. It needs no GPU, model weights, audio, API key or Python dependencies outside the standard library.

<details>
<summary>Start from a clean Ubuntu machine</summary>

Use an x86-64 CPU with AVX2, FMA, F16C and BMI2 for the tested ggml configuration. The build requires Python 3.10+, CMake 3.18+, a C++17 compiler and a linker supporting GNU <code>--wrap</code>. On WSL2, use a directory on the Linux filesystem for faster builds.

```bash
sudo apt-get update
sudo apt-get install -y build-essential ca-certificates cmake git ninja-build python3
git clone https://github.com/aimansour/ComputeCheck.git
cd ComputeCheck
python3 -m computecheck reproduce
```

</details>

## What changed on the CPU

Each value below was observed in **all three trials** of that condition. A request of zero selects the engine default of four.

| Requested workers | Automatic, before | Automatic, after | Explicit CPU, before | Explicit CPU, after |
| --- | ---: | ---: | ---: | ---: |
| 1 | **4** | 1 | 1 | 1 |
| 3 | **4** | 3 | 3 | 3 |
| 8 | **4** | 8 | 8 | 8 |
| 0 (default) | 4 | 4 | 4 | 4 |

The clearest evidence comes from the request for three. Before the fix, three threads ran on the configured fallback and **four ran on the primary**. After the fix, CrispASR discarded the extra CPU and **three ran on the primary**. Explicit CPU selection worked throughout. The [method](docs/method.md) explains how the probe distinguishes these handles.

**Reference run.** A [clean checkout](https://github.com/aimansour/ComputeCheck/tree/273a423ddef06ca1f75a142c9ead42cbd1ccc32b) on Ubuntu 26.04.1 under WSL2 completed 16 conditions, 48 fresh processes and 72 checked graphs. Download and build took 111.386 seconds with two build jobs. All probes together took 0.611 seconds including process startup. The host exposed eight logical CPUs on an Intel Xeon E5-1620 v3 with Python 3.14.4, CMake 3.31.10 and GCC 15.2.0.

These times measure the cost of running this check. Thread participation alone cannot quantify transcription speed, physical core utilization or savings on a compute budget. The current experiment exercises backend selection before model loading. It does not transcribe audio.

## Use a result in automation

```bash
# Print labeled lines and save the same run, including raw observations.
python3 -m computecheck reproduce --output out/report.json

# Check one revision. The affected parent should exit 1 and the fix should exit 0.
python3 -m computecheck check --revision before
python3 -m computecheck check --revision after --format json
```

| Exit | Meaning |
| --- | --- |
| 0 | `reproduce` found exactly the historical mismatches and verified the fix and controls. `check` found a match in every case on the selected revision. |
| 1 | Measurements were stable, but the selected contract failed. A clean parent also fails the historical reproduction. |
| 2 | The evidence was inconclusive, the arguments were invalid or an operation failed. Check stderr and the build log. |

Plain text uses complete, labeled lines without color, terminal control codes or progress animations. With `--format json`, stdout carries the machine report and progress goes to stderr. Set `--repeats N` to change the three trials per condition or `--jobs N` to change the two parallel build jobs.

The default build directory is `.computecheck/`. Repeated calls reuse local build files and take new measurements. The compiler log is in `.computecheck/build.log`. Set `COMPUTECHECK_WORK` to a fresh directory to repeat the download and build independently. The CLI never reads the reference results.

## Verify or extend the experiment

```bash
# Decisions, parser errors, CLI failures and independent checks of the saved evidence
python3 -m unittest discover -s tests -v

# Include native builds, live CLI checks and verification of your own default report
COMPUTECHECK_LIVE=1 COMPUTECHECK_REPORT=out/report.json python3 -m unittest discover -s tests -v
```

[GitHub Actions](https://github.com/aimansour/ComputeCheck/actions/workflows/check.yml) builds from a fresh checkout on Ubuntu, repeats the measurements and validates the new evidence. Each replay uploads a `cpu-evidence` artifact containing text, JSON and a build log.

The [comparison rule](computecheck/core.py) accepts counts without knowing the engine or revision. The [CrispASR adapter](computecheck/crispasr.py) and [native observer](native/probe.cpp) establish what those counts mean. Contributions for LocalAI, llama.cpp and GPU execution are welcome. Each new case needs a real observation, a failing example and a control. See [extension points](docs/method.md#scope-and-extension-points) for the open questions.

## Sources and license

ComputeCheck is released under the [MIT License](LICENSE). The build downloads unmodified source files from both the [CrispASR parent](https://github.com/CrispStrobe/CrispASR/commit/1d447874d9d67e5938875db848feaf44797a4101) and [fix](https://github.com/CrispStrobe/CrispASR/commit/c4ade0fd565b02de066645358c04f9933e9b1fb7). Both link to the [same ggml revision](https://github.com/CrispStrobe/ggml/commit/b2c04a757044b418009c9ec7b36485429f0b714e). Upstream code retains the [CrispASR](https://github.com/CrispStrobe/CrispASR/blob/c4ade0fd565b02de066645358c04f9933e9b1fb7/LICENSE) and [ggml](https://github.com/CrispStrobe/ggml/blob/b2c04a757044b418009c9ec7b36485429f0b714e/LICENSE) licenses.
