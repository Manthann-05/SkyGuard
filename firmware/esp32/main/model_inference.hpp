#pragma once

#include <array>
#include <cstddef>

#include "esp_err.h"

struct L3ModelMetadata {
    std::array<float, 3> means;
    std::array<float, 3> stds;
    std::array<float, 3> channel_thresholds;
    float error_threshold;
    bool simulated;
    std::array<char, 64> version;
};

class L3Inference {
public:
    virtual ~L3Inference() = default;
    virtual esp_err_t infer(
        const std::array<float, 72>& normalized_input,
        std::array<float, 72>* normalized_output,
        double* elapsed_ms
    ) = 0;
    virtual const L3ModelMetadata& metadata() const = 0;
};

class L3Model final : public L3Inference {
public:
    esp_err_t initialize();
    esp_err_t infer(
        const std::array<float, 72>& normalized_input,
        std::array<float, 72>* normalized_output,
        double* elapsed_ms
    ) override;
    const L3ModelMetadata& metadata() const override;

private:
    L3ModelMetadata metadata_{};
};
