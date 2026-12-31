# Changelog

All notable changes to **BM6 Pro Battery Monitor** are documented in this file.

## [0.9.0] - 2026-12-31
### Added
- **Priority BLE Return Queue (`coordinator.py`):** Prioritizes `Away → In Box` return polls in the BLE queue ahead of routine scheduled background polls without aborting in-flight GATT connections.
- **Smart Alerting & Auto-Dismissal (`coordinator.py`, `config_flow.py`, `const.py`, `strings.json`, `translations/`):** Added configurable alerting with cooldowns, escalation, and automatic notification dismissal on return to `OK` (covering battery advisory levels, cranking health, and BLE/proxy health including `suspected_stuck_proxy_slot`).
- **Visual Traffic Light Attributes & Blueprint (`coordinator.py`, `sensor.py`, `blueprints/automation/bm6_pro/battery_traffic_light.yaml`):** Exposed traffic-light state attributes and added the companion `battery_traffic_light.yaml` Home Assistant Blueprint for RGB status indicators.
- **48h 2-Min Flash Cache for Chart Gap-Filling (`coordinator.py`, `frontend.py`):** Caches 48 hours of 2-minute `d15505` flash samples in `.storage/` to fill `1h`–`24h` chart gaps and flat 5-minute buckets in `bm6_pro/history`.
### Removed
- **Legacy `offline_mode` (`hold_last`) (`config_flow.py`, `const.py`, `coordinator.py`, `sensor.py`, `strings.json`, `translations/`):** Removed the deprecated `hold_last` option so Home Assistant Recorder / Long-Term Statistics strictly store real measurements.

## [0.8.4] - 2026-12-28
### Added
- **Dedicated `Live NOW` GATT Streaming Mode & CSV Export (`bm6_protocol.py`, `coordinator.py`, `frontend.py`, `bm6-pro-panel.js`):**
  - Added time-bounded `Live NOW` sessions (`5 / 10 / 15 / 30 / 60 min`, `2h / 6h / 12h / 24h`) with manual Stop, automatic BLE reconnect on transient drops, and `Away` protection while connected.
  - Streams `d15507` every `2 s` into `/config/bm6_pro_live/<mac>_<timestamp>.csv` (`timestamp_utc,voltage,voltage_25c,soc,temperature,charging_flag,device_flag`) with an in-card live sparkline and one-click **Download CSV**, while feeding HA Recorder strictly at the normal `scan_interval` cadence.
- **Configurable Periodic LTS Flash Reconciliation (`config_flow.py`, `coordinator.py`, `const.py`, `strings.json`, `translations/`):**
  - Added `history_reconcile_hours` option (`0` = off, `1–24 h`) to automatically reconcile recent Home Assistant hourly Long-Term Statistics against the BM6's 2-minute flash memory (`overwrite_existing=True`) with minimal BLE overhead.

## [0.8.3] - 2026-12-28
### Added
- **Two-Phase Full Flash History Report & Merge/Overwrite Workflow (`coordinator.py`, `frontend.py`, `bm6-pro-panel.js`):**
  - Added `bm6_pro/history_preview` and `bm6_pro/history_apply` WebSocket commands plus a **Full History** (`Storico`) button and interactive modal on each vehicle card.
  - Downloads full `d15505` flash history (up to `65,535` records), verifies `fffefe` integrity, compares completed hourly buckets against Home Assistant Recorder LTS (`Missing`, `Matching`, `Differing` hours with top delta breakdown), and lets the user **Merge Missing**, **Overwrite Differing**, or **Discard** from RAM cache without re-polling over BLE.
- **Diagnostic `Sync Full History` Button (`button.py`, `strings.json`, `translations/`):**
  - Added a localized `Sync Full History` (`Sincronizza Storico Completo`) diagnostic button entity on each BM6 device for non-destructive (`overwrite_existing=False`) full-flash backfill.

## [0.8.2] - 2026-12-28
### Improved
- **BLE Proxy Connection Hardening (`bm6_protocol.py`, `coordinator.py`, `const.py`):**
  - Passed dynamic `ble_device_callback` into `bleak_retry_connector.establish_connection()` and refreshed `BLEDevice` right after acquiring the BLE semaphore so retries pick up fresh advertisements and fail over across multiple ESPHome Bluetooth Proxies.
  - Added `disconnected_callback` fail-fast handling across all GATT waits plus bounded teardown timeouts (`stop_notify` 2 s, `disconnect` 5 s) so mid-session drops never stall the BLE semaphore.
  - Added adaptive post-poll cooldown (`0.5 s` after success, `2.0 s` after connection errors) to allow ESP-IDF Bluedroid HCI/L2CAP cleanup before the next queued vehicle connects.
