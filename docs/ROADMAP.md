# BM6 Pro — Product Roadmap

> **Current Release:** `v0.9.0` (`main`)
> **Versioning Policy:** Semantic Versioning (`MAJOR.MINOR.HOTFIX`). Active development happens on `dev`; releases are merged to `main` and published as tagged GitHub Releases (`vX.Y.Z`) for HACS.

---

## `v0.9.0` — Smart Alerting, Return Priority & Visual Traffic Light (Released)

- **Priority BLE Queue for Returning Vehicles:**
  - Give `Away → In Box` return polls priority in the BLE polling queue ahead of routine scheduled background polls (without aborting an in-flight GATT connection), ensuring the garage traffic light and battery status update as fast as possible when a vehicle arrives.
- **Configurable Anomaly & Action Alerting:**
  - Battery urgency alerts (`Battery Advisory`: `charge_recommended` Yellow, `charge_asap` Red, `damage_risk` Purple) and active rapid drain (`discharging`, ETA `< 24h / 12h`).
  - Engine cranking health alerts (`Cranking Status = degraded` weak CCA on a charged battery, or `low` cranking voltage).
  - BLE & Proxy health alerts (`suspected_stuck_proxy_slot`, repeated connection errors `consecutive_errors >= N`, prolonged proxy offline, and `flash_reset_or_truncated` data gaps).
  - Cooldown / reminder cadence and automatic notification dismissal on return to `OK`.
- **Visual Battery Traffic Light for Garage / Box (ESPHome + 3D Enclosure):**
  - Reference ESPHome configuration and Home Assistant Blueprint/automation to drive a high-visibility **10mm+ RGB LED (WS2812B diffused / NeoPixel diffuser)** directly from `Battery Advisory`, `State`, and `Cranking Status`:
    - **Green** (`ok`), **Blue** (`charging`), **Yellow** (`charge_recommended`), **Red** (`charge_asap`), **Purple** (`damage_risk`), plus **Degraded CCA** attention blink and **Off** when `Away`/`unavailable`.

---

## `v0.9.x` — SMART Battery & Charging Diagnostics + Multi-Proxy Scaling

- **SMART Battery, Alternator & Charger Health Engine:**
  - Separate and analyze the four distinct electrical regimes using live telemetry (`d15507`), 2-minute flash history (`d15505`), and 100 Hz cranking waveforms (`d15503`):
    1. **Alternator / Ride Charging (`Away` flash samples + post-crank recovery tail):** Detect undercharging (e.g. `< 13.5 V` during ride / failed alternator-rectifier) and overcharging (e.g. `> 14.8–15.0 V` regulator failure, temperature-aware).
    2. **External Charger / Maintainer (`In Box` charging without cranking):** Track charge/float cycles and detect abnormal absorption/float voltages or unexpected charger dropouts.
    3. **True Resting / Parasitic Drain (`In Box` resting after surface-charge guard):** Track temperature-compensated resting voltage and multi-day self-discharge / parasitic drain rate (`mV/day`).
    4. **Cranking Trend Analysis (`d15503`):** Track min voltage, voltage drop, and temperature-adjusted cranking degradation across the last N starts.
- **Multi-Proxy Ethernet/PoE Fleet Scaling:**
  - Validate 6–8 vehicles at `scan_interval = 120 s` across 1–2 wired Ethernet/PoE ESPHome Bluetooth Proxies (`interval: 1100ms, window: 1100ms, active: false`) with per-proxy BLE semaphores.

---

## Completed Research & Decisions

- **BM6 iBeacon Frames (`v0.8.4` investigation — closed):** Confirmed BM6 broadcasts static legacy Apple iBeacon frames (`0x004C`, `02 15`, static UUID/Major/Minor) for official mobile app wake-up. No voltage/telemetry is encoded, and Apple Find My / Google Find Hub do not geolocate legacy iBeacons. Direct `PASSIVE` MAC callbacks in `bm6_pro` already provide the fastest possible return detection (`~1–5 s`).

---

## `v1.0.0` — Stable Milestone

- Full documentation polish (`README.md`, `docs/PROTOCOL.md`, ESPHome proxy & 3D traffic-light wiring guide).
- Comprehensive automated unit test suite and verified multi-vehicle / multi-proxy stability.
