# BM6 Pro Battery Monitor

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A local Bluetooth Low Energy (BLE) custom integration for **BM6 12V Battery Monitors** in Home Assistant, built for multi-vehicle garages and ESP32/ESP32-S3 Bluetooth Proxies.

---

## Key Features

- **Serialized & Shared BLE Concurrency:** Defaults to 1 serialized slot (`max_concurrent_ble = 1`, configurable 1–3) shared across all configured vehicles via a global Home Assistant semaphore (`box_ble_shared_semaphore`), preventing ESP32 Bluetooth Proxy contention and connection timeouts.
- **Proxy-Offline Presence Guard (`In Box`):** Tracks passive BLE advertisements using monotonic scanner timestamps and monitors BLE proxy availability. If the proxy goes offline, presence freezes (`unavailable`) instead of firing false `Away` transitions. Presence cursors (`last_departed`, `last_returned`, `last_seen`, `last_history_sync`) are persisted across restarts in `.storage/`.
- **Multi-Week Offline Flash History Backfill (`d15505`):** Automatically retrieves buffered 2-minute flash samples upon real `Away → Home` transitions or Home Assistant downtime (up to the full `uint16` ceiling of `65,535` records / ~70 days of physical NOR flash, with automatic firmware clamping), verifies transfer integrity against the firmware's `fffefe` byte counter, discards partial boundary hours, and imports full completed hours into Home Assistant Long-Term Statistics (`HA 2026.11+` `StatisticMeanType.ARITHMETIC` compatible).
- **Engine Cranking Analysis & Long-Term Archive (`d15503`):** Performs a lightweight (`0.4 s`) cranking check on every poll and captures the 100 Hz cranking voltage waveform, cranking voltage, cranking duration (`ms`), status (`normal` / `low`), and calibrated timestamp (`TIMESTAMP`). Archives up to **1,460** cranking curves (~2 years at 2 starts/day) in `.storage/` (outside the Recorder DB) and exports JSON snapshots to `/config/www/bm6_pro/` for custom dashboard graphing.
- **4-Level Traffic-Light Battery Advisory & Real `dV/dt` Discharge Detection:** Consolidates charge urgency into a single 4-level traffic light (`ok` Green → `charge_recommended` Yellow → `charge_asap` Red → `damage_risk` Purple) with `+0.05 V` hysteresis, `48 h`/`24 h` time-in-state escalation, proactive `<= 24 h` ETA pre-warning (from 2–7 day standby drift), and an OLS `dV/dt` active discharge detector (`30–60 min` window with `90 min` surface-charge lockout). Cranking CCA degradation (`degraded`) is tracked separately on **Cranking Status**.
- **Low Recorder Overhead:** Heavy waveform archives and raw history arrays are kept out of Recorder entity state attributes to avoid SQLite write amplification.
- **Battery Chemistry Profiles:** Supports **Standard Lead-Acid**, **AGM**, **EFB**, **GEL**, **Lithium (LiFePO4)**, and **Custom** voltage curves, with selectable native BM6 SoC or voltage-mapped SoC.

---

## Entities Created per Vehicle

| Entity | Platform | Category | Description |
| :--- | :--- | :--- | :--- |
| **Voltage** | `sensor` (`V`) | Primary | Instantaneous battery terminal voltage |
| **State of Charge** | `sensor` (`%`) | Primary | Battery SoC (native BM6 algorithm or voltage curve) |
| **Temperature** | `sensor` (`°C`) | Primary | Battery terminal temperature |
| **State** | `sensor` (`enum`) | Primary | `charging`, `resting`, `discharging`, `low`, `away`, `unknown` |
| **Battery Advisory** | `sensor` (`enum`) | Primary | 4-level traffic light: `ok` (Green), `charge_recommended` (Yellow), `charge_asap` (Red), `damage_risk` (Purple), `unknown` |
| **Cranking Voltage** | `sensor` (`V`) | Primary | Latest cranking voltage dip, with pre-crank drop and 100 Hz waveform attributes |
| **Cranking Duration** | `sensor` (`ms`) | Primary | Starter cranking duration for native HA history and LTS trends |
| **Cranking Status** | `sensor` (`enum`) | Primary | `normal`, `low`, `degraded` (weak cranking despite charged battery), `unknown` |
| **Last Cranking** | `sensor` (`timestamp`) | Primary | Exact date/time and live relative age of the latest cranking event |
| **Presence** | `binary_sensor` (`presence`) | Primary | Vehicle BLE presence within range (freezes `unavailable` if proxy is offline; keeps `{mac}_in_box` unique_id) |
| **Compensated Voltage (25°C)** | `sensor` (`V`) | Diagnostic | Temperature-normalized resting voltage |
| **BLE Signal (RSSI)** | `sensor` (`dBm`) | Diagnostic | Passive BLE signal strength |
| **Sync Now** | `button` | Diagnostic | Triggers an immediate serialized BLE poll (`80` history records + cranking + live) |

---

## Services & Events

### `bm6_pro.sync_now`
Forces an immediate serialized BLE poll with optional custom or full flash history retrieval and returns transfer integrity diagnostics (`ack_count`, `trailer_records`, `parsed_samples`, `chunks`, `integrity_ok`, `elapsed_ms`, `imported_hours`).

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
  mac: "3C:AB:72:EA:CB:04"
  limit: 20
  include_samples: true
```

### Event: `bm6_pro_cranking_recorded`
Fired whenever a new (non-duplicate) cranking event is captured, carrying voltage, duration, pre-crank drop, status, timestamp, battery temperature, and resting SoC.

---

## Installation

### Option 1: HACS (Custom Repository)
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
3. Select the vehicle's MAC address, set a friendly name, choose the battery chemistry profile, and adjust polling interval (`300 s` default recommended for ESP32 proxies) and concurrency (`1` recommended).
4. *(Important)* Disable or remove any other BM6 integration targeting the same MAC address so only one integration claims GATT connections.
5. **Replacing a BM6 Sensor:** Use **Settings → Devices & Services → BM6 Pro → `⋮` → Reconfigure** on the vehicle entry to assign a new MAC address while preserving all entity IDs, Recorder Long-Term Statistics, and archived cranking curves.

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
