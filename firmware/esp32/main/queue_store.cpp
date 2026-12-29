#include "queue_store.hpp"

#include <cerrno>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <unistd.h>

#include "esp_log.h"
#include "esp_spiffs.h"

namespace {
constexpr char kTag[] = "skyguard_queue";
constexpr char kQueuePath[] = "/spiffs/queue.log";
constexpr char kNextPath[] = "/spiffs/queue.next";
constexpr size_t kObservationBufferSize = 384;
constexpr size_t kFileBufferSize = 1024;
bool s_mounted = false;

bool valid_station_id(const char* station_id) {
    if (station_id == nullptr || station_id[0] == '\0') {
        return false;
    }
    for (const char* character = station_id; *character != '\0'; ++character) {
        const char value = *character;
        if (
            !((value >= 'a' && value <= 'z') || (value >= 'A' && value <= 'Z') ||
              (value >= '0' && value <= '9') || value == '-' || value == '_')
        ) {
            return false;
        }
    }
    return true;
}

esp_err_t sync_and_close(FILE* file) {
    if (fflush(file) != 0 || fsync(fileno(file)) != 0) {
        fclose(file);
        return ESP_FAIL;
    }
    return fclose(file) == 0 ? ESP_OK : ESP_FAIL;
}
}  // namespace

esp_err_t queue_store_initialize() {
    if (s_mounted) {
        return ESP_OK;
    }
    const esp_vfs_spiffs_conf_t config = {
        .base_path = "/spiffs",
        .partition_label = "storage",
        .max_files = 4,
        .format_if_mount_failed = false
    };
    const esp_err_t error = esp_vfs_spiffs_register(&config);
    if (error != ESP_OK) {
        ESP_LOGE(kTag, "Could not mount persistent queue (no auto-format): %s", esp_err_to_name(error));
        return error;
    }
    size_t total_bytes = 0;
    size_t used_bytes = 0;
    const esp_err_t info_error = esp_spiffs_info("storage", &total_bytes, &used_bytes);
    if (info_error != ESP_OK) {
        ESP_LOGE(kTag, "Could not inspect persistent queue partition: %s", esp_err_to_name(info_error));
        return info_error;
    }
    s_mounted = true;
    ESP_LOGI(
        kTag,
        "Persistent queue mounted; used=%u of %u bytes.",
        static_cast<unsigned>(used_bytes),
        static_cast<unsigned>(total_bytes)
    );
    return ESP_OK;
}

esp_err_t queue_store_append(const EdgeObservation& observation, const char* station_id) {
    if (!s_mounted || !valid_station_id(station_id)) {
        return ESP_ERR_INVALID_ARG;
    }
    if (
        observation.timestamp <= 0 ||
        !std::isfinite(observation.temperature_c) ||
        !std::isfinite(observation.station_pressure_hpa) ||
        !std::isfinite(observation.relative_humidity_pct)
    ) {
        return ESP_ERR_INVALID_ARG;
    }
    size_t total_bytes = 0;
    size_t used_bytes = 0;
    esp_err_t error = esp_spiffs_info("storage", &total_bytes, &used_bytes);
    if (error != ESP_OK) {
        return error;
    }
    if (total_bytes == 0 || used_bytes >= (total_bytes * 7U) / 10U) {
        ESP_LOGE(kTag, "Persistent queue is at its configured capacity; refusing to discard readings.");
        return ESP_ERR_NO_MEM;
    }

    struct tm utc_time{};
    if (gmtime_r(&observation.timestamp, &utc_time) == nullptr) {
        return ESP_ERR_INVALID_ARG;
    }
    char timestamp[24]{};
    if (std::strftime(timestamp, sizeof(timestamp), "%Y-%m-%dT%H:%M:%SZ", &utc_time) == 0) {
        return ESP_ERR_INVALID_ARG;
    }
    char line[kObservationBufferSize]{};
    const int length = std::snprintf(
        line,
        sizeof(line),
        "{\"station_id\":\"%s\",\"ts\":\"%s\",\"t_c\":%.6f,"
        "\"p_hpa\":%.6f,\"rh_pct\":%.6f,\"pressure_type\":\"station\","
        "\"source\":\"esp32\",\"simulated\":false}",
        station_id,
        timestamp,
        observation.temperature_c,
        observation.station_pressure_hpa,
        observation.relative_humidity_pct
    );
    if (length <= 0 || static_cast<size_t>(length) >= sizeof(line)) {
        return ESP_ERR_INVALID_SIZE;
    }

    FILE* file = std::fopen(kQueuePath, "a");
    if (file == nullptr) {
        return ESP_FAIL;
    }
    const bool written =
        std::fwrite(line, 1, static_cast<size_t>(length), file) == static_cast<size_t>(length) &&
        std::fwrite("\n", 1, 1, file) == 1;
    error = sync_and_close(file);
    if (!written || error != ESP_OK) {
        ESP_LOGE(kTag, "Could not durably append the real sensor reading.");
        return ESP_FAIL;
    }
    return ESP_OK;
}

