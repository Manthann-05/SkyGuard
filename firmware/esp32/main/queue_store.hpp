#pragma once

#include "esp_err.h"
#include "edge_pipeline.hpp"

esp_err_t queue_store_initialize();
esp_err_t queue_store_append(const EdgeObservation& observation, const char* station_id);
esp_err_t queue_store_peek(char* json_observation, std::size_t capacity);
esp_err_t queue_store_acknowledge();
