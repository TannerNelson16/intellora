#include "intellora_board.h"

#include "esp_log.h"

static const char *TAG = "intellora_board";

static const intellora_board_config_t default_config = {
    .spi_mosi_gpio = 11,
    .spi_miso_gpio = 13,
    .spi_sclk_gpio = 12,
    .radio_cs_gpio = 10,
    .radio_reset_gpio = 9,
    .radio_busy_gpio = 14,
    .radio_dio1_gpio = 3,
};

const intellora_board_config_t *intellora_board_default_config(void)
{
    return &default_config;
}

esp_err_t intellora_board_init(void)
{
    const intellora_board_config_t *config = intellora_board_default_config();

    ESP_LOGI(TAG, "Initializing base station board");
    ESP_LOGI(
        TAG,
        "LoRa SPI pins mosi=%d miso=%d sclk=%d cs=%d reset=%d busy=%d dio1=%d",
        config->spi_mosi_gpio,
        config->spi_miso_gpio,
        config->spi_sclk_gpio,
        config->radio_cs_gpio,
        config->radio_reset_gpio,
        config->radio_busy_gpio,
        config->radio_dio1_gpio
    );

    // This is a placeholder until the exact radio module and driver are selected.
    return ESP_OK;
}
