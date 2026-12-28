# BM6 Pro Battery Monitor

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Validate](https://github.com/ilVolpi/bm6-pro/actions/workflows/validate.yml/badge.svg)](https://github.com/ilVolpi/bm6-pro/actions/workflows/validate.yml)

A local Bluetooth Low Energy (BLE) custom integration and built-in dashboard for **BM6 12V Battery Monitors** in Home Assistant, designed for multi-vehicle setups and ESP32/ESP32-S3 Bluetooth Proxies.

> **Release (`v0.8.4`):** Adds **Two-Phase Full Flash History Report & Merge/Overwrite** (`Full History` modal + `Sync Full History` diagnostic button), configurable **Auto-Reconcile LTS History (`0–24 h`)**, and dedicated **Live NOW** time-bounded GATT streaming (`5 min – 24 h`) with CSV logging and live UI sparkline — building on `v0.8.2` BLE proxy hardening, the mobile-responsive `BM6 Pro` sidebar dashboard, native HA Device Triggers, and the official multi-vehicle alert Blueprint. Please report hardware quirks, firmware variants, or UI issues via [GitHub Issues](https://github.com/ilVolpi/bm6-pro/issues).

---

## Key Features

- **Built-In `BM6 Pro` Sidebar Panel (Zero External Frontend Dependencies):** Automatically registers a native Home Assistant sidebar dashboard displaying every configured BM6 with a 4-color traffic-light advisory banner, chemistry-calibrated SVG voltage gauges, `1h / 12h / 24h / 7d / 30d / All / Custom` adaptive Recorder/LTS voltage trend charts, live radial BLE poll countdown rings, and interactive 100 Hz cranking waveform graphs (with archive browsing up to the last 30 starts). Users who prefer not to see it can hide it per-user from Home Assistant's native *Profile → Sidebar* settings.
- **Per-Proxy Serialized BLE Concurrency & Hardened GATT Transport:** Defaults to 1 serialized connection slot per BLE proxy/scanner (`max_concurrent_ble = 1`, configurable 1–3) to prevent ESP32 Bluetooth Proxy contention while enabling true parallel polling across multiple proxies. Uses dynamic `ble_device_callback` failover on retry, fail-fast mid-session disconnect handling with bounded teardown timeouts, and adaptive post-poll cooldown (`0.5 s` after success, `2.0 s` after connection errors).
- **Proxy-Offline Presence Guard & Stuck-Slot Diagnostics (`Presence`):** Tracks passive BLE advertisements using monotonic scanner timestamps, suppresses mid-poll `Away` transitions while actively queued or polling, and monitors BLE proxy health. If the proxy goes offline, presence freezes (`unavailable`) instead of firing false `Away` transitions. If a vehicle disappears right after a `Disconnected` / `ESP_GATT_ERROR` failure with zero subsequent advertisements, BM6 Pro logs a diagnostic `WARNING` and flags `suspected_stuck_proxy_slot` on `Presence`. Presence cursors (`last_departed`, `last_returned`, `last_seen`, `last_history_sync`) are persisted across restarts in `.storage/`.
- **4-Level Traffic-Light Battery Advisory & Real `dV/dt` Discharge Detection:** Consolidates charge urgency into a single 4-level traffic light (`ok` Green → `charge_recommended` Yellow → `charge_asap` Red → `damage_risk` Purple) with `+0.05 V` hysteresis, `48 h` / `24 h` time-in-state escalation, proactive `<= 24 h` ETA pre-warning (from 1–7 day standby drift), and an OLS `dV/dt` active discharge detector (`30–60 min` window with `90 min` surface-charge lockout). Cranking CCA degradation (`degraded`) is tracked separately on **Cranking Status**.
- **Multi-Week Offline Flash History Backfill (`d15505`):** Automatically retrieves buffered 2-minute flash samples upon real `Away → Home` transitions or Home Assistant downtime (up to the full `uint16` ceiling of `65,535` records / ~70 days of physical NOR flash, with automatic firmware clamping), verifies transfer integrity against the firmware's `fffefe` byte counter, discards partial boundary hours, and imports only missing completed hours into Home Assistant Long-Term Statistics (`HA 2025.11+` / `2026.11+` `StatisticMeanType.ARITHMETIC` compatible).
- **Engine Cranking Analysis & Long-Term Archive (`d15503`):** Performs a lightweight (`0.4 s`) cranking check on every poll and captures the 100 Hz cranking voltage waveform, cranking voltage, cranking duration (`ms`), status (`normal` / `low` / `degraded`), and calibrated timestamp (`TIMESTAMP`). Archives up to **1,460** cranking curves (~2 years at 2 starts/day) in `.storage/` (outside the Recorder DB) and exports JSON snapshots to `/config/www/bm6_pro/`.
- **Hardware Replacement Reconfigure Flow:** Swap a faulty BM6 unit in-place without losing entity IDs, Recorder history, Long-Term Statistics, or archived cranking curves.
- **Battery Chemistry Profiles:** Supports **Standard Lead-Acid**, **AGM**, **EFB**, **GEL**, **Lithium (LiFePO4)**, and **Custom** voltage curves, with selectable native BM6 SoC or voltage-mapped SoC.
- **Native Home Assistant Device Triggers (`device_trigger.py`):** Create UI automations directly from any BM6 vehicle device (*Battery requires charging*, *Charge urgent*, *Damage risk*, *Returned to OK*, *Degraded cranking (Weak CCA)*, *Vehicle returned / went away*) with optional `for` duration support.

---

## Built-In Sidebar Panel (`BM6 Pro`)

When at least one BM6 sensor is configured, **BM6 Pro** automatically appears in your Home Assistant left sidebar (`mdi:car-battery`). It adapts automatically to your Home Assistant **Light/Dark theme** and **English/Italian language** and requires no HACS frontend cards:

- **Fleet Summary Bar:** Instant counts of total vehicles, in-range, actively charging, and requiring attention.
- **4-Color Traffic-Light Banner:** Green (`OK`), Yellow (`Charge Recommended`), Red (`Charge ASAP`), Purple (`Damage Risk`) with reason tags and proactive ETA estimates.
- **Chemistry-Calibrated Voltage Gauge:** Colored arc zones mapped dynamically to each vehicle's exact battery profile (`Lead-Acid`, `AGM`, `EFB`, `GEL`, `LiFePO4`, `Custom`), alongside SoC, Temperature, State, and Drift/Lockout guard.
- **Interactive Adaptive Voltage Trend (`1h / 12h / 24h / 7d / 30d / All / Custom`):** Automatically switches between raw Recorder states (`<= 6h` for exact per-poll precision), `5-minute` stats (`<= 48h`), `hourly` LTS (`<= 45d`), and `daily`/`weekly` LTS (`All`), with gap segmentation and Yellow/Red threshold guides.
- **Interactive 100 Hz Cranking Waveform:** Plots the captured starter voltage dip (`10 ms/sample`), highlights the minimum voltage, and lets you browse archived cranking events.
- **Full History Report & `Live NOW` Streaming:** Compare the BM6's 2-minute flash memory directly against Home Assistant Recorder LTS (`Missing / Matching / Differing` hours) and choose **Merge Missing**, **Overwrite Differing**, or **Discard**; or launch a dedicated time-bounded **Live NOW** (`5 min – 24 h`) stream with a live sparkline and one-click CSV export (`/config/bm6_pro_live/`).

*Tip:* To hide the sidebar entry for an individual user account, press and hold the Home Assistant sidebar header (or go to **Profile → Change the order and hide items from the sidebar**).

---

## Official Alert Blueprint (One-Click Import)

Instead of creating manual automations for each vehicle, import the official **Multi-Vehicle Battery & Cranking Alert Blueprint** directly into Home Assistant:

[![Open your Home Assistant instance and show the blueprint import dialog with a specific blueprint pre-filled.](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fraw.githubusercontent.com%2FilVolpi%2Fbm6-pro%2Fmain%2Fblueprints%2Fautomation%2Fbm6_pro_battery_alert.yaml)

Direct raw Blueprint URL (for manual import in **Settings → Automations & Scenes → Blueprints → Import Blueprint**):
`https://raw.githubusercontent.com/ilVolpi/bm6-pro/main/blueprints/automation/bm6_pro_battery_alert.yaml`

**What it handles with a single automation:**
- Monitors **all selected BM6 vehicles** via their `Battery Advisory` sensors (`Yellow` / `Red` / `Purple` configurable threshold), ignoring startup and proxy-offline `unavailable` noise.
- **Auto-clears notifications** (both Home Assistant sidebar Persistent Notifications and Mobile App push notifications via `tag` / `clear_notification`) when a battery returns to `OK` or starts charging.
- **Tap-to-open `/bm6-pro`:** Tapping a push notification on Android or iOS opens the built-in `BM6 Pro` sidebar panel directly.
- **Degraded Cranking (Weak CCA) alerts:** Listens to `bm6_pro_cranking_recorded` for monitored vehicles and warns when starter cranking is weak despite a charged battery.
- **Quiet Hours & Custom Actions:** Suppresses non-critical alerts overnight (Purple `Damage Risk` always bypasses quiet hours) and exposes `custom_actions` for Telegram, Pushover, Email, or TTS.

---

## Entities Created per Vehicle

| Entity | Platform | Category | Description |
| :--- | :--- | :--- | :--- |
| **Voltage** | `sensor` (`V`) | Primary | Instantaneous battery terminal voltage |
| **State of Charge** | `sensor` (`%`) | Primary | Battery SoC (native BM6 algorithm or voltage curve) |
| **Temperature** | `sensor` (`°C`) | Primary | Battery terminal temperature |
| **State** | `sensor` (`enum`) | Primary | `charging`, `resting`, `discharging` (OLS `dV/dt`), `low`, `away`, `unknown` |
| **Battery Advisory** | `sensor` (`enum`) | Primary | 4-level traffic light: `ok` (Green), `charge_recommended` (Yellow), `charge_asap` (Red), `damage_risk` (Purple), `unknown` |
| **Cranking Voltage** | `sensor` (`V`) | Primary | Latest cranking voltage dip, with pre-crank drop and 100 Hz waveform attributes |
| **Cranking Duration** | `sensor` (`ms`) | Primary | Starter cranking duration for native HA history and LTS trends |
| **Cranking Status** | `sensor` (`enum`) | Primary | `normal`, `low`, `degraded` (weak cranking despite charged battery), `unknown` |
| **Last Cranking** | `sensor` (`timestamp`) | Primary | Exact date/time and live relative age of the latest cranking event |
| **Presence** | `binary_sensor` (`presence`) | Primary | Vehicle BLE presence within range (freezes `unavailable` if proxy is offline; exposes `suspected_stuck_proxy_slot`, `consecutive_errors`, and `last_connect_error`) |
| **Compensated Voltage (25°C)** | `sensor` (`V`) | Diagnostic | Temperature-normalized resting voltage (`+1.2 mV/°C` OCV lead-acid compensation) |
| **BLE Signal (RSSI)** | `sensor` (`dBm`) | Diagnostic | Passive BLE signal strength |
| **Sync Now** | `button` | Diagnostic | Triggers an immediate serialized BLE poll (`80` history records + cranking + live) |
| **Sync Full History** | `button` | Diagnostic | Downloads full BM6 flash history (`65,535` max) and merges only missing hours into Recorder LTS |

---

## Services & Events

### `bm6_pro.sync_now`
Forces an immediate serialized BLE poll with optional custom or full flash history retrieval and returns transfer integrity diagnostics (`ack_count`, `trailer_records`, `parsed_samples`, `chunks`, `integrity_ok`, `elapsed_ms`, `imported_hours`, `skipped_existing_hours`, `raw_dump_path`, `skipped_reason`).

```yaml
action: bm6_pro.sync_now
data:
  device_id: "<select vehicle>"  # Optional UI picker (or use mac; omit both to sync all vehicles)
  full_history: true             # Requests 65535 records (firmware auto-clamps to actual flash)
  import_to_recorder: true       # Imports verified full completed hours into HA Long-Term Statistics
  overwrite_existing: false      # Default false fills only missing hours; set true to force rewrite
  save_raw_dump: false           # Optional: archive raw decrypted hex dump to /config/bm6_pro_dumps/
```

### `bm6_pro.get_cranking_history`
Returns archived 100 Hz cranking curves stored in `.storage/` (up to `1,460` events per vehicle).

```yaml
action: bm6_pro.get_cranking_history
data:
  mac: "AA:BB:CC:DD:EE:FF"
  limit: 20
  include_samples: true
```

### Event: `bm6_pro_cranking_recorded`
Fired whenever a new (non-duplicate) cranking event is captured, carrying voltage, duration, pre-crank drop, status, computed status, timestamp, battery temperature, and resting SoC.

---

## Requirements & Installation

- **Home Assistant:** `2025.11.0` or newer
- **Bluetooth:** Local Bluetooth adapter or ESPHome Bluetooth Proxy (`bluetooth_proxy: active: true`)

### Option 1: HACS (Recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ilVolpi&repository=bm6-pro&category=integration)

Or add manually in HACS:
1. Open **HACS** in Home Assistant.
2. Open the top-right menu (`⋮`) → **Custom repositories**.
3. Add `https://github.com/ilVolpi/bm6-pro` with category **Integration**.
4. Search for **BM6 Pro Battery Monitor**, install it, and restart Home Assistant.

### Option 2: Manual Installation
1. Copy `custom_components/bm6_pro` into your Home Assistant `/config/custom_components/` directory.
2. Restart Home Assistant.

---

## Configuration

1. Go to **Settings → Devices & Services → + Add Integration**.
2. Search for **BM6 Pro Battery Monitor** (or accept an auto-discovered `BM6` device).
3. Select the vehicle's MAC address, set a friendly name, choose the battery chemistry profile, and adjust polling interval (`300 s` default recommended for Wi-Fi ESP32 proxies), away timeout (`180–300 s`), and per-proxy concurrency (`1` recommended).
4. *(Important)* Disable or remove any other BM6 integration targeting the same MAC address so only one integration claims GATT connections.
5. **Replacing a BM6 Sensor:** Use **Settings → Devices & Services → BM6 Pro → `⋮` → Reconfigure** on the vehicle entry to assign a new MAC address while preserving all entity IDs, Recorder Long-Term Statistics, and archived cranking curves.

### Recommended ESPHome Bluetooth Proxy Settings

For reliable multi-vehicle polling on ESP32 / ESP32-S3 proxies:
- Use `esp-idf` framework, `cpu_frequency: 240MHz`, and `esp32_ble: max_connections: 3`.
- Keep `bluetooth_proxy: active: true`, but set `esp32_ble_tracker: scan_parameters: active: false` so Home Assistant switches to active scanning only when needed (avoiding continuous `SCAN_REQ` airtime contention on Wi-Fi proxies).
- On **Wi-Fi proxies**, `interval: 160ms` / `window: 40ms` improves connect times without starving Wi-Fi coexistence.
- For **6+ vehicles or shorter polling intervals**, prefer **Ethernet / PoE** ESPHome proxies (`interval: 1100ms` / `window: 1100ms`, 100% continuous BLE listen duty cycle) or multiple distributed proxies — BM6 Pro automatically schedules independent per-proxy semaphores for true parallel polling.

---

## Offline Raw Dump Analysis & Community Dataset (`tools/bm6_analyzer.py`)

If you enable **Archive Raw Flash Dumps** in vehicle Options (or pass `save_raw_dump: true` to `bm6_pro.sync_now`), verified raw `d15505` dumps are stored as compact `.json.gz` files under `/config/bm6_pro_dumps/<mac>/` (outside `/www/`).

Use the standalone zero-dependency script `tools/bm6_analyzer.py` outside Home Assistant to:
- **Stitch multi-month timelines (>70 days):** `python3 tools/bm6_analyzer.py stitch ./bm6_pro_dumps/<mac>/ --csv timeline.csv`
- **Extract charging episodes (alternator vs maintainer research):** `python3 tools/bm6_analyzer.py episodes ./bm6_pro_dumps/<mac>/ --csv episodes.csv`
- **Export a shareable bundle (always pseudonymized):**
  ```bash
  # Vehicle name and raw MAC are always stripped; vehicle_id is derived via HMAC-SHA256
  # using a persistent local secret salt (~/.bm6_pro_salt, never exported).
  # Omit --contributor for an anonymous data donation (only valid GitHub handles are accepted).
  python3 tools/bm6_analyzer.py export ./bm6_pro_dumps/<mac>/ -o share_bundle.json.gz \
    --contributor @your_github_handle \
    --vehicle-type motorcycle --charger "OptiMate 4" --alternator standard
  ```
  > **Privacy note:** While `vehicle_name` and raw BLE MAC addresses are always removed/pseudonymized (preventing offline OUI brute-force reversal), raw dumps retain **absolute UTC timestamps** and **`in_box` presence flags**, which reflect garage departure/return schedules.

---

## Protocol Documentation & Changelog

- Technical BLE reverse-engineering notes, frame formats, flash behavior, and open questions: **[docs/PROTOCOL.md](docs/PROTOCOL.md)**
- Version history and release notes: **[CHANGELOG.md](CHANGELOG.md)**

---

## Questions & Contributions

Have feedback, hardware observations, or pull requests? Open an [Issue](https://github.com/ilVolpi/bm6-pro/issues) on GitHub.

Created by **Alessandro Volpi** ([@ilVolpi](https://github.com/ilVolpi)) 🦊
