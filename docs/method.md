# How a worker count becomes evidence

A useful check has to distinguish two CPU objects in the same process. Both can run valid graphs. Only one is the primary backend.

## Identify the primary

In the [parent initializer](https://github.com/CrispStrobe/CrispASR/blob/1d447874d9d67e5938875db848feaf44797a4101/src/cohere_v2.cpp#L2774-L2782), CrispASR configures a CPU backend with the requested count, or four when the request is zero. With device selection enabled, the selector can return another CPU backend. On this CPU-only build that second backend becomes primary and retains the ggml default.

The [fix](https://github.com/CrispStrobe/CrispASR/blob/c4ade0fd565b02de066645358c04f9933e9b1fb7/src/cohere_v2.cpp#L2774-L2785) immediately frees a second CPU and selects the configured one. Explicit CPU selection bypasses the selector in both revisions.

The probe invokes the real initializer in a new empty directory with a deliberately absent model. Selection has already happened by the time loading fails. The failure triggers cleanup. The [parent](https://github.com/CrispStrobe/CrispASR/blob/1d447874d9d67e5938875db848feaf44797a4101/src/cohere_v2.cpp#L2901-L2906) and [fix](https://github.com/CrispStrobe/CrispASR/blob/c4ade0fd565b02de066645358c04f9933e9b1fb7/src/cohere_v2.cpp#L2904-L2909) both release the primary last. This ordering is specific to these pins. Recheck it before changing either revision.

For a request of three, the [recorded run](../evidence/reference.json) contains these handle counts in release order.

- **Parent, automatic.** Three threads on the configured fallback. Four on the primary.
- **Fix, automatic.** Four threads on the discarded CPU. Three on the primary.
- **Explicit CPU, both revisions.** One handle, three threads.

An observer attached only to the configuration call would have reported three in all four cases.

## Exercise each handle

The [C++ probe](../native/probe.cpp) intercepts calls to ggml_backend_free using the linker's wrap facility. It executes a graph on each still-live CPU backend, then calls the real destructor. The observation point follows the approach of the [upstream regression test](https://github.com/CrispStrobe/CrispASR/blob/c4ade0fd565b02de066645358c04f9933e9b1fb7/tests/test-model-cpu-threads.cpp).

1. Supply 4,096 floats and request the maximum available team for a custom ggml operation. The requested worker count goes only to CrispASR. The callback never receives the expected count from ComputeCheck.
2. Each executing worker records its task index, team size and Linux thread ID. It processes its strided partition of the input, computing y = 3x + 1.
3. Check every output element and the graph status. Require a complete set of task indices, a consistent team size, and one distinct thread ID per task within that graph. IDs may recur in another graph.
4. Require two CPU handles in automatic mode and one in explicit mode. Take the final handle's participating thread count as the observation. A wrong handle count, unexpected device, failed graph, malformed payload or failed process invalidates the run.

Three fresh processes per condition yield 48 trials across 16 conditions. The 24 automatic trials each exercise two handles and the 24 explicit trials exercise one each, for 72 checked graphs.

## Read the report

The [adapter](../computecheck/crispasr.py) validates native evidence. The [decision function](../computecheck/core.py) compares stable positive counts with the expectation, without seeing a commit, engine name or device mode. The [experiment](../computecheck/experiment.py) checks the full matrix for missing or duplicate conditions. It then evaluates the single-revision or historical contract. Conflicting repetitions are inconclusive, even when two out of three agree.

The historical test checks the other CPU handle separately. Its count must match the requested setting on the parent and the ggml default on the fix. Variation between trials on either handle makes the result inconclusive. An unexpected but stable count on the first handle refutes the historical explanation while leaving the primary worker comparison intact.

Each version 1 JSON report records the build inputs, executable digests, environment and timings. Follow a measurement through these fields.

- In `cases`, select a revision, mode and requested count. Each entry includes the effective expectation and the decision.
- Each trial records elapsed seconds, the observed count and the CPU handles in release order. Each handle records status, arithmetic validation and the raw tasks.
- Each task is an array of three integers in the order [task index, team size, Linux thread ID]. Scheduling can change the order of these arrays.
- Setup time covers source preparation and compilation. Probe time covers the complete trial loop including process startup, temporary directories, graph execution and decoding. Both are elapsed times from a monotonic clock.

The adapter verifies the archive and a second SHA-256 digest covering the extracted source tree. The latter hashes one line per file in relative path order, with the file digest, two spaces, the relative path and a newline. This catches accidental edits even when the download is intact. Treat compiled objects and CMake state as a trusted local cache. For independent verification, use a new checkout or point COMPUTECHECK_WORK at a new empty directory. Expect the CPU model, kernel version, timings, binary digests and thread IDs to vary between runs.

## Scope and extension points

The test establishes participation in one parallel operation on the backend selected at initialization. It cannot establish simultaneous physical core occupancy, utilization during transcription, energy use, model accuracy or compute savings. A transcription benchmark would require model weights, inputs and separate performance controls.

An adapter for another runtime can reuse the positive-count comparison when its observation has the same meaning. Keep device-specific validity tests in the adapter, define controls and acceptance criteria separately, and store raw evidence alongside the summary.

- **LocalAI.** Connect a request to the backend process that serves it. Test a request-level override against an explicit server default.
- **llama.cpp.** Record the participants in a known graph for prompt processing and generation separately. These phases can have different thread settings.
- **GPU.** Establish which device executed a known operation using a device trace and a CPU-only control. A visible GPU or a successful allocation is insufficient evidence of execution.

These are future experiments. This release supports the pinned CrispASR CPU case only.
