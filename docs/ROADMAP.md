# BM6 Pro — Product Roadmap

> **Current Release:** `v0.8.4` (`main`)
> **Versioning Policy:** Semantic Versioning (`MAJOR.MINOR.HOTFIX`). Active development happens on `dev`; releases are merged to `main` and published as tagged GitHub Releases (`vX.Y.Z`) for HACS.

---

## `v0.9.0` — Smart Alerting, Anomaly Detection & Visual Traffic Light

- **Configurable Anomaly & Action Alerting:**
  - Battery urgency alerts (`Battery Advisory`: `charge_recommended` Yellow, `charge_asap` Red, `damage_risk` Purple) and active rapid drain (`discharging`, ETA `< 24h / 12h`).
  - Engine cranking health alerts (`Cranking Status = degraded` weak CCA on a charged battery, or `low` cranking voltage).
  - BLE & Proxy health alerts (`suspected_stuck_proxy_slot`, repeated connection errors `consecutive_errors >= N`, prolonged proxy offline, and `flash_reset_or_truncated` data gaps).
  - Cooldown / reminder cadence and automatic notification dismissal on return to `OK`.
- **Visual Battery Traffic Light for Garage / Box (ESPHome + 3D Enclosure):**
  - Reference ESPHome configuration and Home Assistant Blueprint/automation to drive a high-visibility **10mm+ RGB LED (WS2812B diffused / NeoPixel diffuser)** directly from `Battery Advisory`, `State`, and `Cranking Status`:
    - **Green** (`ok`), **Blue** (`charging`), **Yellow** (`charge_recommended`), **Red** (`charge_asap`), **Purple** (`damage_risk`), plus **Degraded CCA** attention blink and **Off** when `Away`/`unavailable`.

---

## `v0.9.x` — Passive BLE / iBeacon Payload Research & Multi-Proxy Scaling

- **BM6 iBeacon & Manufacturer Data Reverse-Engineering:**
  - Inspect raw BLE `service_info.manufacturer_data` / iBeacon (`UUID`, `Major`, `Minor`) frames emitted by BM6 units (which currently cause HA's native `iBeacon Tracker` to create multiple duplicate devices like `BM6 A9B7` when `Major`/`Minor` change).
  - Determine whether BM6 encodes live voltage, temperature, SoC, or alarm flags inside passive iBeacon/ADV broadcasts (enabling zero-connection passive telemetry updates and/or faster presence detection).
- **Multi-Proxy Ethernet/PoE Fleet Scaling:**
  - Validate 6–8 vehicles at `scan_interval = 120 s` across 1–2 wired Ethernet/PoE ESPHome Bluetooth Proxies (`interval: 1100ms, window: 1100ms, active: false`) with per-proxy BLE semaphores.

---

## `v1.0.0` — Stable Milestone

- Full documentation polish (`README.md`, `docs/PROTOCOL.md`, ESPHome proxy & 3D traffic-light wiring guide).
- Comprehensive automated unit test suite and verified multi-vehicle / multi-proxy stability.