- **Per-Proxy BLE Semaphore (`coordinator.py`):**
  - Scoped BLE semaphores per scanner `source` for true multi-proxy parallelism while binding the primary proxy to `box_ble_shared_semaphore` to preserve serialization with peer BLE integrations (e.g. `zoe_obd`).
- **Active-Poll Presence Guard & Stuck Proxy Slot Diagnostics (`coordinator.py`, `binary_sensor.py`):**
  - Prevented mid-poll `Away` transitions while queued or polling over GATT.
  - Added `WARNING` detection and `suspected_stuck_proxy_slot` / `consecutive_errors` / `last_connect_error` attributes on `Presence` when a vehicle goes `Away` right after a `Disconnected` / `ESP_GATT_ERROR` (`status=133`) failure with zero subsequent advertisements.

## [0.8.1] - 2026-12-24
### Fixed
- **Desktop Card Grid Overflow & Responsive Container Queries (`bm6-pro-panel.js`):** Restored the 3-column desktop card layout (`minmax(min(100%, 420px), 1fr)`) so KPI boxes (`Temperature`, `Trend / Guard`) no longer overflow the right border of vehicle cards on desktop screens, and added CSS Container Queries (`container-type: inline-size`, `@container (max-width: 410px)` + `minmax(0, 1fr)` / `min-width: 0` guards) so cards cleanly stack gauge and KPIs at any split-window or tablet width.
- **Range Bar `Custom` Button Open State (`bm6-pro-panel.js`):** Separated the open-drawer state (`.open`, subtle tinted border) from the active applied range (`.active`, solid primary fill) so opening the `Custom` picker no longer highlights two range buttons simultaneously.

## [0.8.0] - 2026-12-24
### Added
- **Extended Adaptive Voltage History Ranges (`frontend.py`, `bm6-pro-panel.js`):** Added **`1h`**, **`12h`**, **`24h`**, **`7d`**, **`30d`**, **`All`**, and **`Custom`** (quick relative *Last N min/hours/days* and absolute *From → To* `datetime-local` pickers). `bm6_pro/history` automatically selects the optimal Recorder source: raw states (`<= 6h`, handling steady-state continuation and native `unavailable` breaks), `5minute` stats (`<= 48h`), `hour` LTS (`<= 45d`), and `day`/`week` LTS (`All` / long custom spans).
- **Live Radial SVG Poll Countdown Ring (`coordinator.py`, `frontend.py`, `bm6-pro-panel.js`):** Added a lightweight `15 px` radial SVG countdown indicator next to the `Live` badge showing time remaining to the next BLE poll (`mm:ss`) plus real-time `queued` (waiting on shared BLE semaphore) and `polling` states. Updates **in-place** every second with server clock-skew compensation (`server_now`) and zero full-card re-renders.
- **Native Home Assistant Device Triggers (`device_trigger.py`, `strings.json`, `translations/`):** Exposed 7 localized (EN/IT) UI device triggers on every BM6 vehicle (*Battery requires charging (Yellow)*, *Charge urgent (Red)*, *Damage risk (Purple)*, *Returned to healthy (OK)*, *Degraded engine cranking (Weak CCA)*, *Vehicle returned in range*, *Vehicle went away*) with optional `for` duration support on state triggers.
### Changed
- **Recalibrated Lead-Acid / EFB / AGM / GEL Advisory Thresholds (`const.py`, `config_flow.py`):** Raised lead-acid resting `@ 25 °C` thresholds by `+0.05 V` to match modern Ca-Ca / EFB / AGM electrochemical curves (Yellow `~70–75%` SoC preventive anti-sulfation zone, Red `~50–55%`, Purple `~32–34%`):
  - **Lead-Acid:** `12.40 / 12.25 / 12.10 V` (was `12.35 / 12.20 / 12.05 V`)
  - **EFB:** `12.45 / 12.30 / 12.15 V` (was `12.40 / 12.25 / 12.10 V`)
  - **AGM / GEL:** `12.50 / 12.35 / 12.15 V` (was `12.45 / 12.30 / 12.15 V`)
  - **LiFePO4:** unchanged (`12.90 / 12.70 / 12.40 V`)
