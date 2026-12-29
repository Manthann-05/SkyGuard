#include "model_inference.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>

#include "cJSON.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"
#include "tensorflow/lite/schema/schema_generated.h"

namespace {
constexpr char kTag[] = "skyguard_l3";
constexpr std::array<const char*, 3> kChannelOrder = {"t_c", "p_hpa", "rh_pct"};
constexpr size_t kInputValues = 72;

extern const uint8_t l3_autoencoder_tflite_start[] asm("_binary_l3_autoencoder_tflite_start");
extern const uint8_t l3_autoencoder_tflite_end[] asm("_binary_l3_autoencoder_tflite_end");
extern const uint8_t l3_autoencoder_metadata_json_start[]
    asm("_binary_l3_autoencoder_metadata_json_start");
extern const uint8_t l3_autoencoder_metadata_json_end[]
    asm("_binary_l3_autoencoder_metadata_json_end");

alignas(16) uint8_t s_tensor_arena[CONFIG_SKYGUARD_TENSOR_ARENA_BYTES];
tflite::MicroInterpreter* s_interpreter = nullptr;
TfLiteTensor* s_input = nullptr;
TfLiteTensor* s_output = nullptr;
float s_input_scale = 0.0F;
int32_t s_input_zero_point = 0;
float s_output_scale = 0.0F;
int32_t s_output_zero_point = 0;
bool s_initialized = false;

bool read_number(const cJSON* parent, const char* name, float* value) {
    const cJSON* item = cJSON_GetObjectItemCaseSensitive(parent, name);
    if (!cJSON_IsNumber(item) || !std::isfinite(item->valuedouble)) {
        return false;
    }
    *value = static_cast<float>(item->valuedouble);
    return std::isfinite(*value);
}

bool read_float_array(
    const cJSON* parent,
    const char* name,
    std::array<float, 3>* values
) {
    const cJSON* array = cJSON_GetObjectItemCaseSensitive(parent, name);
    if (!cJSON_IsArray(array) || cJSON_GetArraySize(array) != 3) {
        return false;
    }
    for (int index = 0; index < 3; ++index) {
        const cJSON* item = cJSON_GetArrayItem(array, index);
        if (!cJSON_IsNumber(item) || !std::isfinite(item->valuedouble)) {
            return false;
        }
        const float converted = static_cast<float>(item->valuedouble);
        if (!std::isfinite(converted)) {
            return false;
        }
        (*values)[static_cast<size_t>(index)] = converted;
    }
    return true;
}

bool read_metadata(L3ModelMetadata* metadata) {
    const size_t length = static_cast<size_t>(
        l3_autoencoder_metadata_json_end - l3_autoencoder_metadata_json_start
    );
    cJSON* root = cJSON_ParseWithLength(
        reinterpret_cast<const char*>(l3_autoencoder_metadata_json_start),
        length
    );
    if (root == nullptr || !cJSON_IsObject(root)) {
        cJSON_Delete(root);
        return false;
    }

    const cJSON* version = cJSON_GetObjectItemCaseSensitive(root, "version");
    const cJSON* data_mode = cJSON_GetObjectItemCaseSensitive(root, "data_mode");
    const cJSON* channels = cJSON_GetObjectItemCaseSensitive(root, "channel_order");
    const cJSON* quantization = cJSON_GetObjectItemCaseSensitive(root, "quantization");
    const cJSON* shape = cJSON_GetObjectItemCaseSensitive(root, "input_shape");
    const cJSON* input_scale = cJSON_GetObjectItemCaseSensitive(root, "input_scale");
    const cJSON* input_zero = cJSON_GetObjectItemCaseSensitive(root, "input_zero_point");
    const cJSON* output_scale = cJSON_GetObjectItemCaseSensitive(root, "output_scale");
    const cJSON* output_zero = cJSON_GetObjectItemCaseSensitive(root, "output_zero_point");
    bool valid = cJSON_IsString(version) && version->valuestring != nullptr &&
        std::strlen(version->valuestring) < metadata->version.size() &&
        cJSON_IsString(data_mode) && data_mode->valuestring != nullptr &&
        cJSON_IsArray(channels) && cJSON_GetArraySize(channels) == 3 &&
        cJSON_IsString(quantization) && quantization->valuestring != nullptr &&
        std::strcmp(quantization->valuestring, "int8_full_integer") == 0 &&
        cJSON_IsArray(shape) && cJSON_GetArraySize(shape) == 3 &&
        cJSON_IsNumber(input_scale) && cJSON_IsNumber(input_zero) &&
        cJSON_IsNumber(output_scale) && cJSON_IsNumber(output_zero);

    if (valid) {
        const cJSON* shape_batch = cJSON_GetArrayItem(shape, 0);
        const cJSON* shape_length = cJSON_GetArrayItem(shape, 1);
        const cJSON* shape_channels = cJSON_GetArrayItem(shape, 2);
        const double input_scale_value = input_scale->valuedouble;
        const double output_scale_value = output_scale->valuedouble;
        valid = std::strcmp(data_mode->valuestring, "simulated") == 0;
        for (size_t index = 0; valid && index < kChannelOrder.size(); ++index) {
            const cJSON* channel = cJSON_GetArrayItem(channels, static_cast<int>(index));
            valid = cJSON_IsString(channel) && channel->valuestring != nullptr &&
                std::strcmp(channel->valuestring, kChannelOrder[index]) == 0;
        }
        valid = valid && cJSON_IsNumber(shape_batch) && cJSON_IsNumber(shape_length) &&
            cJSON_IsNumber(shape_channels) && shape_batch->valueint == 1 &&
            shape_length->valueint == 24 && shape_channels->valueint == 3;
        valid = valid && std::isfinite(input_scale_value) &&
            std::isfinite(output_scale_value) && input_scale_value > 0.0 &&
            output_scale_value > 0.0 &&
            std::isfinite(static_cast<float>(input_scale_value)) &&
            std::isfinite(static_cast<float>(output_scale_value)) &&
            input_zero->valueint >= -128 && input_zero->valueint <= 127 &&
            output_zero->valueint >= -128 && output_zero->valueint <= 127;
    }

    if (valid) {
        valid = read_float_array(root, "means", &metadata->means) &&
            read_float_array(root, "stds", &metadata->stds) &&
            read_float_array(root, "channel_thresholds", &metadata->channel_thresholds) &&
            read_number(root, "err_threshold", &metadata->error_threshold);
    }
    if (valid) {
        for (size_t index = 0; index < metadata->stds.size(); ++index) {
            valid = valid &&
                metadata->stds[index] > 0.0F &&
                metadata->channel_thresholds[index] > 0.0F;
        }
        valid = valid && metadata->error_threshold > 0.0F &&
            input_scale->valuedouble > 0.0 &&
            output_scale->valuedouble > 0.0;
    }

    if (valid) {
        std::strncpy(metadata->version.data(), version->valuestring, metadata->version.size() - 1);
        metadata->version.back() = '\0';
        metadata->simulated = true;
        s_input_scale = static_cast<float>(input_scale->valuedouble);
        s_input_zero_point = input_zero->valueint;
        s_output_scale = static_cast<float>(output_scale->valuedouble);
        s_output_zero_point = output_zero->valueint;
    }
    cJSON_Delete(root);
    return valid;
}
}  // namespace

