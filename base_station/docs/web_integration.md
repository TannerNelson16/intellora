# Web And App Integration

## Main web app changes

The parent Flask app needs new product surfaces beyond the current dashboard shell.

### Account dashboard

- Add `Add Base Station` action.
- Show adoption state:
  - unadopted
  - provisioning
  - online
  - offline
- Show local-IP hint when recently reported by the station.
- Show MQTT status and whether Home Assistant export is enabled.

### Required backend capabilities

- Create adoption tokens for logged-in users.
- Exchange adoption tokens for station credentials.
- Accept station check-ins and telemetry uploads.
- Store MQTT settings at the account or station level.
- Let the station fetch effective MQTT settings.
- Store node inventory and latest sensor values.

### Future Android app

The Android app should mirror the same adoption flow as the web app:

1. Authenticated user taps `Add Base Station`.
2. App discovers instructions for joining `intellora_base`.
3. App sends Wi-Fi credentials and adoption token to the local station page or API.
4. App waits for the station to appear online in the user account.

## Data model additions

The current parent schema has `base_stations` and `sensors`, but it is missing several fields needed for the appliance model:

- base station adoption state
- station-local IP address
- station auth credential metadata
- last cloud sync timestamp
- MQTT broker host, port, username, topic prefix, TLS mode
- per-station or inherited MQTT settings source
- node inventory metadata and telemetry history

## Dashboard parity goal

The local station dashboard should intentionally resemble the cloud dashboard, but it should prioritize:

- latest sensor state
- node connectivity
- MQTT/Home Assistant status
- internet sync status
- local maintenance actions

The cloud dashboard should remain the system of record for:

- account ownership
- multi-station overview
- remote configuration
- long-term history
- mobile access