- **Faster Standby Drift Calibration (`const.py`):** Reduced `DRIFT_SLOW_MIN_SPAN_S` from `48 h` to **`24 h`** (and `DRIFT_SLOW_MIN_SAMPLES` from `12` to `8`) so stationary vehicles leave `Calibrating` and report daily standby drift after 1 day instead of 2.
### Fixed
- **Mobile Android Header Overlap & Bottom Navigation Safe Area (`bm6-pro-panel.js`):** Moved history range controls out of the sticky topbar into a dedicated scrollable `.range-bar` above the fleet summary, replaced the rigid `56 px` topbar height with `min-height: 56px` + `env(safe-area-inset-top)`, and added `env(safe-area-inset-bottom)` padding to `.content` so the Android Companion App navigation bar no longer overlaps the last card.
- **Right-Edge Double-Break Artifact on Partial-Hour `No data` Gaps (`bm6-pro-panel.js`):** Tightened explicit gap break checks to measure actual interval overlap (`Math.min(g.end_ms, p.t) - Math.max(g.start_ms, prev.t) >= periodMs`), added leading-gap shading when a gap covers the left edge of the window, and prevented false trailing gaps when viewing archived past custom windows while the vehicle is currently Away.

## [0.7.3] - 2026-12-24
### Fixed
- **Segmented `Voltage History` Chart & Honest Gap Visualization (`frontend.py`, `bm6-pro-panel.js`):** The SVG voltage chart now splits data into contiguous segments whenever timestamp jumps exceed `2.5×` the statistics period (or cross a tracked unfilled gap), rendering shaded dashed `No data` regions instead of bridging missing intervals with straight lines.
- **Unfilled Gap & BM6 Flash-Reset Detection (`coordinator.py`, `const.py`):** When a vehicle returns after an absence or power-cycle and `d15505` flash history does not cover the expected window (e.g. BM6 firmware freeze/reset, 12 V disconnect, `history_sync` disabled, or transfer failure), BM6 Pro logs an explicit `WARNING`, persists the uncovered window in `.storage/` (`unfilled_gaps`, 35-day retention), filters out any synthetic flat `hold_last` Recorder buckets inside that window in `bm6_pro/history`, and automatically clears the gap if later backfilled by a verified import.
### Changed
- **Default `offline_mode` for New Vehicles (`const.py`, `config_flow.py`):** Changed default `Behavior While Away` to **`Show Unavailable while away`** for newly added vehicles so Home Assistant Recorder / Long-Term Statistics never log synthetic flat readings while Away or Proxy Offline. The built-in `BM6 Pro` sidebar panel still displays the last cached reading from `.storage/` in monochrome. Existing entries keep their saved setting and can be switched to `Show Unavailable while away` in Options.

## [0.7.2] - 2026-12-23
### Fixed
- **Voltage History Chart Accuracy While Away / Offline (`frontend.py`, `bm6-pro-panel.js`):** When `offline_mode: hold_last` keeps sensors available while a vehicle is Away or the BLE proxy is offline, Home Assistant Recorder continues logging synthetic flat statistics. `bm6_pro/history` now trims points strictly at the last real BLE poll timestamp (`data_timestamp`), and the panel plots the full `24h / 7d / 30d` window up to `now` with a shaded dashed trailing gap (`No live data`) instead of drawing a misleading flat line up to the current minute.
- **Away → Home Flash Backfill Overwriting Synthetic `hold_last` Hours (`coordinator.py`):** Automatic gap backfills (`Away → Home` and startup downtime) now overwrite synthetic flat Recorder LTS hours strictly inside the bounded `[gap_start_hour, current_hour)` interval using verified `integrity_ok` `d15505` flash samples, while keeping all earlier live hours untouched.
- **Manual `Sync Now` Diagnostics When Away / Proxy Offline (`coordinator.py`):** Emits an explicit `WARNING` log and returns `skipped_reason` (`away` / `proxy_offline`) when `bm6_pro.sync_now` or the `Sync` button is invoked on a vehicle that is not currently heard by any BLE proxy (regular periodic background polls remain quiet at `DEBUG`).
### Improved
- **README One-Click Badges (`README.md`, `blueprints/automation/bm6_pro_battery_alert.yaml`):** Switched Blueprint import link and `source_url` to the direct `raw.githubusercontent.com` URL (with copyable direct URL), and added the official *My Home Assistant* one-click **Open in HACS** repository badge.

