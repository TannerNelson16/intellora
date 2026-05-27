#ifndef INTELLORA_BOARD_H
#define INTELLORA_BOARD_H

#include <stdint.h>

#include "esp_err.h"

typedef struct {
    int spi_mosi_gpio;
    int spi_miso_gpio;
    int spi_sclk_gpio;
    int radio_cs_gpio;
    int radio_reset_gpio;
    int radio_busy_gpio;
    int radio_dio1_gpio;
} intellora_board_config_t;

const intellora_board_config_t *intellora_board_default_config(void);
esp_err_t intellora_board_init(void);

#endif
