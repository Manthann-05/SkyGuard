#include "bme280.hpp"

#include <cmath>
#include <cstdint>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

namespace {
constexpr char kTag[] = "skyguard_bme280";
constexpr uint8_t kChipIdRegister = 0xD0;
constexpr uint8_t kCalibration1Register = 0x88;
constexpr uint8_t kHumidityCalibrationRegister = 0xE1;
constexpr uint8_t kControlHumidityRegister = 0xF2;
constexpr uint8_t kControlMeasurementRegister = 0xF4;
constexpr uint8_t kConfigurationRegister = 0xF5;
constexpr uint8_t kPressureDataRegister = 0xF7;

i2c_master_bus_handle_t s_bus = nullptr;
i2c_master_dev_handle_t s_device = nullptr;

struct Calibration {
    uint16_t t1;
    int16_t t2;
    int16_t t3;
    uint16_t p1;
    int16_t p2;
    int16_t p3;
    int16_t p4;
    int16_t p5;
    int16_t p6;
    int16_t p7;
    int16_t p8;
    int16_t p9;
    uint8_t h1;
    int16_t h2;
    uint8_t h3;
    int16_t h4;
    int16_t h5;
    int8_t h6;
};

Calibration s_calibration{};
int32_t s_temperature_fine = 0;

uint16_t read_u16(const uint8_t* bytes) {
    return static_cast<uint16_t>(bytes[0]) |
           (static_cast<uint16_t>(bytes[1]) << 8);
}

int16_t read_i16(const uint8_t* bytes) {
    return static_cast<int16_t>(read_u16(bytes));
}

esp_err_t read_registers(uint8_t reg, uint8_t* data, size_t length) {
    if (s_device == nullptr) {
        return ESP_ERR_INVALID_STATE;
    }
    return i2c_master_transmit_receive(
        s_device,
        &reg,
        sizeof(reg),
        data,
        length,
        pdMS_TO_TICKS(100)
    );
}

esp_err_t write_register(uint8_t reg, uint8_t value) {
    if (s_device == nullptr) {
        return ESP_ERR_INVALID_STATE;
    }
    const uint8_t payload[] = {reg, value};
    return i2c_master_transmit(s_device, payload, sizeof(payload), pdMS_TO_TICKS(100));
}

esp_err_t read_calibration() {
    uint8_t first[26]{};
    esp_err_t error = read_registers(kCalibration1Register, first, sizeof(first));
    if (error != ESP_OK) {
        return error;
    }

    uint8_t humidity[7]{};
    error = read_registers(kHumidityCalibrationRegister, humidity, sizeof(humidity));
    if (error != ESP_OK) {
        return error;
    }

    s_calibration.t1 = read_u16(&first[0]);
    s_calibration.t2 = read_i16(&first[2]);
    s_calibration.t3 = read_i16(&first[4]);
    s_calibration.p1 = read_u16(&first[6]);
    s_calibration.p2 = read_i16(&first[8]);
    s_calibration.p3 = read_i16(&first[10]);
    s_calibration.p4 = read_i16(&first[12]);
    s_calibration.p5 = read_i16(&first[14]);
    s_calibration.p6 = read_i16(&first[16]);
    s_calibration.p7 = read_i16(&first[18]);
    s_calibration.p8 = read_i16(&first[20]);
    s_calibration.p9 = read_i16(&first[22]);
    s_calibration.h1 = first[25];
    s_calibration.h2 = read_i16(&humidity[0]);
    s_calibration.h3 = humidity[2];

    const int16_t h4_raw = static_cast<int16_t>(
        (static_cast<uint16_t>(humidity[3]) << 4) |
        (static_cast<uint16_t>(humidity[4]) & 0x0F)
    );
    const int16_t h5_raw = static_cast<int16_t>(
        (static_cast<uint16_t>(humidity[5]) << 4) |
        (static_cast<uint16_t>(humidity[4]) >> 4)
    );
    s_calibration.h4 = (h4_raw & 0x0800) != 0
        ? static_cast<int16_t>(h4_raw | static_cast<int16_t>(0xF000))
        : h4_raw;
    s_calibration.h5 = (h5_raw & 0x0800) != 0
        ? static_cast<int16_t>(h5_raw | static_cast<int16_t>(0xF000))
        : h5_raw;
    s_calibration.h6 = static_cast<int8_t>(humidity[6]);
    if (s_calibration.p1 == 0) {
        return ESP_ERR_INVALID_RESPONSE;
    }
    return ESP_OK;
}

double compensate_temperature(int32_t raw_temperature) {
    const double adc = static_cast<double>(raw_temperature);
    const double var1 =
        (adc / 16384.0 - static_cast<double>(s_calibration.t1) / 1024.0) *
        static_cast<double>(s_calibration.t2);
    const double delta = adc / 131072.0 - static_cast<double>(s_calibration.t1) / 8192.0;
    const double var2 = delta * delta * static_cast<double>(s_calibration.t3);
    s_temperature_fine = static_cast<int32_t>(var1 + var2);
    return (var1 + var2) / 5120.0;
}

double compensate_pressure(int32_t raw_pressure) {
    double var1 = static_cast<double>(s_temperature_fine) / 2.0 - 64000.0;
    double var2 = var1 * var1 * static_cast<double>(s_calibration.p6) / 32768.0;
    var2 += var1 * static_cast<double>(s_calibration.p5) * 2.0;
    var2 = var2 / 4.0 + static_cast<double>(s_calibration.p4) * 65536.0;
    var1 = (
        static_cast<double>(s_calibration.p3) * var1 * var1 / 524288.0 +
        static_cast<double>(s_calibration.p2) * var1
    ) / 524288.0;
    var1 = (1.0 + var1 / 32768.0) * static_cast<double>(s_calibration.p1);
    if (std::abs(var1) < 1e-12) {
        return NAN;
    }

    double pressure = 1048576.0 - static_cast<double>(raw_pressure);
    pressure = (pressure - var2 / 4096.0) * 6250.0 / var1;
    var1 = static_cast<double>(s_calibration.p9) * pressure * pressure / 2147483648.0;
    var2 = pressure * static_cast<double>(s_calibration.p8) / 32768.0;
    pressure += (var1 + var2 + static_cast<double>(s_calibration.p7)) / 16.0;
    return pressure / 100.0;
}

double compensate_humidity(int32_t raw_humidity) {
    double humidity = static_cast<double>(s_temperature_fine) - 76800.0;
    humidity = (
        static_cast<double>(raw_humidity) -
        (static_cast<double>(s_calibration.h4) * 64.0 +
         static_cast<double>(s_calibration.h5) / 16384.0 * humidity)
    ) * (
        static_cast<double>(s_calibration.h2) / 65536.0 *
        (1.0 + static_cast<double>(s_calibration.h6) / 67108864.0 * humidity *
         (1.0 + static_cast<double>(s_calibration.h3) / 67108864.0 * humidity))
    );
    humidity *= 1.0 - static_cast<double>(s_calibration.h1) * humidity / 524288.0;
    if (humidity < 0.0) {
        return 0.0;
    }
    if (humidity > 100.0) {
        return 100.0;
    }
    return humidity;
}
}  // namespace

