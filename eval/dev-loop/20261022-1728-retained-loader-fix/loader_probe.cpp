// CPU reproduction of b11146's split normalization and upper_bound selection.
// The butler tests the arithmetic without asking the GPU to lift a finger.
#include <algorithm>
#include <cassert>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <vector>

int select_device(float free_bytes, bool explicit_single, int layer, int layers) {
    std::vector<float> splits{explicit_single ? 1.0f : free_bytes};
    float split_sum = 0.0f;
    for (size_t i = 0; i < splits.size(); ++i) {
        split_sum += splits[i];
        splits[i] = split_sum;
    }
    for (size_t i = 0; i < splits.size(); ++i) splits[i] /= split_sum;
    const int layer_gpu = std::upper_bound(splits.begin(), splits.end(), float(layer)/layers) - splits.begin();
    return std::vector<int>{0}.at(layer_gpu);
}

int main() {
    bool failed = false;
    try { select_device(0.0f, false, 0, 61); }
    catch (const std::out_of_range &) { failed = true; }
    assert(failed);
    int checks = 0;
    for (int layers : {5, 61}) {
        for (int layer = 0; layer < layers; ++layer) {
            assert(select_device(0.0f, true, layer, layers) == 0);
            for (float free_bytes : {1.0f, 1048576.0f, 2147483648.0f, 24000000000.0f}) {
                assert(select_device(free_bytes, false, layer, layers) == select_device(free_bytes, true, layer, layers));
                checks++;
            }
        }
    }
    std::cout << "{\"zero_free_auto_throws\":true,\"explicit_zero_free_all_layers_safe\":true,\"healthy_placement_comparisons\":" << checks << ",\"ready\":true}" << std::endl;
}
