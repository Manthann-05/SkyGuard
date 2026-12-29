#include <algorithm>
#include <array>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>

#include "bme280.hpp"
#include "edge_pipeline.hpp"
#include "esp_crt_bundle.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_netif_sntp.h"
#include "esp_sleep.h"
#include "esp_spiffs.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/event_groups.h"
#include "model_inference.hpp"
#include "nvs_flash.h"
#include "queue_store.hpp"

namespace {
constexpr char kTag[] = "skyguard_edge";
constexpr EventBits_t kWifiConnectedBit = BIT0;
constexpr uint32_t kHistoryMagic = 0x534B5947;
constexpr size_t kHistoryCapacity = std::max(
    size_t{24},
    static_cast<size_t>(3U * 3600U / CONFIG_SKYGUARD_SAMPLE_INTERVAL_SECONDS) + 2U
);
constexpr uint64_t kMinimumPlausibleUnixTime = 1700000000ULL;
constexpr size_t kJsonObservationCapacity = 384;
constexpr size_t kRequestCapacity = 512;

RTC_DATA_ATTR uint32_t s_history_magic = 0;
RTC_DATA_ATTR size_t s_history_count = 0;
RTC_DATA_ATTR EdgeObservation s_history[kHistoryCapacity]{};
EventGroupHandle_t s_wifi_events = nullptr;
esp_event_handler_instance_t s_wifi_handler_instance = nullptr;
esp_event_handler_instance_t s_ip_handler_instance = nullptr;
bool s_sntp_initialized = false;
L3Model s_l3_model;

bool valid_required_settings() {
    if (
        CONFIG_SKYGUARD_WIFI_SSID[0] == '\0' ||
        CONFIG_SKYGUARD_WIFI_PASSWORD[0] == '\0' ||
        CONFIG_SKYGUARD_API_URL[0] == '\0' ||
        CONFIG_SKYGUARD_API_KEY[0] == '\0' ||
        CONFIG_SKYGUARD_STATION_ID[0] == '\0'
    ) {
        ESP_LOGE(kTag, "Wi-Fi, API URL, station ID, and station API key must be configured.");
        return false;
    }
    if (CONFIG_SKYGUARD_SAMPLE_INTERVAL_SECONDS != 3600) {
        ESP_LOGE(kTag, "The current L3 model requires an hourly sampling interval (3600 seconds).");
        return false;
    }
    for (const char* character = CONFIG_SKYGUARD_STATION_ID; *character != '\0'; ++character) {
        const unsigned char value = static_cast<unsigned char>(*character);
        if (
            !std::isalnum(value) && value != '-' && value != '_'
        ) {
            ESP_LOGE(kTag, "Station ID may contain only letters, digits, hyphens, and underscores.");
            return false;
        }
    }
    const bool https = std::strncmp(CONFIG_SKYGUARD_API_URL, "https://", 8) == 0;
#if CONFIG_SKYGUARD_ALLOW_INSECURE_HTTP
    const bool http = std::strncmp(CONFIG_SKYGUARD_API_URL, "http://", 7) == 0;
#else
    constexpr bool http = false;
#endif
    if (!https && !http) {
        ESP_LOGE(kTag, "API URL must use HTTPS; HTTP requires explicit local-development opt-in.");
        return false;
    }
    return true;
}

void start_sntp() {
    if (s_sntp_initialized) {
        return;
    }
    const esp_sntp_config_t config = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
    const esp_err_t error = esp_netif_sntp_init(&config);
    if (error != ESP_OK) {
        ESP_LOGE(kTag, "Could not start network time synchronization: %s", esp_err_to_name(error));
        return;
    }
    s_sntp_initialized = true;
}

void wifi_event_handler(
    void*,
    esp_event_base_t event_base,
    int32_t event_id,
    void* event_data
) {
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
        return;
    }
    if (event_base == WIFI_EVENT && event_id == WIFI_EVENT_STA_DISCONNECTED) {
        xEventGroupClearBits(s_wifi_events, kWifiConnectedBit);
        esp_wifi_connect();
        return;
    }
    if (event_base == IP_EVENT && event_id == IP_EVENT_STA_GOT_IP) {
        ESP_LOGI(kTag, "Network connected; station address acquired.");
        start_sntp();
        xEventGroupSetBits(s_wifi_events, kWifiConnectedBit);
        (void)event_data;
    }
}