esp_err_t L3Model::initialize() {
    if (s_initialized) {
        return ESP_OK;
    }
    if (!read_metadata(&metadata_)) {
        ESP_LOGE(kTag, "Embedded L3 metadata is invalid or unsupported.");
        return ESP_ERR_INVALID_RESPONSE;
    }

    const size_t model_size = static_cast<size_t>(
        l3_autoencoder_tflite_end - l3_autoencoder_tflite_start
    );
    const tflite::Model* model = tflite::GetModel(l3_autoencoder_tflite_start);
    if (model == nullptr || model->version() != TFLITE_SCHEMA_VERSION || model_size == 0) {
        ESP_LOGE(kTag, "Embedded L3 model has an unsupported schema or is empty.");
        return ESP_ERR_INVALID_RESPONSE;
    }

    static tflite::MicroMutableOpResolver<4> resolver;
    if (
        resolver.AddConv2D() != kTfLiteOk ||
        resolver.AddMaxPool2D() != kTfLiteOk ||
        resolver.AddReshape() != kTfLiteOk ||
        resolver.AddTile() != kTfLiteOk
    ) {
        ESP_LOGE(kTag, "Could not register the exact operator set used by the int8 model.");
        return ESP_FAIL;
    }

    static tflite::MicroInterpreter interpreter(
        model,
        resolver,
        s_tensor_arena,
        sizeof(s_tensor_arena)
    );
    if (interpreter.AllocateTensors() != kTfLiteOk) {
        ESP_LOGE(
            kTag,
            "Tensor arena allocation failed (%u bytes).",
            static_cast<unsigned>(sizeof(s_tensor_arena))
        );
        return ESP_ERR_NO_MEM;
    }
    s_interpreter = &interpreter;
    s_input = s_interpreter->input(0);
    s_output = s_interpreter->output(0);
    if (
        s_input == nullptr || s_output == nullptr ||
        s_input->type != kTfLiteInt8 || s_output->type != kTfLiteInt8 ||
        s_input->bytes != kInputValues || s_output->bytes != kInputValues ||
        s_input->dims->size != 3 || s_output->dims->size != 3 ||
        s_input->dims->data[0] != 1 || s_input->dims->data[1] != 24 ||
        s_input->dims->data[2] != 3 || s_output->dims->data[0] != 1 ||
        s_output->dims->data[1] != 24 || s_output->dims->data[2] != 3 ||
        std::abs(s_input->params.scale - s_input_scale) > 1e-6F ||
        s_input->params.zero_point != s_input_zero_point ||
        std::abs(s_output->params.scale - s_output_scale) > 1e-6F ||
        s_output->params.zero_point != s_output_zero_point
    ) {
        ESP_LOGE(kTag, "The model tensors do not match their embedded metadata.");
        return ESP_ERR_INVALID_RESPONSE;
    }
    s_initialized = true;
    ESP_LOGW(
        kTag,
        "Loaded %s (simulated training data), model bytes=%u, tensor arena=%u bytes.",
        metadata_.version.data(),
        static_cast<unsigned>(model_size),
        static_cast<unsigned>(sizeof(s_tensor_arena))
    );
    return ESP_OK;
}

