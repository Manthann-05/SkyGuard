#include <array>
#include <cassert>
#include <cmath>
#include <cstddef>
#include <cstring>
#include <ctime>

#include "edge_pipeline.hpp"

namespace {
class IdentityInference final : public L3Inference {
public:
    IdentityInference() {
        metadata_.means = {24.0F, 954.0F, 60.0F};
        metadata_.stds = {9.0F, 80.0F, 20.0F};
        metadata_.channel_thresholds = {0.45F, 0.45F, 0.45F};
        metadata_.error_threshold = 0.35F;
        metadata_.simulated = true;
    }

    esp_err_t infer(
        const std::array<float, 72>& input,
        std::array<float, 72>* output,
        double* elapsed_ms
    ) override {
        *output = input;
        *elapsed_ms = 0.0;
        return ESP_OK;
    }

    const L3ModelMetadata& metadata() const override {
        return metadata_;
    }

private:
    L3ModelMetadata metadata_{};
};

const EdgeStationConfig kStation = {216.0, 60, 0.1, 0.1, 0.5};
const EdgeStationConfig kHourlyStation = {216.0, 3600, 0.1, 0.1, 0.5};

void assert_code(const char* actual, const char* expected) {
    assert(std::strcmp(actual, expected) == 0);
}

EdgeObservation sample(
    std::time_t timestamp,
    double temperature = 30.0,
    double pressure = 980.0,
    double humidity = 50.0
) {
    return {timestamp, temperature, pressure, humidity};
}

EdgeResult evaluate(
    const EdgeObservation& observation,
    const EdgeObservation* l1_history,
    size_t l1_history_count,
    IdentityInference& model,
    const EdgeStationConfig& station = kStation
) {
    EdgeResult result{};
    const esp_err_t error = evaluate_edge(
        observation,
        l1_history,
        l1_history_count,
        station,
        model,
        &result
    );
    assert(error == ESP_OK);
    return result;
}

void test_l0_integrity_checks() {
    IdentityInference model;
    const EdgeObservation previous = sample(2000);
    const EdgeObservation out_of_order = sample(1999);
    assert_code(evaluate(out_of_order, &previous, 1, model).l0_code, "OUT_OF_ORDER_PACKET");

    const EdgeObservation sentinel = sample(2060, 30.0, 9999.0);
    assert_code(evaluate(sentinel, &previous, 1, model).l0_code, "SENTINEL_OR_NONFINITE");

    const EdgeObservation pressure_unit_mixup = sample(2060, 30.0, 5001.0);
    assert_code(
        evaluate(pressure_unit_mixup, &previous, 1, model).l0_code,
        "UNIT_MIXUP_PA_VS_HPA"
    );

    const EdgeObservation gap = sample(2600);
    assert_code(evaluate(gap, &previous, 1, model).l0_code, "TIMESTAMP_GAP_S");
}

void test_l1_range_rate_and_persistence_rules() {
    IdentityInference model;
    const EdgeObservation previous = sample(2000, 20.0);

    const EdgeObservation out_of_range = sample(2060, 61.0);
    assert_code(evaluate(out_of_range, &previous, 1, model).l1_code, "RANGE_TEMP_OOB");

    const EdgeObservation spike = sample(2060, 30.0);
    const EdgeResult spike_result = evaluate(spike, &previous, 1, model);
    assert_code(spike_result.l1_code, "ROC_SPIKE");
    assert(spike_result.l1_score == 1.0);

    std::array<EdgeObservation, 182> frozen_history{};
    for (size_t index = 0; index < frozen_history.size(); ++index) {
        frozen_history[index] = sample(3000 + static_cast<std::time_t>(index) * 60);
    }
    const EdgeObservation frozen = sample(3000 + 182 * 60);
    assert_code(
        evaluate(frozen, frozen_history.data(), frozen_history.size(), model).l1_code,
        "FROZEN_RUN"
    );

    std::array<EdgeObservation, 182> saturated_history{};
    for (size_t index = 0; index < saturated_history.size(); ++index) {
        const double change = static_cast<double>(index) * 0.01;
        saturated_history[index] = sample(
            3000 + static_cast<std::time_t>(index) * 60,
            20.0 + change,
            980.0 + change,
            96.0
        );
    }
    const EdgeObservation saturated = sample(
        3000 + 182 * 60,
        21.82,
        981.82,
        96.0
    );
    assert_code(
        evaluate(saturated, saturated_history.data(), saturated_history.size(), model).l1_code,
        "NORMAL"
    );
}

void test_l3_readiness_and_noise_burst() {
    IdentityInference model;
    std::array<EdgeObservation, 23> history{};
    for (size_t index = 0; index < history.size(); ++index) {
        history[index] = sample(5000 + static_cast<std::time_t>(index) * 3600);
    }
    const EdgeObservation latest = sample(5000 + 23 * 3600);
    const EdgeResult ready = evaluate(
        latest,
        history.data(),
        history.size(),
        model,
        kHourlyStation
    );
    assert(ready.l3_ready);
    assert_code(ready.l3_class, "normal");
    assert(ready.l3_error < 1e-10);

    std::array<EdgeObservation, 23> noisy_history{};
    for (size_t index = 0; index < noisy_history.size(); ++index) {
        const double temperature = index >= 15 && index % 2 == 0 ? 50.0 : 20.0;
        noisy_history[index] = sample(
            6000 + static_cast<std::time_t>(index) * 3600,
            temperature
        );
    }
    const EdgeObservation noisy_latest = sample(6000 + 23 * 3600, 50.0);
    const EdgeResult noisy = evaluate(
        noisy_latest,
        noisy_history.data(),
        noisy_history.size(),
        model,
        kHourlyStation
    );
    assert(noisy.l3_ready);
    assert_code(noisy.l3_class, "noise_burst");

    std::array<EdgeObservation, 23> minute_history{};
    for (size_t index = 0; index < minute_history.size(); ++index) {
        minute_history[index] = sample(9000 + static_cast<std::time_t>(index) * 60);
    }
    const EdgeResult minute_window = evaluate(
        sample(9000 + 23 * 60),
        minute_history.data(),
        minute_history.size(),
        model
    );
    assert(!minute_window.l3_ready);
}
}  // namespace

int main() {
    test_l0_integrity_checks();
    test_l1_range_rate_and_persistence_rules();
    test_l3_readiness_and_noise_burst();
}
