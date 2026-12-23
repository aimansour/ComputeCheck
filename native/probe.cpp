// Linux-only observer for the Cohere v2 initializer in CrispASR #706.
// Each invocation owns one isolated initialization. See docs/method.md.
#include "cohere_v2.h"
#include "core/ggml_cpu_backend.h"
#include "ggml.h"
#include "ggml-backend.h"

#include <array>
#include <charconv>
#include <iostream>
#include <memory>
#include <mutex>
#include <string>
#include <sys/syscall.h>
#include <unistd.h>
#include <vector>

namespace {
struct Evidence {
    int status = -1;
    bool arithmetic = false;
    std::vector<std::array<long, 3>> tasks;
};

bool capturing = false;
bool unexpected_device = false;
std::vector<Evidence> handles;
std::mutex task_mutex;

void run_partition(ggml_tensor *out, const ggml_tensor *in, int index, int team, void *user) {
    auto &record = *static_cast<Evidence *>(user);
    if (index < 0 || team <= index || team > ggml_nelements(in)) return;
    {
        std::lock_guard<std::mutex> guard(task_mutex);
        record.tasks.push_back({index, team, syscall(SYS_gettid)});
    }
    auto *dst = static_cast<float *>(out->data);
    auto *src = static_cast<const float *>(in->data);
    for (int i = index; i < ggml_nelements(in); i += team) dst[i] = 3 * src[i] + 1;
}

Evidence exercise(ggml_backend_t cpu) {
    Evidence result;
    constexpr int size = 4096;
    ggml_init_params params{ggml_graph_overhead() + 4 * ggml_tensor_overhead() +
                            2 * size * sizeof(float) + 4096, nullptr, false};
    std::unique_ptr<ggml_context, decltype(&ggml_free)> ctx(ggml_init(params), ggml_free);
    if (!ctx) return result;
    auto *input = ggml_new_tensor_1d(ctx.get(), GGML_TYPE_F32, size);
    auto *output = ggml_map_custom1(ctx.get(), input, run_partition, GGML_N_TASKS_MAX, &result);
    auto *values = static_cast<float *>(output->data);
    for (int i = 0; i < size; ++i) {
        static_cast<float *>(input->data)[i] = static_cast<float>(i);
        values[i] = -1;
    }
    auto *graph = ggml_new_graph(ctx.get());
    ggml_build_forward_expand(graph, output);
    result.status = ggml_backend_graph_compute(cpu, graph);
    result.arithmetic = result.status == GGML_STATUS_SUCCESS;
    for (int i = 0; i < size; ++i)
        if (values[i] != 3 * i + 1) result.arithmetic = false;
    return result;
}

void emit(const Evidence &record) {
    std::cout << "{\"status\":" << record.status
              << ",\"arithmetic\":" << (record.arithmetic ? "true" : "false")
              << ",\"tasks\":[";
    bool first = true;
    for (const auto &t : record.tasks) {
        if (!first) std::cout << ',';
        std::cout << '[' << t[0] << ',' << t[1] << ',' << t[2] << ']';
        first = false;
    }
    std::cout << "]}";
}
} // namespace

extern "C" void __real_ggml_backend_free(ggml_backend_t);
extern "C" void __wrap_ggml_backend_free(ggml_backend_t backend) {
    if (capturing && backend) {
        if (core_cpu_backend::is_cpu(backend)) handles.push_back(exercise(backend));
        else unexpected_device = true;
    }
    __real_ggml_backend_free(backend);
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    const std::string mode = argv[1], value = argv[2];
    int requested = 0;
    const auto last = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), last, requested);
    if (parsed.ec != std::errc{} || parsed.ptr != last || requested < 0 || requested > 64 ||
        (mode != "cpu" && mode != "auto")) return 2;

    auto params = cohere_v2_context_default_params();
    params.use_gpu = mode == "auto"; // Real device selection, CPU-only build.
    params.n_threads = requested;
    capturing = true;
    // The caller runs us in an empty directory. Backend selection precedes file I/O.
    auto *ctx = cohere_v2_init_from_file("absent-model.gguf", params);
    capturing = false;
    if (ctx) {
        cohere_v2_free(ctx);
        return 3;
    }
    if (unexpected_device || handles.empty()) return 4;
    std::cout << "{\"mode\":\"" << mode << "\",\"requested\":" << requested << ",\"handles\":[";
    for (size_t i = 0; i < handles.size(); ++i) {
        if (i) std::cout << ',';
        emit(handles[i]);
    }
    std::cout << "]}\n";
}
