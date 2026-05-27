#ifndef INTELLORA_CONFIG_H
#define INTELLORA_CONFIG_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define INTELLORA_MAX_STR 96U
#define INTELLORA_MAX_TOKEN 160U

typedef enum {
    INTELLORA_WIFI_MODE_AP_ONLY = 0,
    INTELLORA_WIFI_MODE_STA_ONLY = 1,
    INTELLORA_WIFI_MODE_AP_STA = 2,
} intellora_wifi_mode_t;

typedef enum {
    INTELLORA_ADOPTION_FACTORY_NEW = 0,
    INTELLORA_ADOPTION_PENDING = 1,
    INTELLORA_ADOPTION_ADOPTED = 2,
} intellora_adoption_state_t;

typedef struct {
    intellora_wifi_mode_t wifi_mode;
    char ap_ssid[INTELLORA_MAX_STR];
    char wifi_ssid[INTELLORA_MAX_STR];
    char wifi_password[INTELLORA_MAX_STR];
} intellora_network_config_t;

typedef struct {
    bool enabled;
    bool tls_enabled;
    uint16_t port;
    uint16_t keepalive_seconds;
    char host[INTELLORA_MAX_STR];
    char username[INTELLORA_MAX_STR];
    char password[INTELLORA_MAX_STR];
    char client_id[INTELLORA_MAX_STR];
    char topic_prefix[INTELLORA_MAX_STR];
} intellora_mqtt_config_t;

typedef struct {
    intellora_adoption_state_t adoption_state;
    char owner_username[INTELLORA_MAX_STR];
    char owner_email[INTELLORA_MAX_STR];
    char station_id[INTELLORA_MAX_STR];
    char station_name[INTELLORA_MAX_STR];
    char adoption_token[INTELLORA_MAX_TOKEN];
    char station_access_token[INTELLORA_MAX_TOKEN];
} intellora_identity_config_t;

typedef struct {
    intellora_network_config_t network;
    intellora_mqtt_config_t mqtt;
    intellora_identity_config_t identity;
} intellora_runtime_config_t;

void intellora_config_set_defaults(intellora_runtime_config_t *config);

#endif