esp_err_t L3Model::infer(
    const std::array<float, 72>& normalized_input,
    std::array<float, 72>* normalized_output,
    double* elapsed_ms
) {
    if (
        !s_initialized || s_interpreter == nullptr || s_input == nullptr ||
        s_output == nullptr || normalized_output == nullptr || elapsed_ms == nullptr
    ) {
        return ESP_ERR_INVALID_STATE;
    }
    if (normalized_input.size() != kInputValues || s_input->bytes != kInputValues) {
        return ESP_ERR_INVALID_SIZE;
    }

    for (size_t index = 0; index < kInputValues; ++index) {
        const float quantized = std::round(
            normalized_input[index] / s_input_scale +
            static_cast<float>(s_input_zero_point)
        );
        const float clipped = std::clamp(quantized, -128.0F, 127.0F);
        s_input->data.int8[index] = static_cast<int8_t>(clipped);
    }

    const int64_t start_us = esp_timer_get_time();
    const TfLiteStatus invoke_status = s_interpreter->Invoke();
    *elapsed_ms = static_cast<double>(esp_timer_get_time() - start_us) / 1000.0;
    if (invoke_status != kTfLiteOk) {
        return ESP_FAIL;
    }
    for (size_t index = 0; index < kInputValues; ++index) {
        (*normalized_output)[index] =
            (static_cast<float>(s_output->data.int8[index]) -
             static_cast<float>(s_output_zero_point)) * s_output_scale;
    }
    return ESP_OK;
}

const L3ModelMetadata& L3Model::metadata() const {
    return metadata_;
}
