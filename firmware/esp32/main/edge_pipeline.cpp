#include "edge_pipeline.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <limits>

namespace {
constexpr std::array<double, 6> kSentinelValues = {
    -999.0, -999.9, 999.9, -9999.0, 9999.0, 99999.0
};
constexpr std::array<double, 3> kNoiseScales = {1.6, 1.1, 6.0};
constexpr size_t kWindowLength = 24;
constexpr size_t kChannelCount = 3;

enum Channel : size_t {
    kTemperature = 0,
    kPressure = 1,
    kHumidity = 2,
};

std::array<double, kChannelCount> values(const EdgeObservation& observation) {
    return {
        observation.temperature_c,
        observation.station_pressure_hpa,
        observation.relative_humidity_pct
    };
}

bool is_sentinel(double value) {
    if (!std::isfinite(value)) {
        return true;
    }
    return std::find(kSentinelValues.begin(), kSentinelValues.end(), value) !=
        kSentinelValues.end();
}

double expected_station_pressure(double elevation_m) {
    const double clamped = std::clamp(elevation_m, -500.0, 9000.0);
    return 1013.25 * std::pow(1.0 - 2.25577e-5 * clamped, 5.25588);
}

bool dew_point(double temperature_c, double relative_humidity_pct, double* result) {
    if (
        !std::isfinite(temperature_c) ||
        !std::isfinite(relative_humidity_pct) ||
        relative_humidity_pct <= 0.0 ||
        relative_humidity_pct > 100.0
    ) {
        return false;
    }
    constexpr double kMagnusA = 17.625;
    constexpr double kMagnusB = 243.04;
    const double temperature_denominator = kMagnusB + temperature_c;
    if (temperature_denominator <= 0.0) {
        return false;
    }
    const double gamma = std::log(relative_humidity_pct / 100.0) +
        kMagnusA * temperature_c / temperature_denominator;
    const double gamma_denominator = kMagnusA - gamma;
    if (std::abs(gamma_denominator) < 1e-6) {
        return false;
    }
    *result = kMagnusB * gamma / gamma_denominator;
    return std::isfinite(*result);
}

size_t count_flat_run(
    const EdgeObservation& current,
    const EdgeObservation* history,
    size_t start,
    size_t history_count,
    Channel channel,
    double resolution
) {
    const double latest = values(current)[channel];
    const double epsilon = std::max(resolution * 0.5, 1e-6);
    size_t run = 1;
    for (size_t index = history_count; index > start; --index) {
        if (std::abs(values(history[index - 1])[channel] - latest) > epsilon) {
            break;
        }
        ++run;
    }
    return run;
}

bool moving_over_window(
    const EdgeObservation& current,
    const EdgeObservation* history,
    size_t start,
    size_t history_count,
    size_t steps_needed,
    Channel channel,
    double resolution
) {
    double minimum = std::numeric_limits<double>::infinity();
    double maximum = -std::numeric_limits<double>::infinity();
    const double current_value = values(current)[channel];
    minimum = std::min(minimum, current_value);
    maximum = std::max(maximum, current_value);
    size_t included = 1;
    for (size_t index = history_count; index > start && included < steps_needed; --index) {
        const double value = values(history[index - 1])[channel];
        minimum = std::min(minimum, value);
        maximum = std::max(maximum, value);
        ++included;
    }
    return included >= 2 && maximum - minimum > resolution * 2.0;
}

void evaluate_l1(
    const EdgeObservation& observation,
    const EdgeObservation* history,
    size_t history_count,
    const EdgeStationConfig& station,
    EdgeResult* result
) {
    const auto current = values(observation);
    if (current[kTemperature] < -50.0 || current[kTemperature] > 60.0) {
        result->l1_code = "RANGE_TEMP_OOB";
        result->l1_score = 1.0;
        return;
    }
    const double expected_pressure = expected_station_pressure(station.elevation_m);
    const double pressure_low = std::max(450.0, expected_pressure - 120.0);
    const double pressure_high = std::min(1090.0, expected_pressure + 70.0);
    if (current[kPressure] < pressure_low || current[kPressure] > pressure_high) {
        result->l1_code = "RANGE_PRESSURE_OOB";
        result->l1_score = 1.0;
        return;
    }
    if (current[kHumidity] < 0.0 || current[kHumidity] > 100.0) {
        result->l1_code = "RANGE_RH_OOB";
        result->l1_score = 1.0;
        return;
    }

    double dew_point_c = 0.0;
    if (!dew_point(current[kTemperature], current[kHumidity], &dew_point_c)) {
        if (current[kHumidity] <= 0.0) {
            result->l1_code = "RH_ZERO_OR_INVALID";
            result->l1_score = 0.95;
            return;
        }
    } else if (dew_point_c > current[kTemperature] + 0.5) {
        result->l1_code = "DEW_POINT_EXCEEDS_TEMP";
        result->l1_score = 0.9;
        return;
    }

    if (history_count > 0) {
        const EdgeObservation& previous = history[history_count - 1];
        const double elapsed_hours = std::max(
            static_cast<double>(observation.timestamp - previous.timestamp) / 3600.0,
            1e-3
        );
        const double scale = std::clamp(elapsed_hours, 0.25, 6.0);
        const std::array<double, kChannelCount> limits = {
            6.0 * std::pow(scale, 0.6),
            6.5 * std::pow(scale, 0.65),
            28.0 * std::pow(scale, 0.6)
        };
        const auto previous_values = values(previous);
        double maximum_ratio = 0.0;
        bool spike = false;
        for (size_t channel = 0; channel < kChannelCount; ++channel) {
            const double difference = std::abs(current[channel] - previous_values[channel]);
            if (difference > limits[channel]) {
                spike = true;
                maximum_ratio = std::max(maximum_ratio, difference / limits[channel]);
            }
        }
        if (spike) {
            result->l1_code = "ROC_SPIKE";
            result->l1_score = std::min(1.0, 0.72 + 0.14 * (maximum_ratio - 1.0));
            return;
        }
    }

    const size_t steps_needed = std::max(
        size_t{3},
        static_cast<size_t>(std::lround(
            (3.0 * 3600.0) / static_cast<double>(std::max(station.cadence_seconds, 1))
        ))
    );
    const size_t history_window = std::min(history_count, steps_needed + 2);
    const size_t start = history_count - history_window;
    if (history_window + 1 >= steps_needed) {
        const std::array<double, kChannelCount> resolutions = {
            station.temperature_resolution_c,
            station.pressure_resolution_hpa,
            station.humidity_resolution_pct
        };
        std::array<size_t, kChannelCount> runs{};
        for (size_t channel = 0; channel < kChannelCount; ++channel) {
            runs[channel] = count_flat_run(
                observation,
                history,
                start,
                history_count,
                static_cast<Channel>(channel),
                resolutions[channel]
            );
        }

        std::array<bool, kChannelCount> frozen = {
            runs[kTemperature] >= steps_needed,
            runs[kPressure] >= steps_needed,
            false
        };
        if (runs[kHumidity] >= steps_needed) {
            const bool near_boundary =
                current[kHumidity] >= 94.5 || current[kHumidity] <= 6.0;
            const bool temperature_moving =
                runs[kTemperature] < std::max(size_t{2}, steps_needed - 1) &&
                moving_over_window(
                    observation, history, start, history_count, steps_needed,
                    kTemperature, resolutions[kTemperature]
                );
            const bool pressure_moving =
                runs[kPressure] < std::max(size_t{2}, steps_needed - 1) &&
                moving_over_window(
                    observation, history, start, history_count, steps_needed,
                    kPressure, resolutions[kPressure]
                );
            frozen[kHumidity] = !(near_boundary && (temperature_moving || pressure_moving));
        }
        if (std::any_of(frozen.begin(), frozen.end(), [](bool value) { return value; })) {
            result->l1_code = "FROZEN_RUN";
            result->l1_score = 0.92;
            return;
        }
    }
}

double high_frequency_noise_ratio(
    const std::array<EdgeObservation, kWindowLength>& window
) {
    double max_ratio = 0.0;
    for (size_t channel = 0; channel < kChannelCount; ++channel) {
        double squared_sum = 0.0;
        for (size_t index = kWindowLength - 8; index < kWindowLength; ++index) {
            const auto older = values(window[index - 2]);
            const auto previous = values(window[index - 1]);
            const auto current = values(window[index]);
            const double difference = current[channel] - 2.0 * previous[channel] + older[channel];
            squared_sum += difference * difference;
        }
        const double rms = std::sqrt(squared_sum / 8.0);
        max_ratio = std::max(max_ratio, rms / kNoiseScales[channel]);
    }
    return max_ratio;
}
}  // namespace

