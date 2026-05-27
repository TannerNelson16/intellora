#include "intellora_web.h"

#include <stdio.h>
#include <string.h>

#include "cJSON.h"
#include "esp_http_server.h"
#include "esp_log.h"

static const char *TAG = "intellora_web";
static httpd_handle_t server_handle = NULL;
static intellora_runtime_config_t *runtime_config = NULL;

static void copy_json_string(cJSON *object, const char *name, char *destination, size_t destination_size)
{
    cJSON *value = cJSON_GetObjectItemCaseSensitive(object, name);
    if (cJSON_IsString(value) && value->valuestring != NULL && destination_size > 0U) {
        strncpy(destination, value->valuestring, destination_size - 1U);
        destination[destination_size - 1U] = '\0';
    }
}

static esp_err_t root_get_handler(httpd_req_t *request)
{
    char page[2048];
    int written = snprintf(
        page,
        sizeof(page),
        "<!doctype html>"
        "<html lang='en'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>Intellora Base Station</title>"
        "<style>"
        "body{font-family:Trebuchet MS,Segoe UI,sans-serif;background:#0b0714;color:#f4edff;margin:0;padding:24px;}"
        ".card{max-width:920px;margin:0 auto;background:#1b1030;border:1px solid rgba(255,255,255,.08);border-radius:20px;padding:24px;}"
        ".row{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;margin-top:16px;}"
        ".metric{padding:14px;border-radius:16px;background:rgba(255,255,255,.03);}"
        "code{background:rgba(255,255,255,.06);padding:.2rem .45rem;border-radius:8px;display:inline-block;}"
        "</style></head><body><div class='card'>"
        "<p>Intellora local dashboard</p>"
        "<h1>%s</h1>"
        "<p>This base station serves its local control surface on the station IP. Provisioning and MQTT updates are available through the local API.</p>"
        "<div class='row'>"
        "<div class='metric'><strong>Adoption state</strong><p>%d</p></div>"
        "<div class='metric'><strong>Wi-Fi mode</strong><p>%d</p></div>"
        "<div class='metric'><strong>AP SSID</strong><p><code>%s</code></p></div>"
        "<div class='metric'><strong>MQTT enabled</strong><p>%s</p></div>"
        "</div>"
        "<p style='margin-top:20px'>Endpoints: <code>GET /api/status</code> <code>POST /api/provision</code> <code>POST /api/mqtt</code></p>"
        "</div></body></html>",
        runtime_config->identity.station_name[0] ? runtime_config->identity.station_name : "Unadopted Base Station",
        runtime_config->identity.adoption_state,
        runtime_config->network.wifi_mode,
        runtime_config->network.ap_ssid,
        runtime_config->mqtt.enabled ? "yes" : "no"
    );

    if (written <= 0) {
        return ESP_FAIL;
    }

    httpd_resp_set_type(request, "text/html; charset=utf-8");
    return httpd_resp_send(request, page, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t status_get_handler(httpd_req_t *request)
{
    char body[1024];
    int written = snprintf(
        body,
        sizeof(body),
        "{\"station_name\":\"%s\",\"owner_username\":\"%s\",\"adoption_state\":%d,"
        "\"wifi_mode\":%d,\"ap_ssid\":\"%s\",\"wifi_ssid\":\"%s\",\"mqtt_enabled\":%s,"
        "\"mqtt_host\":\"%s\",\"mqtt_topic_prefix\":\"%s\"}",
        runtime_config->identity.station_name,
        runtime_config->identity.owner_username,
        runtime_config->identity.adoption_state,
        runtime_config->network.wifi_mode,
        runtime_config->network.ap_ssid,
        runtime_config->network.wifi_ssid,
        runtime_config->mqtt.enabled ? "true" : "false",
        runtime_config->mqtt.host,
        runtime_config->mqtt.topic_prefix
    );

    if (written <= 0) {
        return ESP_FAIL;
    }

    httpd_resp_set_type(request, "application/json");
    return httpd_resp_send(request, body, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t provision_post_handler(httpd_req_t *request)
{
    char body[768];
    cJSON *root;
    cJSON *ap_only;

    if (request->content_len <= 0 || request->content_len >= (int)sizeof(body)) {
        return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "invalid_body");
    }

    if (httpd_req_recv(request, body, request->content_len) <= 0) {
        return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "read_failed");
    }
    body[request->content_len] = '\0';

    root = cJSON_Parse(body);
    if (root == NULL) {
        return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "invalid_json");
    }

    copy_json_string(root, "station_name", runtime_config->identity.station_name, sizeof(runtime_config->identity.station_name));
    copy_json_string(root, "owner_username", runtime_config->identity.owner_username, sizeof(runtime_config->identity.owner_username));
    copy_json_string(root, "owner_email", runtime_config->identity.owner_email, sizeof(runtime_config->identity.owner_email));
    copy_json_string(root, "adoption_token", runtime_config->identity.adoption_token, sizeof(runtime_config->identity.adoption_token));
    copy_json_string(root, "wifi_ssid", runtime_config->network.wifi_ssid, sizeof(runtime_config->network.wifi_ssid));
    copy_json_string(root, "wifi_password", runtime_config->network.wifi_password, sizeof(runtime_config->network.wifi_password));

    ap_only = cJSON_GetObjectItemCaseSensitive(root, "ap_only");
    runtime_config->network.wifi_mode = cJSON_IsTrue(ap_only) ? INTELLORA_WIFI_MODE_AP_ONLY : INTELLORA_WIFI_MODE_AP_STA;
    runtime_config->identity.adoption_state = INTELLORA_ADOPTION_PENDING;

    cJSON_Delete(root);

    ESP_LOGI(TAG, "Provisioning updated for station_name=%s wifi_mode=%d", runtime_config->identity.station_name, runtime_config->network.wifi_mode);
    httpd_resp_set_type(request, "application/json");
    return httpd_resp_sendstr(request, "{\"status\":\"saved\",\"next_step\":\"exchange_adoption_token\"}");
}

static esp_err_t mqtt_post_handler(httpd_req_t *request)
{
    char body[768];
    cJSON *root;
    cJSON *enabled;
    cJSON *tls_enabled;

    if (request->content_len <= 0 || request->content_len >= (int)sizeof(body)) {
        return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "invalid_body");
    }

    if (httpd_req_recv(request, body, request->content_len) <= 0) {
        return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "read_failed");
    }
    body[request->content_len] = '\0';

    root = cJSON_Parse(body);
    if (root == NULL) {
        return httpd_resp_send_err(request, HTTPD_400_BAD_REQUEST, "invalid_json");
    }

    enabled = cJSON_GetObjectItemCaseSensitive(root, "enabled");
    tls_enabled = cJSON_GetObjectItemCaseSensitive(root, "tls_enabled");

    runtime_config->mqtt.enabled = cJSON_IsTrue(enabled);
    runtime_config->mqtt.tls_enabled = cJSON_IsTrue(tls_enabled);
    copy_json_string(root, "host", runtime_config->mqtt.host, sizeof(runtime_config->mqtt.host));
    copy_json_string(root, "username", runtime_config->mqtt.username, sizeof(runtime_config->mqtt.username));
    copy_json_string(root, "password", runtime_config->mqtt.password, sizeof(runtime_config->mqtt.password));
    copy_json_string(root, "client_id", runtime_config->mqtt.client_id, sizeof(runtime_config->mqtt.client_id));
    copy_json_string(root, "topic_prefix", runtime_config->mqtt.topic_prefix, sizeof(runtime_config->mqtt.topic_prefix));

    cJSON_Delete(root);

    ESP_LOGI(TAG, "MQTT updated enabled=%d host=%s", runtime_config->mqtt.enabled, runtime_config->mqtt.host);
    httpd_resp_set_type(request, "application/json");
    return httpd_resp_sendstr(request, "{\"status\":\"saved\"}");
}

