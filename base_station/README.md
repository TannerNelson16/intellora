# Intellora Base Station Firmware

This directory contains the embedded firmware workspace for the Intellora base station. The target is an ESP32-S3 paired with a LoRa radio, a local web server, optional MQTT publishing for Home Assistant, and a bridge back to the existing Intellora web stack in the parent directory.

## Language choice

The default direction here is `C` with ESP-IDF.

Why:

- The future sensor nodes are expected to run on ESP32-C3-class hardware with tighter flash, RAM, and power budgets.
- A shared C protocol and radio layer keeps packet handling consistent between base station and edge nodes.
- ESP-IDF gives direct control over SPI, GPIO interrupts, sleep behavior, and radio timing without the overhead or ecosystem fragmentation of MicroPython.

Where Python still fits:

- Host-side provisioning tools
- Test fixtures and packet simulators
- Server-side ingestion in the parent Flask app

## Initial architecture

- `main/app_main.c`
  Boot path and top-level firmware orchestration.
- `main/intellora_protocol.c`
  Packet encoding and decoding shared by the base station and future nodes.
- `main/intellora_board.c`
  Board-specific defaults and a stub LoRa bring-up path.

## Product shape

The base station is intended to be a user-owned appliance, not a manually configured dev board.

- First boot behavior:
  The device starts as a Wi-Fi access point with SSID `intellora_base`.
- Adoption flow:
  The user starts "Add Base Station" from the main web app or future Android app, connects to the base station AP, then provides home Wi-Fi credentials or leaves the station in AP-only mode.
- Account linking:
  The app issues an adoption token. The base station exchanges that token for a long-lived station credential and becomes attached to the logged-in user account.
- Local operation:
  The base station exposes a local dashboard on its LAN IP address and uses the account identity established during adoption.
- Sensor management:
  Once adopted, the station can provision and manage LoRa sensor nodes.
- Automation:
  The user can configure MQTT locally on the base station or from the main web app. Sensor entities should then appear automatically in Home Assistant.

## Planned system shape

1. ESP32-S3 base station receives LoRa frames from sensor nodes.
2. The base station validates and normalizes packets into a compact internal format.
3. A local HTTP server exposes provisioning, dashboard, and MQTT settings on the station IP.
4. A Wi-Fi uplink task forwards readings, health, and configuration state to the Intellora web backend.
5. An MQTT publisher mirrors sensor state into Home Assistant when enabled.
6. The web app exposes device state, history, provisioning, and node management.

## Expected next steps

1. Select the actual ESP32-S3 LoRa hardware module.
2. Replace the placeholder pin map in `main/include/intellora_board.h`.
3. Add a real radio driver for the chosen chip, likely SX1276/78 or SX1262.
4. Add Wi-Fi AP/station provisioning plus a local HTTP server.
5. Add backend adoption, registration, and telemetry upload endpoints in the parent app.
6. Add MQTT configuration and Home Assistant auto-discovery publishing.
7. Extend the parent Flask schema and routes for station adoption, readings, node inventory, and account-managed MQTT settings.

## Build

This is an ESP-IDF project skeleton.

```bash
idf.py set-target esp32s3
idf.py build
```

## Protocol notes

The initial packet format is intentionally small and fixed-width in the header:

- `version`
- `message_type`
- `flags`
- `node_id`
- `sequence`
- `payload_length`
- `payload`
- `checksum`

That keeps the frame simple enough for low-power sensor nodes while still supporting acknowledgements, capability announcements, telemetry, and config updates later.

## Design references

- [docs/architecture.md](/home/nelsonserver/websites/intellora/base_station/docs/architecture.md)
- [docs/web_integration.md](/home/nelsonserver/websites/intellora/base_station/docs/web_integration.md)