esp_err_t queue_store_peek(char* json_observation, size_t capacity) {
    if (!s_mounted || json_observation == nullptr || capacity < 3) {
        return ESP_ERR_INVALID_ARG;
    }
    FILE* file = std::fopen(kQueuePath, "r");
    if (file == nullptr) {
        return errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    }
    if (std::fgets(json_observation, static_cast<int>(capacity), file) == nullptr) {
        const bool at_end = std::feof(file) != 0;
        fclose(file);
        return at_end ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    }
    const size_t length = std::strlen(json_observation);
    if (length == 0 || json_observation[length - 1] != '\n') {
        fclose(file);
        ESP_LOGE(kTag, "Queue contains an incomplete record; it was retained for inspection.");
        return ESP_ERR_INVALID_RESPONSE;
    }
    fclose(file);
    json_observation[length - 1] = '\0';
    const size_t json_length = length - 1;
    if (json_length < 2 || json_observation[0] != '{' || json_observation[json_length - 1] != '}') {
        ESP_LOGE(kTag, "Queue record is malformed; it was retained for inspection.");
        return ESP_ERR_INVALID_RESPONSE;
    }
    return ESP_OK;
}

esp_err_t queue_store_acknowledge() {
    if (!s_mounted) {
        return ESP_ERR_INVALID_STATE;
    }
    FILE* source = std::fopen(kQueuePath, "r");
    if (source == nullptr) {
        return errno == ENOENT ? ESP_ERR_NOT_FOUND : ESP_FAIL;
    }
    char first_record[kObservationBufferSize]{};
    if (
        std::fgets(first_record, sizeof(first_record), source) == nullptr ||
        std::strchr(first_record, '\n') == nullptr
    ) {
        fclose(source);
        ESP_LOGE(kTag, "Cannot acknowledge an incomplete queue record.");
        return ESP_ERR_INVALID_RESPONSE;
    }

    FILE* next = std::fopen(kNextPath, "w");
    if (next == nullptr) {
        fclose(source);
        return ESP_FAIL;
    }
    char buffer[kFileBufferSize]{};
    bool copied = true;
    size_t count = 0;
    while ((count = std::fread(buffer, 1, sizeof(buffer), source)) > 0) {
        if (std::fwrite(buffer, 1, count, next) != count) {
            copied = false;
            break;
        }
    }
    if (std::ferror(source) != 0) {
        copied = false;
    }
    const esp_err_t source_error = fclose(source) == 0 ? ESP_OK : ESP_FAIL;
    const esp_err_t next_error = sync_and_close(next);
    if (!copied || source_error != ESP_OK || next_error != ESP_OK) {
        ESP_LOGE(kTag, "Could not prepare an acknowledged queue update; original data is retained.");
        return ESP_FAIL;
    }
    if (std::rename(kNextPath, kQueuePath) != 0) {
        ESP_LOGE(kTag, "Could not atomically replace the queue after server acknowledgement.");
        return ESP_FAIL;
    }
    return ESP_OK;
}
