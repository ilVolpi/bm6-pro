# BM6 Pro

A custom Home Assistant integration for **BM6** Bluetooth Low Energy battery monitors, built for multi-vehicle setups, Bluetooth proxies, and clean day-to-day reliability.

## Key Features

* **Serialized BLE Polling:** Coordinates multiple BM6 monitors one at a time over shared Bluetooth adapters and proxies to reduce connection contention.  
* **Presence & Away Awareness:** Tracks whether a vehicle is locally reachable or away, with configurable away behavior and anti-flapping resilience.  
* **Native Battery & Diagnostic Entities:** Exposes voltage, battery percentage directly from the device, temperature, operational state, signal strength (RSSI), and presence/status indicators.  
* **Cranking Diagnostics:** Captures starter voltage events, timing metrics, and waveform data ready for Home Assistant dashboard cards.  
* **Offline History Sync:** Pulls stored device history upon return and imports completed hourly statistics into Home Assistant's recorder.  
* **Temperature-Compensated Health Alerts:** Evaluates battery health using temperature-normalized voltage with chemistry-aware thresholds.

## Installation

1. Copy the `bm6_pro` directory into `/config/custom_components/bm6_pro/` on your Home Assistant instance.  
2. Restart Home Assistant (**Settings → System → Restart**).  
3. Go to **Settings → Devices & services → \+ Add integration** and search for **BM6 Pro**.  
4. Select the discovered BM6 sensor, name the vehicle, and adjust options as needed.

## Notes & Tips

* Make sure any legacy BM6 integration using the same sensor MAC address is disabled or removed before testing to avoid competing BLE connections.  
* Tune polling intervals, away timeouts, and history sync from the integration's **Configure** options to match your garage layout and vehicle usage.  
* Detailed protocol internals, frame layouts, and custom dashboard templates are intentionally kept minimal here—feel free to open an issue or start a discussion if you want to dig deeper into specific edge cases.

## License

This project is released under the **MIT License**. See [LICENSE](http://LICENSE) for details.