esp_err_t intellora_web_start(intellora_runtime_config_t *config)
{
    httpd_config_t http_config = HTTPD_DEFAULT_CONFIG();
    httpd_uri_t root_uri = {
        .uri = "/",
        .method = HTTP_GET,
        .handler = root_get_handler,
        .user_ctx = NULL,
    };
    httpd_uri_t status_uri = {
        .uri = "/api/status",
        .method = HTTP_GET,
        .handler = status_get_handler,
        .user_ctx = NULL,
    };
    httpd_uri_t provision_uri = {
        .uri = "/api/provision",
        .method = HTTP_POST,
        .handler = provision_post_handler,
        .user_ctx = NULL,
    };
    httpd_uri_t mqtt_uri = {
        .uri = "/api/mqtt",
        .method = HTTP_POST,
        .handler = mqtt_post_handler,
        .user_ctx = NULL,
    };
    esp_err_t err;

    if (config == NULL) {
        return ESP_ERR_INVALID_ARG;
    }

    runtime_config = config;
    http_config.max_uri_handlers = 8;

    err = httpd_start(&server_handle, &http_config);
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "Failed to start HTTP server: %s", esp_err_to_name(err));
        return err;
    }

    httpd_register_uri_handler(server_handle, &root_uri);
    httpd_register_uri_handler(server_handle, &status_uri);
    httpd_register_uri_handler(server_handle, &provision_uri);
    httpd_register_uri_handler(server_handle, &mqtt_uri);
    ESP_LOGI(TAG, "Local web server started");
    return ESP_OK;
}