esp_err_t evaluate_edge(
    const EdgeObservation& observation,
    const EdgeObservation* history,
    size_t history_count,
    const EdgeStationConfig& station,
    L3Inference& model,
    EdgeResult* result
) {
    if (result == nullptr || (history_count > 0 && history == nullptr)) {
        return ESP_ERR_INVALID_ARG;
    }
    *result = EdgeResult{};
    result->l0_code = "OK";
    result->l1_code = "NORMAL";
    result->l3_class = "NOT_READY";

    if (history_count > 0 && observation.timestamp < history[history_count - 1].timestamp) {
        result->l0_code = "OUT_OF_ORDER_PACKET";
        return ESP_OK;
    }
    const auto current = values(observation);
    for (double value : current) {
        if (is_sentinel(value)) {
            result->l0_code = "SENTINEL_OR_NONFINITE";
            return ESP_OK;
        }
    }
    if (observation.station_pressure_hpa > 5000.0) {
        result->l0_code = "UNIT_MIXUP_PA_VS_HPA";
        return ESP_OK;
    }
    if (observation.temperature_c > 65.0) {
        result->l0_code = "UNIT_MIXUP_F_VS_C";
        return ESP_OK;
    }
    if (history_count > 0) {
        const double elapsed_seconds = static_cast<double>(
            observation.timestamp - history[history_count - 1].timestamp
        );
        if (elapsed_seconds > static_cast<double>(station.cadence_seconds) * 2.5) {
            result->l0_code = "TIMESTAMP_GAP_S";
        }
    }

    evaluate_l1(observation, history, history_count, station, result);
    if (station.cadence_seconds != 3600 || history_count < kWindowLength - 1) {
        return ESP_OK;
    }

    std::array<EdgeObservation, kWindowLength> window{};
    const size_t first_history_index = history_count - (kWindowLength - 1);
    for (size_t index = 0; index < kWindowLength - 1; ++index) {
        window[index] = history[first_history_index + index];
        if (index > 0) {
            const std::time_t interval = window[index].timestamp - window[index - 1].timestamp;
            if (interval < 3600 || interval > 5400) {
                return ESP_OK;
            }
        }
    }
    const std::time_t latest_interval =
        observation.timestamp - window[kWindowLength - 2].timestamp;
    if (latest_interval < 3600 || latest_interval > 5400) {
        return ESP_OK;
    }
    window.back() = observation;

    const L3ModelMetadata& metadata = model.metadata();
    std::array<float, kWindowLength * kChannelCount> normalized_input{};
    std::array<float, kWindowLength * kChannelCount> normalized_output{};
    for (size_t hour = 0; hour < kWindowLength; ++hour) {
        const auto sample = values(window[hour]);
        for (size_t channel = 0; channel < kChannelCount; ++channel) {
            normalized_input[hour * kChannelCount + channel] = static_cast<float>(
                (sample[channel] - metadata.means[channel]) / metadata.stds[channel]
            );
        }
    }
    esp_err_t error = model.infer(
        normalized_input,
        &normalized_output,
        &result->l3_inference_ms
    );
    if (error != ESP_OK) {
        return error;
    }

    std::array<double, kChannelCount> channel_errors{};
    for (size_t channel = 0; channel < kChannelCount; ++channel) {
        double full_squared_error = 0.0;
        double tail_squared_error = 0.0;
        for (size_t hour = 0; hour < kWindowLength; ++hour) {
            const size_t offset = hour * kChannelCount + channel;
            const double difference = static_cast<double>(normalized_input[offset]) -
                static_cast<double>(normalized_output[offset]);
            const double squared_error = difference * difference;
            full_squared_error += squared_error;
            if (hour >= kWindowLength - 6) {
                tail_squared_error += squared_error;
            }
        }
        channel_errors[channel] =
            0.4 * (full_squared_error / 24.0) + 0.6 * (tail_squared_error / 6.0);
        result->l3_channel_exceeded[channel] =
            channel_errors[channel] > metadata.channel_thresholds[channel];
    }
    result->l3_error =
        (channel_errors[0] + channel_errors[1] + channel_errors[2]) / 3.0;
    const double error_ratio = result->l3_error / metadata.error_threshold;
    result->l3_total_exceeded = error_ratio >= 1.0;
    const double noise_ratio = high_frequency_noise_ratio(window);
    const bool noise_flagged = noise_ratio >= 2.6;
    const bool channel_flagged = std::any_of(
        result->l3_channel_exceeded.begin(),
        result->l3_channel_exceeded.end(),
        [](bool value) { return value; }
    );

    result->l3_ready = true;
    if (noise_flagged) {
        result->l3_class = "noise_burst";
        result->l3_score = std::min(1.0, 0.58 + 0.1 * (noise_ratio - 2.6));
    } else if (result->l3_total_exceeded || channel_flagged) {
        result->l3_class = noise_ratio >= 2.1 ? "noise_burst" : "step_bias";
        result->l3_score = std::min(1.0, 0.50 + 0.18 * std::max(error_ratio - 1.0, 0.0));
    } else {
        result->l3_class = "normal";
        result->l3_score = std::min(0.45, std::max(0.0, error_ratio * 0.4));
    }
    return ESP_OK;
}