esp_err_t initialize_wifi() {
    s_wifi_events = xEventGroupCreate();
    if (s_wifi_events == nullptr) {
        return ESP_ERR_NO_MEM;
    }
    esp_err_t error = esp_netif_init();
    if (error != ESP_OK && error != ESP_ERR_INVALID_STATE) {
        return error;
    }
    error = esp_event_loop_create_default();
    if (error != ESP_OK && error != ESP_ERR_INVALID_STATE) {
        return error;
    }
    if (esp_netif_create_default_wifi_sta() == nullptr) {
        return ESP_FAIL;
    }
    const wifi_init_config_t initialization = WIFI_INIT_CONFIG_DEFAULT();
    error = esp_wifi_init(&initialization);
    if (error != ESP_OK) {
        return error;
    }
    error = esp_event_handler_instance_register(
        WIFI_EVENT,
        ESP_EVENT_ANY_ID,
        &wifi_event_handler,
        nullptr,
        &s_wifi_handler_instance
    );
    if (error != ESP_OK) {
        return error;
    }
    error = esp_event_handler_instance_register(
        IP_EVENT,
        IP_EVENT_STA_GOT_IP,
        &wifi_event_handler,
        nullptr,
        &s_ip_handler_instance
    );
    if (error != ESP_OK) {
        return error;
    }

    wifi_config_t wifi_config{};
    std::strncpy(
        reinterpret_cast<char*>(wifi_config.sta.ssid),
        CONFIG_SKYGUARD_WIFI_SSID,
        sizeof(wifi_config.sta.ssid) - 1
    );
    std::strncpy(
        reinterpret_cast<char*>(wifi_config.sta.password),
        CONFIG_SKYGUARD_WIFI_PASSWORD,
        sizeof(wifi_config.sta.password) - 1
    );
    wifi_config.sta.threshold.authmode = WIFI_AUTH_WPA2_PSK;
    wifi_config.sta.pmf_cfg.capable = true;
    wifi_config.sta.pmf_cfg.required = false;

    error = esp_wifi_set_mode(WIFI_MODE_STA);
    if (error != ESP_OK) {
        return error;
    }
    error = esp_wifi_set_config(WIFI_IF_STA, &wifi_config);
    if (error != ESP_OK) {
        return error;
    }
    return esp_wifi_start();
}

bool wait_for_network_and_time() {
    const EventBits_t bits = xEventGroupWaitBits(
        s_wifi_events,
        kWifiConnectedBit,
        pdFALSE,
        pdFALSE,
        pdMS_TO_TICKS(10000)
    );
    if ((bits & kWifiConnectedBit) == 0) {
        ESP_LOGW(kTag, "Wi-Fi unavailable; queued readings will remain stored locally.");
    } else if (!s_sntp_initialized) {
        ESP_LOGW(kTag, "Network time service is unavailable.");
    } else {
        const esp_err_t error = esp_netif_sntp_sync_wait(pdMS_TO_TICKS(10000));
        if (error != ESP_OK) {
            ESP_LOGW(kTag, "Network time did not synchronize this wake cycle.");
        }
    }
    if (std::time(nullptr) < static_cast<std::time_t>(kMinimumPlausibleUnixTime)) {
        ESP_LOGW(kTag, "No trustworthy UTC clock is available for timestamping a new reading.");
        return false;
    }
    return true;
}

