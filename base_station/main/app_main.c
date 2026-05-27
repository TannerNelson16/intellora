#include <string.h>

#include "esp_err.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "intellora_board.h"
#include "intellora_config.h"
#include "intellora_protocol.h"
#include "intellora_web.h"

static const char *TAG = "intellora_main";

static void log_boot_packet_example(void)
{
    intellora_packet_t packet = {
        .version = INTELLORA_PROTOCOL_VERSION,
        .message_type = INTELLORA_MSG_HELLO,
        .flags = 0,
        .node_id = 0x0001,
        .sequence = 1,
        .payload_length = 15,
        .checksum = 0,
    };
    uint8_t encoded[INTELLORA_MAX_FRAME_SIZE];
    size_t encoded_length = 0;
    uint16_t checksum = 0;

    memcpy(packet.payload, "base-station-v1", packet.payload_length);

    if (!intellora_protocol_encode(&packet, encoded, sizeof(encoded), &encoded_length)) {
        ESP_LOGE(TAG, "Failed to encode boot packet");
        return;
    }

    checksum = (uint16_t)(((uint16_t)encoded[encoded_length - 2] << 8) | encoded[encoded_length - 1]);
    ESP_LOGI(TAG, "Encoded boot packet length=%u checksum=0x%04x", (unsigned)encoded_length, checksum);
}

void app_main(void)
{
    esp_err_t err = intellora_board_init();
    intellora_runtime_config_t runtime_config;

    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Board init failed: %s", esp_err_to_name(err));
        return;
    }

    intellora_config_set_defaults(&runtime_config);

    ESP_LOGI(TAG, "Intellora base station firmware starting");
    ESP_LOGI(
        TAG,
        "Provisioning defaults ap_ssid=%s wifi_mode=%d adoption_state=%d mqtt_enabled=%d",
        runtime_config.network.ap_ssid,
        runtime_config.network.wifi_mode,
        runtime_config.identity.adoption_state,
        runtime_config.mqtt.enabled
    );
    log_boot_packet_example();

    err = intellora_web_start(&runtime_config);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Local web server failed to start: %s", esp_err_to_name(err));
    }

    while (true) {
        ESP_LOGI(TAG, "Base station idle loop; radio driver and uplink not yet attached");
        vTaskDelay(pdMS_TO_TICKS(10000));
    }
}
