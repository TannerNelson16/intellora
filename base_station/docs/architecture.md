# Base Station Architecture

## Core responsibilities

The base station has five jobs:

1. Run a reliable LoRa gateway for Intellora sensor nodes.
2. Provide a first-boot provisioning path over Wi-Fi AP mode.
3. Host a local dashboard on the station IP address.
4. Synchronize state and telemetry with the main Intellora server.
5. Publish sensor data to MQTT for Home Assistant when configured.

## Provisioning flow

1. Device boots with no saved configuration.
2. Device starts soft AP `intellora_base`.
3. User selects `Add Base Station` in the web app or Android app.
4. App instructs the user to join the AP and open the local provisioning page.
5. User enters:
   - home Wi-Fi SSID and password, or
   - chooses AP-only mode
6. App sends an adoption token created by the authenticated user session.
7. Base station exchanges the token with the cloud API for a station credential pair.
8. Device stores:
   - station ID
   - station access token or signed credential
   - owner account identity summary
   - Wi-Fi settings
   - optional MQTT settings
9. Device reboots into normal operation.

## Runtime services

### LoRa service

- Receives uplinks from nodes.
- Tracks RSSI, SNR, last seen, frame counters, and node capabilities.
- Queues outbound downlinks for config, adoption, or acknowledgements.

### Local web service

- Runs on the base station IP address.
- Shows the same core operational view as the main dashboard:
  - station online state
  - node list
  - latest readings
  - signal quality
  - recent events
- Provides local station settings:
  - Wi-Fi mode and credentials
  - MQTT broker settings
  - sync status
  - firmware version
  - reboot and maintenance actions

### Cloud sync service

- Registers adopted stations with the main backend.
- Pushes telemetry in near-real-time when connected.
- Falls back to buffered uploads when the internet is unavailable.
- Pulls account-managed settings such as MQTT credentials and future automation rules.

### MQTT service

- Connects to user-provided broker credentials.
- Publishes per-node sensor state topics.
- Publishes Home Assistant MQTT discovery payloads.
- Retries and backoffs without blocking LoRa processing.

## Authentication model

The base station should not invent a separate local username/password.

- Ownership begins with an account adoption token minted by the main web app or Android app.
- The local dashboard trusts the adopted account identity and should use station-scoped credentials derived from that adoption flow.
- For remote cloud actions, the station authenticates with its own station credential, not the user password.

For the local dashboard, the safe implementation direction is:

- use a station-issued local session after successful adoption
- allow the main app to mint time-limited local login tokens
- avoid storing the user password on the base station

That preserves the intent of "adopted from the user account credentials" without copying raw account passwords onto an embedded device.

## Sync strategy

- Sensor uplinks:
  Send immediately when internet is available.
- Heartbeats and health:
  Send on a slower interval, such as every 30 to 60 seconds.
- Configuration pull:
  Poll periodically and also after local config changes.
- Buffered telemetry:
  Flush after reconnect, oldest first, with bounded storage.

## Embedded boundaries

The ESP32-S3 firmware should be split into these components:

- radio driver
- protocol codec
- node registry
- configuration storage
- Wi-Fi manager
- local HTTP server
- cloud API client
- MQTT publisher
- persistence and telemetry queue
