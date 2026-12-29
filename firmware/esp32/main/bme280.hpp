#pragma once

#include "esp_err.h"

struct Bme280Reading {
    double temperature_c;
    double station_pressure_hpa;
    double relative_humidity_pct;
};

esp_err_t bme280_initialize();
esp_err_t bme280_read(Bme280Reading* reading);