esp_err_t post_observation(const char* json_observation) {
    char endpoint[256]{};
    const size_t base_length = std::strlen(CONFIG_SKYGUARD_API_URL);
    if (base_length + sizeof("/observations") >= sizeof(endpoint)) {
        return ESP_ERR_INVALID_SIZE;
    }
    std::snprintf(endpoint, sizeof(endpoint), "%s", CONFIG_SKYGUARD_API_URL);
    while (base_length > 0 && endpoint[std::strlen(endpoint) - 1] == '/') {
        endpoint[std::strlen(endpoint) - 1] = '\0';
    }
    if (std::strlen(endpoint) + sizeof("/observations") > sizeof(endpoint)) {
        return ESP_ERR_INVALID_SIZE;
    }
    std::strcat(endpoint, "/observations");

    char request[kRequestCapacity]{};
    const int request_length = std::snprintf(
        request,
        sizeof(request),
        "{\"observations\":[%s]}",
        json_observation
    );
    if (request_length <= 0 || static_cast<size_t>(request_length) >= sizeof(request)) {
        return ESP_ERR_INVALID_SIZE;
    }

    esp_http_client_config_t config{};
    config.url = endpoint;
    config.method = HTTP_METHOD_POST;
    config.timeout_ms = 10000;
    config.crt_bundle_attach = esp_crt_bundle_attach;
    esp_http_client_handle_t client = esp_http_client_init(&config);
    if (client == nullptr) {
        return ESP_ERR_NO_MEM;
    }
    esp_err_t error = esp_http_client_set_header(client, "Content-Type", "application/json");
    if (error == ESP_OK) {
        error = esp_http_client_set_header(client, "X-API-Key", CONFIG_SKYGUARD_API_KEY);
    }
    if (error == ESP_OK) {
        error = esp_http_client_set_post_field(client, request, request_length);
    }
    if (error == ESP_OK) {
        error = esp_http_client_perform(client);
    }
    if (error == ESP_OK && esp_http_client_get_status_code(client) != 202) {
        ESP_LOGE(
            kTag,
            "Ingest was not accepted (HTTP %d); the local record remains queued.",
            esp_http_client_get_status_code(client)
        );
        error = ESP_FAIL;
    }
    const esp_err_t cleanup_error = esp_http_client_cleanup(client);
    if (error == ESP_OK && cleanup_error != ESP_OK) {
        return cleanup_error;
    }
    return error;
}

void flush_queue() {
    if ((xEventGroupGetBits(s_wifi_events) & kWifiConnectedBit) == 0) {
        ESP_LOGI(kTag, "Offline; queued readings are retained and sync is deferred.");
        return;
    }
    char observation[kJsonObservationCapacity]{};
    while (true) {
        const esp_err_t peek_error = queue_store_peek(observation, sizeof(observation));
        if (peek_error == ESP_ERR_NOT_FOUND) {
            return;
        }
        if (peek_error != ESP_OK) {
            ESP_LOGE(kTag, "Cannot read the durable queue: %s", esp_err_to_name(peek_error));
            return;
        }
        const esp_err_t post_error = post_observation(observation);
        if (post_error != ESP_OK) {
            ESP_LOGE(kTag, "Sync failed; the same timestamped reading remains queued: %s",
                     esp_err_to_name(post_error));
            return;
        }
        const esp_err_t ack_error = queue_store_acknowledge();
        if (ack_error != ESP_OK) {
            ESP_LOGE(
                kTag,
                "Server accepted the reading, but local acknowledgement failed: %s",
                esp_err_to_name(ack_error)
            );
            return;
        }
        ESP_LOGI(kTag, "Server accepted one queued sensor reading (HTTP 202).");
    }
}

void add_to_history(const EdgeObservation& observation) {
    if (s_history_count < kHistoryCapacity) {
        s_history[s_history_count++] = observation;
        return;
    }
    std::memmove(
        s_history,
        s_history + 1,
        (kHistoryCapacity - 1) * sizeof(EdgeObservation)
    );
    s_history[kHistoryCapacity - 1] = observation;
}

