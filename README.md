# BM6 Pro Battery Monitor

[![hacs_badge](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

A local Bluetooth Low Energy (BLE) custom integration for **BM6 12V Battery Monitors** in Home Assistant, built for reliability across multi-vehicle setups and Bluetooth Proxies.

---

## Key Features

- **Adaptive BLE Concurrency:** Configurable global connection slot management (1 to 3 simultaneous connections) to work smoothly with both single USB Bluetooth adapters and multi-slot ESP32/ESP32-S3 Bluetooth Proxies.
- **Fast, Non-Blocking Startup:** Home Assistant boots immediately while live telemetry and background history synchronization complete asynchronously.
- **Smart Garage / Range Presence (`In Box`):** Tracks passive BLE visibility timestamps to detect when a vehicle leaves or returns, skipping unnecessary connection attempts while away and triggering an immediate refresh upon return.
- **Anti-`Unavailable` Resilience:** Retains the last valid readings across transient radio drops or while a vehicle is away (configurable behavior).
- **Engine Cranking Analysis:** Captures the latest engine start event, exposing cranking voltage, cranking duration (ms), event timestamp, and the high-resolution voltage waveform for dashboard graphing.
- **Offline History Backfill:** Automatically retrieves buffered offline samples when a vehicle comes back in range and imports them into Home Assistant Long-Term Statistics.
- **Battery Chemistry Profiles & Sulfation Alert:** Supports **Standard Lead-Acid**, **AGM**, **EFB**, **GEL**, **Lithium (LiFePO4)**, and **Custom** voltage curves, with temperature-compensated voltage (`25 °C` normalized) and a dedicated sulfation risk binary sensor.

---

## Entities Created per Vehicle

| Entity | Platform | Description |
| :--- | :--- | :--- |
| **Voltage** | `sensor` (`V`) | Real-time battery terminal voltage |
| **State of Charge** | `sensor` (`%`) | Battery charge percentage (device algorithm or direct voltage curve) |
| **Temperature** | `sensor` (`°C`) | Battery sensor temperature |
| **State** | `sensor` | Operating state (`charging`, `resting`, `discharging`, `low`, `away`) |
| **Cranking Voltage** | `sensor` (`V`) | Latest start voltage dip, with duration (ms), timestamp, and waveform attributes |
| **Compensated Voltage (25°C)** | `sensor` (`V`, diagnostic) | Temperature-normalized resting voltage |
| **BLE Signal (RSSI)** | `sensor` (`dBm`, diagnostic) | Passive BLE signal strength |
| **In Box** | `binary_sensor` | Vehicle presence within Bluetooth range |
| **Sulfation Risk** | `binary_sensor` | Alerts when resting compensated voltage stays below the chemistry threshold |

---

## Installation

### Option 1: HACS (Custom Repository)
1. Open **HACS** in Home Assistant.
2. Click the three dots in the top right corner and select **Custom repositories**.
3. Add `https://github.com/ilVolpi/bm6-pro` with category **Integration**.
4. Search for **BM6 Pro Battery Monitor**, install it, and restart Home Assistant.

### Option 2: Manual Installation
1. Copy the `custom_components/bm6_pro` directory into your Home Assistant `/config/custom_components/` folder.
2. Restart Home Assistant.

---

## Configuration

1. Go to **Settings → Devices & Services → + Add Integration**.
2. Search for **BM6 Pro Battery Monitor** (or accept an auto-discovered `BM6` device).
3. Select the vehicle's MAC address, set a friendly name, choose the battery chemistry profile, and adjust polling / Bluetooth concurrency options as needed.
4. *(Important)* If you previously used another BM6 integration on the same sensor, disable or remove it first so only one integration claims the BLE connection.

---

## Questions & Contributions

Have questions about the internals, want to share feedback, or need help tuning your setup? Feel free to open an [Issue](https://github.com/ilVolpi/bm6-pro/issues) on GitHub!

---

Created by **Alessandro Volpi** ([@ilVolpi](https://github.com/ilVolpi)) 🦊
