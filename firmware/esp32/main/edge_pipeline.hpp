#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <ctime>

#include "esp_err.h"
#include "model_inference.hpp"

struct EdgeObservation {
    std::time_t timestamp;
    double temperature_c;
    double station_pressure_hpa;
    double relative_humidity_pct;
};

struct EdgeStationConfig {
    double elevation_m;
    int cadence_seconds;
    double temperature_resolution_c;
    double pressure_resolution_hpa;
    double humidity_resolution_pct;
};

struct EdgeResult {
    const char* l0_code;
    const char* l1_code;
    const char* l3_class;
    double l1_score;
    double l3_score;
    double l3_error;
    double l3_inference_ms;
    bool l3_ready;
    bool l3_total_exceeded;
    std::array<bool, 3> l3_channel_exceeded;
};

esp_err_t evaluate_edge(
    const EdgeObservation& observation,
    const EdgeObservation* history,
    std::size_t history_count,
    const EdgeStationConfig& station,
    L3Inference& model,
    EdgeResult* result
);