## [0.7.1] - 2026-12-23 (Public `main` Pre-Release)
### Added
- **Official Multi-Vehicle Alert Blueprint (`blueprints/automation/bm6_pro_battery_alert.yaml`):** One-click importable Home Assistant Blueprint (badge added to `README.md`) covering all BM6 vehicles in a single automation:
  - Configurable minimum severity (`Yellow` / `Red` / `Purple`) with startup and `unavailable` noise filtering.
  - Native Home Assistant Persistent Notifications (default ON) + Mobile App Companion push notifications (`tag`, `group`, Android/iOS priority, tap-to-open `/bm6-pro`) with automatic `clear_notification` / dismissal on return to `OK`.
  - Optional alerts for `degraded` CCA (and optionally `low`) cranking events matched to monitored vehicles.
  - Overnight Quiet Hours (always bypassed by critical Purple `damage_risk` alerts) and `custom_actions` hook for Telegram, Pushover, Email, or TTS.
- **Cranking Event Enrichment (`coordinator.py`):** Added `computed_status` (`normal` / `low` / `degraded`) to the `bm6_pro_cranking_recorded` event payload (100% backward-compatible).

## [0.7.0] - 2026-12-23 (First Public `main` Pre-Release)
### Added
- **Built-In `BM6 Pro` Sidebar Panel (`frontend.py`, `frontend/bm6-pro-panel.js`):** Automatically registers a zero-dependency ES Module Home Assistant sidebar dashboard (`mdi:car-battery`, default ON, hideable per-user via HA's native sidebar customization, and auto-unregistered when the last vehicle is removed).
  - **Fleet Summary Bar:** Live counts of configured vehicles, in-range, charging, and attention alerts.
  - **4-Color Traffic-Light Advisory Banner:** Dynamic Green / Yellow / Red / Purple status with localized reasons and proactive ETA estimates.
  - **Chemistry-Calibrated Arc-Pointer SVG Gauge & Live/Cached Freshness Indicators:** Semi-circular gauge with an arc-mounted pointer (zero overlap with center voltage text) calibrated to each vehicle's battery profile, paired with explicit `Live` vs `Cached` age badges and automatic monochrome desaturation when telemetry is historical (Away, Proxy Offline, Read Error, or outdated). Persists `last_telemetry` and `last_poll_success` in `.storage/` across restarts and normalizes legacy archived cranking entries (`pre_crank_voltage`, `voltage_drop`, `computed_status`).
  - **Interactive Recorder/LTS Voltage Trend (`24h` / `7d` / `30d`):** Backed by a dedicated `bm6_pro/history` WebSocket API reading Recorder short-term (`5minute`) and Long-Term (`hour`) mean/min/max statistics with Yellow/Red reference lines and hover tooltips.
  - **Interactive 100 Hz Cranking Waveform Viewer:** Plots `d15503` starter dips (`10 ms/sample`) with `9.6 V` threshold line, dip marker, hover tooltip, and a dropdown selector to inspect up to the last 30 archived starts from `.storage/`.
  - **Native HA UX:** Full Light/Dark theme support, English/Italian localization, mobile `<ha-menu-button>`, live state updates, per-vehicle `Sync` and global `Sync All` actions.
- **Authenticated WebSocket API (`frontend.py`):** Added `bm6_pro/dashboard` and `bm6_pro/history` commands backed directly by EntityRegistry, DeviceRegistry, coordinator state, `.storage/` archive, and HA Recorder statistics.
### Changed
- **Public Pre-Release Hygiene:** Removed personal example MAC addresses and private vehicle names from `services.yaml`, `README.md`, `bm6_protocol.py`, `const.py`, and `coordinator.py`; generalized Italian UI translations (`in portata` / `Fuori portata`); added `frontend`, `http`, `panel_custom`, and `websocket_api` to `manifest.json` dependencies.

## [0.6.0] - 2026-12-23
### Breaking Changes
- **Consolidated Redundant Alerts:** Removed the redundant `Sulfation Risk` and `Charge Recommended` binary sensors (automatically cleaned up from the Entity Registry on startup) and consolidated all charge/sulfation urgency into the single 4-level traffic-light **`Battery Advisory`** sensor.
- **Separated SoH/Cranking Degradation from Charge Advisory:** Removed `battery_degraded` from `Battery Advisory` and moved it to **`Cranking Status`** (`normal`, `low`, `degraded`, `unknown`) so the traffic light strictly answers *"how urgently does this battery need charging?"* without conflating weak CCA on a charged battery.
- **Renamed `In Box` Display Name:** Renamed `In Box` to **`Presence`** (`Presenza` in Italian) while preserving the `{mac}_in_box` `unique_id` for full backward compatibility with existing automations and history.
### Added
- **4-Level Traffic-Light `Battery Advisory` (Green / Yellow / Red / Purple):**
  - `ok` (Green) → `charge_recommended` (Yellow) → `charge_asap` (Red, margin before damage) → `damage_risk` (Purple, sulfation for lead-acid / deep discharge for LiFePO4).
  - Profile-specific dual thresholds (`+0.05 V` recovery hysteresis to prevent border oscillation), persistent time-in-state escalation (`48 h` Yellow → Red, `24 h` Red → Purple in `.storage/`), and proactive pre-warning (`<= 24 h` ETA to Yellow, `<= 12 h` ETA to Purple on active discharge).
  - Exposes `level_color`, thresholds, `yellow_since`, `red_since`, `voltage_slope_v_per_h`, `daily_drift_v`, `estimated_hours_to_charge`, `estimated_hours_to_damage`, and `post_charge_lockout` as attributes.
- **True `dV/dt` Active `Discharging` Detector (`coordinator.py`):** Replaced the misleading static-voltage `discharging` state with a real OLS linear-regression slope detector on temperature-compensated resting voltage (`v25`) over a 30–60 minute sliding window (`slope <= -0.06 V/h`, net drop `<= -0.04 V`, no rebound), protected by a 90-minute post-charge surface-charge lockout (`v25 > v100` guard) and paired with a 2–7 day hourly standby drift estimator.
### Improved
- **Cleaner Debug Logs:** Set `DataUpdateCoordinator(name=self.log_label)` so Home Assistant's internal `Finished fetching ...` debug line also displays `Friendly Name (MAC)`.
- **Protocol Docs (`docs/PROTOCOL.md`):** Documented the transient `fefefe` / `fffefe00000c` probe response observed during live 2-minute flash writes.

## [0.5.1] - 2026-12-23
### Added
- **Opt-In Raw Flash History Archive (`coordinator.py`, `bm6_protocol.py`, `config_flow.py`, `services.yaml`):** Added optional per-vehicle setting (`raw_history_dump`, default `false`) and per-call `save_raw_dump` flag on `bm6_pro.sync_now` to archive verified decrypted `d15505` hex payloads as immutable `.json.gz` snapshots under `/config/bm6_pro_dumps/<mac>/` (kept outside `/www/` for privacy). When enabled, also triggers a 14-day periodic incremental snapshot for long-parked vehicles so continuous archives exceed the ~70-day NOR flash ring buffer.
- **Standalone Offline Analyzer & Community Exporter (`tools/bm6_analyzer.py`):** Pure Python stdlib CLI supporting:
  - `stitch`: hex-block aligned multi-dump stitching and deduplication (removing `±120 s` jitter) with CSV export.
  - `episodes`: charging episode extraction with voltage variance/step, `ΔT`, flags, zeros, and markers to test alternator vs smart-maintainer classification hypotheses.
  - `export`: always-on pseudonymization stripping `vehicle_name` and raw MACs via HMAC-SHA256 with a local persistent 128-bit secret salt (`~/.bm6_pro_salt`, never exported) to prevent offline OUI brute-force reversal, plus strictly validated optional GitHub handle (`--contributor @username`; emails rejected; omit for anonymous donations) and ground-truth vehicle/charger metadata.
### Changed
- **Manifest Category (`manifest.json`):** Set primary Marketplace category to `"vehicles_transport"` alongside `"energy.meters_monitoring"` (`"connectivity": ["bluetooth"]`).

## [0.5.0] - 2026-12-23
### Added
- **Gap-Safe Recorder Backfill (`overwrite_existing: false` default):** `_async_import_history_to_recorder()` now queries Home Assistant Recorder Long-Term Statistics (`statistics_during_period`) before importing and skips hours that already have live data, filling only genuine gaps (`skipped_existing_hours` reported in service response). Pass `overwrite_existing: true` on `bm6_pro.sync_now` to intentionally rewrite existing hourly statistics (e.g., after a parsing fix or development migration).
- **Hardware Replacement Reconfigure Flow (`config_flow.py`):** Added native `Reconfigure` flow (`async_step_reconfigure`) to replace a vehicle's BM6 MAC address (or rename the vehicle) with atomic in-place migration of `DeviceRegistry`, `EntityRegistry` unique IDs (preserving every `entity_id` for 100% Recorder/LTS continuity), `.storage/` cranking archive, and `/config/www/bm6_pro/` JSON export.
- **UI Vehicle & MAC Clarity:** Exposed Bluetooth `connections` and `serial_number` (MAC) in `DeviceInfo`, added `{name}` / `{mac}` banner to Options and Reconfigure flows, and added a native `Vehicle` (`device_id`) selector to `bm6_pro.sync_now` and `bm6_pro.get_cranking_history`.
- **Production Logging Hygiene:** Logs the loaded integration version once at startup (read dynamically from `manifest.json`), prefixes all coordinator and BLE protocol logs uniformly with `Friendly Name (MAC)`, and moves verbose per-poll / `d15505` transport lines to `DEBUG` while emitting a single concise `INFO` summary per completed history sync.
- **HACS / Marketplace Manifest Metadata:** Added `"categories": ["energy.meters_monitoring"]` and `"connectivity": ["bluetooth"]` to `manifest.json` to clear HACS Validation warnings.
### Fixed
- **Duplicate `Sync Now` Button Queueing (`coordinator.py`):** Added in-flight coalescing in `async_manual_sync()` so repeated button clicks while waiting on the shared BLE semaphore join the active request instead of stacking multiple back-to-back BLE polls.

## [0.4.9] - 2026-12-23
### Fixed
- **Manual Sync race condition (`coordinator.py`):** Serialized `async_manual_sync()` with a per-vehicle lock, a generation sequence token, and semaphore-interior parameter snapshotting. Manual `bm6_pro.sync_now` calls can no longer be swallowed or cleared by an in-flight startup/periodic poll and bypass the 10-second Home Assistant coordinator debouncer via `async_refresh()`.
- **False multi-hour startup backfills (`coordinator.py`, `const.py`):** Registered an `EVENT_HOMEASSISTANT_STOP` listener to persist `last_seen` before HA restarts (since HA core restarts do not call `async_unload_entry`) plus a 30-minute throttled periodic checkpoint to limit worst-case gap after hard power loss.
### Packaging & Docs
- Included complete repository layout in release archives (`config_flow.py`, local `brand/` icons for HA 2026.3+, `.github/workflows/validate.yml`, `.gitignore`, `LICENSE`, `hacs.json`).
- Raised minimum `homeassistant` version in `hacs.json` from `2024.6.0` to `2025.11.0` to match the `StatisticMeanType` / `unit_class` Recorder API used in `coordinator.py`.
- Updated `README.md`, added `CHANGELOG.md`, and published reverse-engineering reference in `docs/PROTOCOL.md`.

## [0.4.8] - 2026-12-23
### Fixed
- **Full-flash integrity validation (`bm6_protocol.py`):** Validated `d15505` transfer integrity directly against the BM6 firmware's own `fffefe` byte count (`0 <= payload_bytes - (trailer - 9) < 160`) instead of `ack_count * 4 + 9`. Fixes false `integrity_ok = False` rejections when a saturated NOR ring buffer stops at an intact sector boundary below `ack_count` while still detecting any single dropped or duplicated 160-byte BLE chunk.
- **Padding exclusion (`bm6_protocol.py`):** Trimmed parsing at `trailer_declared_bytes - 9` so trailing 160-byte BLE chunk padding is no longer counted in `zero_words`, and exposed `trailer_records` in `HistoryTransferStats`.
### Changed
- Raised `HISTORY_RETURN_MAX_RECORDS` from `30000` to `65535` (~91 days protocol ceiling) after field verification of automatic firmware clamping on both partial and saturated flash.

## [0.4.7] - 2026-12-22
### Added
- Full `uint16` flash history support (`65535` records, `120 s` global timeout) and `full_history: true` flag on `bm6_pro.sync_now`.
- Automatic circular ring-buffer wrap-around detection (`wrap_detected_at_record`) with overlap verification and erased-flash (`0xFFFFFFFF`) boundary detection (`first_ff_record`, `ff_words`).
- Integrity-gated Recorder import (`integrity_ok == True` required) with up to 2 automatic retries on corrupted `Away → Home` transfers.
- Persisted `last_history_sync` cursor in `.storage/`.
### Changed
- Separated history caps: fast UI `Sync Now` button (`80` records) vs automatic `Away → Home` incremental backfill (`30000` verified ceiling) vs on-demand full flash (`65535`).

## [0.4.6] - 2026-12-22
### Fixed
- **Recorder DB write amplification (`sensor.py`, `coordinator.py`):** Removed `history_samples` (~6.4 KB JSON) and `last_poll_success` from `BM6StateSensor` attributes, eliminating ~7.3 MB/day of redundant Recorder attribute writes and removing the 16 KB attribute cap blocker for multi-day dumps.
- **Partial-hour Recorder overwrites (`coordinator.py`):** Excluded ongoing current hours and truncated oldest boundary hours (`oldest_ts.minute > 4`), required `>= 20/30` samples per hour, and scoped automatic imports to the actual `Away` / downtime window.
- **Startup backfill hygiene:** Persisted `last_departed`, `last_returned`, and `last_seen` in `.storage/` and skipped `d15505` on routine HA restarts without real gaps (`< 10 min`).
### Added
- Inter-packet inactivity watchdog (`3.5 s` per chunk) and `fffefe` byte-length verification (`HistoryTransferStats`) for `d15505`.
- Diagnostic `bm6_pro.sync_now` service with configurable `history_records` and `import_to_recorder` (default `false`).

## [0.4.5] - 2026-12-22
### Fixed
- **Home Assistant 2026.11+ Recorder compatibility (`coordinator.py`):** Replaced removed `has_mean=True` in `StatisticMetaData` with `mean_type=StatisticMeanType.ARITHMETIC` and explicit `unit_class` (`ElectricPotentialConverter`, `TemperatureConverter`, `None` for `%`), and guarded Recorder imports so statistics errors never abort live BLE updates.
- **OptiMate false cranking timestamps (`bm6_protocol.py`):** Prioritized empirically calibrated `header_p3 * 120 s` (`p3_2min`) over history fallback and stopped treating `flag == 2` charging-onset pulses from smart maintainers as cranking timestamps.

## [0.4.4] - 2026-12-22
### Added
- Dedicated `Last Cranking` (`cranking_timestamp`, `SensorDeviceClass.TIMESTAMP`) sensor displaying live relative age and exact timestamp.
- Expanded rolling cranking archive (`CRANKING_ARCHIVE_MAX`) and `bm6_pro.get_cranking_history` limit from `365` to `1,460` curves (~2 years at 2 starts/day).
### Fixed
- **Unlocked `d15505` flash history on ESPHome BLE Proxy (`bm6_protocol.py`):** Added Android-matched inter-command pacing (`250 ms` after `d15501`, `80 ms` after `d15502`), resolving silent `d15505` drops (`ack=False`) across all BM6 units.

## [0.4.3] - 2026-12-21
### Added
- Dedicated native entities: `Cranking Duration (ms)`, `Cranking Status (enum)`, `Battery Advisory (enum)`, `Charge Recommended (binary_sensor)`, and diagnostic `Sync Now (button)`.
- Lightweight `d15503` check (`0.4 s` post-ACK wait) on every regular poll to catch engine starts inside the garage without requiring an `Away → Home` transition.
- Persistent cranking archive in `.storage/`, `bm6_pro_cranking_recorded` event, `bm6_pro.get_cranking_history` service, and atomic JSON export to `/config/www/bm6_pro/`.
- Proxy-offline guard: freezes presence and state entities to `unavailable` when the serving BLE scanner/proxy disconnects.
- Shared BLE semaphore (`box_ble_shared_semaphore`) defaulting to 1 serialized connection slot (`DEFAULT_SCAN_INTERVAL = 300 s`, `DEFAULT_MAX_CONCURRENT_BLE = 1`).
### Fixed
- Corrected lead-acid resting OCV thermal coefficient to `+0.0012 V/°C` (`+1.2 mV/°C`) and fixed `d15503` parsing (`d15503ff` is command ACK, not empty buffer; `fffefe` boundary check across chunks; `header_p3` calibrated to `120 s/tick`).

## [0.4.0] - 2026-12-02
### Added
- Initial public release with UI Config/Options Flow, BLE auto-discovery, AES-128-ECB BM6 codec, adaptive BLE concurrency, presence detection (`In Box`), chemistry profiles, sulfation risk sensor, and basic cranking/history support.