void deep_sleep_until_next_sample() {
    constexpr uint64_t kMicrosecondsPerSecond = 1000000ULL;
    const uint64_t sleep_us =
        static_cast<uint64_t>(CONFIG_SKYGUARD_SAMPLE_INTERVAL_SECONDS) *
        kMicrosecondsPerSecond;
    ESP_LOGI(kTag, "Entering deep sleep until the next configured sample interval.");
    ESP_ERROR_CHECK(esp_sleep_enable_timer_wakeup(sleep_us));
    esp_deep_sleep_start();
}
}  // namespace

extern "C" void app_main() {
    if (!valid_required_settings()) {
        ESP_ERROR_CHECK(ESP_ERR_INVALID_ARG);
    }
    if (s_history_magic != kHistoryMagic || s_history_count > kHistoryCapacity) {
        std::memset(s_history, 0, sizeof(s_history));
        s_history_count = 0;
        s_history_magic = kHistoryMagic;
    }

    const esp_err_t nvs_error = nvs_flash_init();
    if (nvs_error != ESP_OK) {
        ESP_LOGE(kTag, "NVS initialization failed; refusing to erase persistent device state.");
        ESP_ERROR_CHECK(nvs_error);
    }
    ESP_ERROR_CHECK(queue_store_initialize());
    ESP_ERROR_CHECK(bme280_initialize());
    ESP_ERROR_CHECK(s_l3_model.initialize());
    ESP_ERROR_CHECK(initialize_wifi());
    const bool time_available = wait_for_network_and_time();

    if (time_available) {
        const std::time_t now = std::time(nullptr);
        if (now < static_cast<std::time_t>(kMinimumPlausibleUnixTime)) {
            ESP_LOGE(kTag, "System clock is not synchronized; no observation will be fabricated.");
        } else {
            Bme280Reading sensor_reading{};
            const esp_err_t sensor_error = bme280_read(&sensor_reading);
            if (sensor_error != ESP_OK) {
                ESP_LOGE(kTag, "BME280 sample failed; no replacement values are generated: %s",
                         esp_err_to_name(sensor_error));
            } else {
                const EdgeObservation observation{
                    now,
                    sensor_reading.temperature_c,
                    sensor_reading.station_pressure_hpa,
                    sensor_reading.relative_humidity_pct
                };
                const esp_err_t queue_error = queue_store_append(
                    observation,
                    CONFIG_SKYGUARD_STATION_ID
                );
                if (queue_error != ESP_OK) {
                    ESP_LOGE(kTag, "Could not durably queue the current real reading: %s",
                             esp_err_to_name(queue_error));
                } else {
                    const EdgeStationConfig station{
                        static_cast<double>(CONFIG_SKYGUARD_ELEVATION_M),
                        CONFIG_SKYGUARD_SAMPLE_INTERVAL_SECONDS,
                        0.1,
                        0.1,
                        0.5
                    };
                    EdgeResult result{};
                    const esp_err_t pipeline_error = evaluate_edge(
                        observation,
                        s_history,
                        s_history_count,
                        station,
                        s_l3_model,
                        &result
                    );
                    if (pipeline_error != ESP_OK) {
                        ESP_LOGE(kTag, "Edge inference failed explicitly: %s",
                                 esp_err_to_name(pipeline_error));
                    } else {
                        ESP_LOGI(
                            kTag,
                            "L0=%s L1=%s(score=%.3f) L3=%s(ready=%d,score=%.3f,error=%.4f,"
                            "simulated_model=1,inference_ms=%.3f)",
                            result.l0_code,
                            result.l1_code,
                            result.l1_score,
                            result.l3_class,
                            result.l3_ready,
                            result.l3_score,
                            result.l3_error,
                            result.l3_inference_ms
                        );
                    }
                    add_to_history(observation);
                }
            }
        }
    }

    flush_queue();
    deep_sleep_until_next_sample();
}
