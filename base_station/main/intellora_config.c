#include "intellora_config.h"

#include <string.h>

void intellora_config_set_defaults(intellora_runtime_config_t *config)
{
    if (config == NULL) {
        return;
    }

    memset(config, 0, sizeof(*config));
    config->network.wifi_mode = INTELLORA_WIFI_MODE_AP_STA;
    config->mqtt.port = 1883;
    config->mqtt.keepalive_seconds = 60;
    config->identity.adoption_state = INTELLORA_ADOPTION_FACTORY_NEW;

    strncpy(config->network.ap_ssid, "intellora_base", sizeof(config->network.ap_ssid) - 1U);
    strncpy(config->mqtt.topic_prefix, "intellora", sizeof(config->mqtt.topic_prefix) - 1U);
}