esp_err_t bme280_initialize() {
    i2c_master_bus_config_t bus_config{};
    bus_config.i2c_port = I2C_NUM_0;
    bus_config.sda_io_num = static_cast<gpio_num_t>(CONFIG_SKYGUARD_I2C_SDA_GPIO);
    bus_config.scl_io_num = static_cast<gpio_num_t>(CONFIG_SKYGUARD_I2C_SCL_GPIO);
    bus_config.clk_source = I2C_CLK_SRC_DEFAULT;
    bus_config.glitch_ignore_cnt = 7;
    bus_config.flags.enable_internal_pullup = true;
    esp_err_t error = i2c_new_master_bus(&bus_config, &s_bus);
    if (error != ESP_OK) {
        return error;
    }

    i2c_device_config_t device_config{};
    device_config.dev_addr_length = I2C_ADDR_BIT_LEN_7;
    device_config.device_address = CONFIG_SKYGUARD_BME280_ADDRESS;
    device_config.scl_speed_hz = 100000;
    error = i2c_master_bus_add_device(s_bus, &device_config, &s_device);
    if (error != ESP_OK) {
        return error;
    }

    uint8_t chip_id = 0;
    error = read_registers(kChipIdRegister, &chip_id, sizeof(chip_id));
    if (error != ESP_OK) {
        return error;
    }
    if (chip_id != 0x60) {
        ESP_LOGE(kTag, "Unexpected chip ID 0x%02x; expected BME280 0x60", chip_id);
        return ESP_ERR_NOT_FOUND;
    }

    error = read_calibration();
    if (error != ESP_OK) {
        return error;
    }
    error = write_register(kControlHumidityRegister, 0x01);
    if (error != ESP_OK) {
        return error;
    }
    error = write_register(kConfigurationRegister, 0x00);
    if (error != ESP_OK) {
        return error;
    }
    return ESP_OK;
}

esp_err_t bme280_read(Bme280Reading* reading) {
    if (reading == nullptr || s_device == nullptr) {
        return ESP_ERR_INVALID_STATE;
    }
    esp_err_t error = write_register(kControlMeasurementRegister, 0x25);
    if (error != ESP_OK) {
        return error;
    }
    vTaskDelay(pdMS_TO_TICKS(50));

    uint8_t data[8]{};
    error = read_registers(kPressureDataRegister, data, sizeof(data));
    if (error != ESP_OK) {
        return error;
    }
    const int32_t raw_pressure = static_cast<int32_t>(
        (static_cast<uint32_t>(data[0]) << 12) |
        (static_cast<uint32_t>(data[1]) << 4) |
        (static_cast<uint32_t>(data[2]) >> 4)
    );
    const int32_t raw_temperature = static_cast<int32_t>(
        (static_cast<uint32_t>(data[3]) << 12) |
        (static_cast<uint32_t>(data[4]) << 4) |
        (static_cast<uint32_t>(data[5]) >> 4)
    );
    const int32_t raw_humidity =
        (static_cast<int32_t>(data[6]) << 8) | static_cast<int32_t>(data[7]);

    reading->temperature_c = compensate_temperature(raw_temperature);
    reading->station_pressure_hpa = compensate_pressure(raw_pressure);
    reading->relative_humidity_pct = compensate_humidity(raw_humidity);
    if (
        !std::isfinite(reading->temperature_c) ||
        !std::isfinite(reading->station_pressure_hpa) ||
        !std::isfinite(reading->relative_humidity_pct)
    ) {
        return ESP_ERR_INVALID_RESPONSE;
    }
    return ESP_OK;
}
