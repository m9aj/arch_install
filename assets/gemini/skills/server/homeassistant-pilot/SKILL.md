---
name: homeassistant-pilot
description: >
  Manage Home Assistant (`https://ha.moganti.us`) locally on this host: inspect states,
  create/update/delete native automations, manage light groups and entity/device registry
  (hiding RGB indicators, renaming display names), and integrate TeslaMate/humidity/garage entities.
---

# Home Assistant Pilot Skill

This skill documents the **Home Assistant** setup (`https://ha.moganti.us`, `homeassistant.container` locally on this host with `Network=host`) and how to manage it safely via API.

---

## 1. Connection & Authentication

- **External/Internal URL:** `https://ha.moganti.us`
- **Token File locally on this host:** `~/Projects/API Tokens/.ha_token` (`chmod 600` inside `chmod 700` folder — never print token contents)
- **Podman Secret in `hermes`:** `ha_token` (mapped to `HA_TOKEN`, with `HA_URL=https://ha.moganti.us`)
- **Hermes CLI Helper:** `podman exec hermes /opt/data/scripts/ha_cli.py ...`
  - `ping`, `states [--domain light]`, `call <domain> <service> [--entity-id ...] [--data '{...}']`
  - `automations`, `create-automation --id <slug> --config '<json>'`, `delete-automation <slug>`

---

## 2. APIs for Automations, Registry, & Helpers

- **Automations (REST):**
  - `GET /api/config/automation/config/<id>` — inspect existing automation JSON
  - `POST /api/config/automation/config/<id>` — create/update native automation (use modern syntax: `triggers`, `conditions`, `actions`, `trigger`, `action`)
  - `POST /api/services/automation/reload` — reload after changes
- **Entity & Device Registry (WebSocket `wss://ha.moganti.us/api/websocket`):**
  - `config/entity_registry/list` & `config/entity_registry/update` (set `hidden_by: "user"` or clean `name` without changing `entity_id`)
  - `config/device_registry/list` & `config/device_registry/update` (set `name_by_user`)
- **UI-Editable Helpers (Config Flow REST):**
  - `POST /api/config/config_entries/flow` (`{"handler": "group", "show_advanced_options": false}`) -> menu step `{"next_step_id": "light"}` -> `{"name": "...", "entities": [...], "hide_members": false}`

---

## 3. Key Entities, Groups & Naming Conventions

- **Light Groups:**
  - `light.all_room_lights` — 9 Load Control room lights (`Bedroom Light`, `Loft Main Light`, `Guest Bedroom Light`, `Dining Room Light`, `Kitchen Light`, `Dining Room Champagne Lights`, `Living Room Light`, `Stairway Light`, `Stairway Aux Light`).
  - `light.all_rgb_indicators` — 13 switch RGB indicator LEDs (all hidden from UI via `hidden_by: "user"`, along with `light.garage_door_dnd`).
- **Climate:** `climate.downstairs_downstairs` (`Downstairs`), `climate.upstairs_upstairs` (`Upstairs`) — preset modes: `none`, `eco`.
- **Garage & Presence:** `cover.garage_door`, `binary_sensor.garage_door_problem`, `person.ajay_moganti`, `notify.mobile_app_pixel`.
- **Humidity Sensor + Switch Pairs:**
  - Bedroom: `sensor.bedroom_humidity_sensor_humidity` → `switch.bedroom_humidity_sensor_switch_load_control`
  - Loft Bathroom: `sensor.loft_bathroom_humidifier_humidity` → `switch.loft_bathroom_humidifier_switch_load_control`
  - Laundry: `sensor.humidity_humidity` → `switch.humidity_switch_load_control`
  - Guest Bathroom: `sensor.guest_bathroom_humidity_humidity` → `switch.guest_bathroom_humidity_switch_load_control`
- **TeslaMate Sensors (`Atom` & `Sol`):**
  - `sensor.atom_atom_battery_level`, `sensor.atom_atom_state`, `sensor.atom_atom_geofence` (`Home` geofence configured in TeslaMate), `binary_sensor.atom_atom_plugged_in`, `binary_sensor.atom_atom_locked` (and corresponding `tesla_*` entities for `Sol`).

---

## 4. Safety & Conventions

- **Never change `entity_id`** when cleaning display names—always update `name` / `name_by_user` in the registry so existing automations and groups keep working.
- **Hide, don't disable** `*_rgb_indicator` entities so status-LED automations (like `garage_open_rgb_red` / `garage_closed_rgb_off`) keep working.
- **Garage automation guardrails:** Any arrival automation for `cover.garage_door` must require `sensor.atom_atom_state == "driving"` and `cover.garage_door == "closed"` (plus 1-tap Pixel confirmation).
