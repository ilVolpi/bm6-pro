"""Coordinator with adaptive BLE concurrency, fast non-blocking startup, presence & history."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta
import logging
import math
import time
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.recorder.models import StatisticData, StatisticMetaData
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .bm6_protocol import BM6Telemetry, CrankingData, HistorySample, async_poll_bm6
from .const import (
    BATTERY_PROFILES,
    BATTERY_TYPE_CUSTOM,
    CONF_AWAY_TIMEOUT,
    CONF_BATTERY_TYPE,
    CONF_CUSTOM_V_0,
    CONF_CUSTOM_V_100,
    CONF_HISTORY_SYNC,
    CONF_MAC,
    CONF_MAX_CONCURRENT_BLE,
    CONF_NAME,
    CONF_OFFLINE_MODE,
    CONF_SCAN_INTERVAL,
    CONF_SOC_MODE,
    DEFAULT_AWAY_TIMEOUT,
    DEFAULT_BATTERY_TYPE,
    DEFAULT_CUSTOM_V_0,
    DEFAULT_CUSTOM_V_100,
    DEFAULT_HISTORY_SYNC,
    DEFAULT_MAX_CONCURRENT_BLE,
    DEFAULT_OFFLINE_MODE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_MODE,
    DOMAIN,
    HISTORY_MAX_RECORDS,
    HISTORY_STEP_SECONDS,
    SOC_MODE_VOLTAGE,
)

_LOGGER = logging.getLogger(__name__)


class BM6ProCoordinator(DataUpdateCoordinator[BM6Telemetry | None]):
    """Manages BLE presence, semaphore-controlled polling, history backfill and battery state."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.mac: str = entry.data[CONF_MAC].upper()
        self.vehicle_name: str = entry.data[CONF_NAME]

        opts = entry.options
        data = entry.data
        scan_interval = opts.get(
            CONF_SCAN_INTERVAL, data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        )
        self.away_timeout: int = opts.get(
            CONF_AWAY_TIMEOUT, data.get(CONF_AWAY_TIMEOUT, DEFAULT_AWAY_TIMEOUT)
        )
        self.offline_mode: str = opts.get(
            CONF_OFFLINE_MODE, data.get(CONF_OFFLINE_MODE, DEFAULT_OFFLINE_MODE)
        )
        self.battery_type: str = opts.get(
            CONF_BATTERY_TYPE, data.get(CONF_BATTERY_TYPE, DEFAULT_BATTERY_TYPE)
        )
        self.soc_mode: str = opts.get(
            CONF_SOC_MODE, data.get(CONF_SOC_MODE, DEFAULT_SOC_MODE)
        )
        self.custom_v_100: float = float(
            opts.get(CONF_CUSTOM_V_100, data.get(CONF_CUSTOM_V_100, DEFAULT_CUSTOM_V_100))
        )
        self.custom_v_0: float = float(
            opts.get(CONF_CUSTOM_V_0, data.get(CONF_CUSTOM_V_0, DEFAULT_CUSTOM_V_0))
        )
        self.history_sync_enabled: bool = opts.get(
            CONF_HISTORY_SYNC, data.get(CONF_HISTORY_SYNC, DEFAULT_HISTORY_SYNC)
        )
        self.max_concurrent_ble: int = int(
            opts.get(CONF_MAX_CONCURRENT_BLE, data.get(CONF_MAX_CONCURRENT_BLE, DEFAULT_MAX_CONCURRENT_BLE))
        )

        # Presence tracking using HA BLE scanner monotonic timestamps
        self.is_in_box: bool = True
        self.last_seen: datetime | None = None
        self._last_seen_monotonic: float | None = None
        self.last_departed: datetime | None = None
        self.last_returned: datetime | None = None
        self.rssi: int | None = None

        # Anti-unavailable & historical cache
        self.last_valid_telemetry: BM6Telemetry | None = None
        self.last_cranking: CrankingData | None = None
        self.last_poll_success: datetime | None = None
        self.last_history_sync: datetime | None = None
        self.last_history_count: int = 0
        self.last_history_samples: list[dict[str, Any]] = []
        self.consecutive_errors: int = 0
        self._first_poll_done: bool = False
        self._pending_history_records: int = 0
        self._pending_cranking_check: bool = True
        self._last_battery_state: str | None = None
        self._unsub_initial_bg: Any = None

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.mac}",
            update_interval=timedelta(seconds=scan_interval),
        )

        # Seed immediately from HA's BLE scanner cache
        initial_info = bluetooth.async_last_service_info(hass, self.mac, connectable=True)
        if initial_info is not None:
            self.last_seen = dt_util.utcnow()
            self._last_seen_monotonic = initial_info.time
            self.rssi = initial_info.rssi

        self._unsub_adv = bluetooth.async_register_callback(
            hass,
            self._on_ble_advertisement,
            {"address": self.mac},
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
        self._unsub_watchdog = async_track_time_interval(
            hass,
            self._check_presence_timeout,
            timedelta(seconds=20),
        )

    def schedule_initial_background_sync(self) -> None:
        """Schedule non-blocking initial live + history sync right after startup."""
        if self.history_sync_enabled:
            self._pending_history_records = HISTORY_MAX_RECORDS

        @callback
        def _kickoff(_now: datetime) -> None:
            self.hass.async_create_task(self.async_request_refresh())

        # Stagger slightly by MAC hash so multiple vehicles don't collide at t=0
        stagger = 1.5 + (int(self.mac.replace(":", ""), 16) % 5) * 0.8
        self._unsub_initial_bg = async_call_later(self.hass, stagger, _kickoff)

    def _mark_returned(self, now: datetime, trigger_refresh: bool = True) -> None:
        """Centralize Away -> Home transition so history and cranking are always scheduled."""
        self.is_in_box = True
        self.last_returned = now
        self._pending_cranking_check = True

        if self.history_sync_enabled:
            if self.last_departed is not None:
                away_seconds = (now - self.last_departed).total_seconds()
                needed = math.ceil(away_seconds / HISTORY_STEP_SECONDS) + 5
                self._pending_history_records = max(10, min(HISTORY_MAX_RECORDS, needed))
            else:
                self._pending_history_records = HISTORY_MAX_RECORDS

        _LOGGER.info(
            "%s (%s) returned in range: scheduling refresh (history=%d, cranking_check=True)",
            self.vehicle_name,
            self.mac,
            self._pending_history_records,
        )
        if trigger_refresh:
            self.async_set_updated_data(self.last_valid_telemetry)
            self.hass.async_create_task(self.async_request_refresh())

    @callback
    def _on_ble_advertisement(
        self,
        service_info: bluetooth.BluetoothServiceInfoBleak,
        _change: bluetooth.BluetoothChange,
    ) -> None:
        """Update RSSI and trigger priority refresh on vehicle return."""
        now = dt_util.utcnow()
        self.last_seen = now
        self._last_seen_monotonic = service_info.time
        self.rssi = service_info.rssi

        if not self.is_in_box:
            self._mark_returned(now, trigger_refresh=True)

    @callback
    def _check_presence_timeout(self, now: datetime) -> None:
        """Check real BLE scanner monotonic timestamp to detect departure accurately."""
        info = bluetooth.async_last_service_info(self.hass, self.mac, connectable=True)
        if info is not None:
            self.rssi = info.rssi
            if self._last_seen_monotonic is None or info.time > self._last_seen_monotonic:
                delta_mono = max(0.0, time.monotonic() - info.time)
                self._last_seen_monotonic = info.time
                self.last_seen = now - timedelta(seconds=delta_mono)
                if not self.is_in_box and delta_mono < self.away_timeout:
                    self._mark_returned(now, trigger_refresh=True)
                    return

        if self._last_seen_monotonic is not None:
            elapsed = time.monotonic() - self._last_seen_monotonic
        elif self.last_seen is not None:
            elapsed = (now - self.last_seen).total_seconds()
        else:
            return

        if self.is_in_box and elapsed > self.away_timeout:
            self.is_in_box = False
            self.last_departed = now
            _LOGGER.info(
                "%s (%s) marked away (no BLE signal for %ds)",
                self.vehicle_name,
                self.mac,
                int(elapsed),
            )
            self.async_set_updated_data(self.last_valid_telemetry)

    def get_ble_semaphore(self) -> asyncio.Semaphore:
        """Return shared global BLE semaphore sized by configured proxy concurrency."""
        domain_data: dict[str, Any] = self.hass.data.setdefault(DOMAIN, {})
        desired = max(1, min(3, self.max_concurrent_ble))
        if (
            "ble_semaphore" not in domain_data
            or domain_data.get("ble_semaphore_size") != desired
        ):
            domain_data["ble_semaphore"] = asyncio.Semaphore(desired)
            domain_data["ble_semaphore_size"] = desired
        return domain_data["ble_semaphore"]

    async def _async_update_data(self) -> BM6Telemetry | None:
        """Execute GATT polling controlled by the global BLE concurrency semaphore."""
        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.mac, connectable=True
        )
        if ble_device is not None and not self.is_in_box:
            now = dt_util.utcnow()
            self.last_seen = now
            self._last_seen_monotonic = time.monotonic()
            self._mark_returned(now, trigger_refresh=False)

        if not self.is_in_box and self._first_poll_done:
            _LOGGER.debug("%s is away: skipping GATT poll", self.vehicle_name)
            return self.last_valid_telemetry

        if ble_device is None:
            self.consecutive_errors += 1
            if self.last_valid_telemetry is not None:
                return self.last_valid_telemetry
            raise UpdateFailed(f"BLE device {self.mac} not reachable")

        records_to_fetch = self._pending_history_records if self.history_sync_enabled else 0
        force_crank = (
            (not self._first_poll_done)
            or self._pending_cranking_check
            or (records_to_fetch > 0)
        )

        async with self.get_ble_semaphore():
            try:
                now = dt_util.utcnow()
                telemetry = await async_poll_bm6(
                    ble_device,
                    reference_time=now,
                    fetch_cranking=force_crank,
                    history_records=records_to_fetch,
                )
            except Exception as err:  # noqa: BLE001
                self.consecutive_errors += 1
                _LOGGER.warning(
                    "Polling failed for %s (%s) [attempt %d]: %s",
                    self.vehicle_name,
                    self.mac,
                    self.consecutive_errors,
                    err,
                )
                if self.last_valid_telemetry is not None:
                    return self.last_valid_telemetry
                raise UpdateFailed(f"Error reading {self.vehicle_name}: {err}") from err
            finally:
                await asyncio.sleep(0.4)

        self._first_poll_done = True
        self._pending_history_records = 0
        self._pending_cranking_check = False
        self.consecutive_errors = 0
        self.last_poll_success = dt_util.utcnow()
        self.last_seen = self.last_poll_success
        self._last_seen_monotonic = time.monotonic()
        self.is_in_box = True
        self.last_valid_telemetry = telemetry

        prev_state = self._last_battery_state
        new_state = self.compute_battery_state()
        self._last_battery_state = new_state
        if prev_state == "charging" and new_state != "charging" and not force_crank:
            _LOGGER.debug(
                "%s (%s): state %s -> %s, scheduling cranking check on next poll",
                self.vehicle_name,
                self.mac,
                prev_state,
                new_state,
            )
            self._pending_cranking_check = True

        if telemetry.cranking is not None:
            self.last_cranking = telemetry.cranking

        if telemetry.history:
            self.last_history_sync = self.last_poll_success
            self.last_history_count = len(telemetry.history)
            self.last_history_samples = [
                {
                    "t": s.timestamp.isoformat(),
                    "v": s.voltage,
                    "soc": s.soc,
                    "temp": s.temperature,
                }
                for s in telemetry.history
            ]
            self._import_history_to_recorder(telemetry.history)

        return telemetry

    def _import_history_to_recorder(self, samples: list[HistorySample]) -> None:
        """Import offline samples into Home Assistant Long-Term Statistics."""
        ent_reg = er.async_get(self.hass)
        voltage_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_voltage")
        soc_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_soc")
        temp_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_temperature")

        if not voltage_eid:
            return

        hourly: dict[datetime, list[HistorySample]] = defaultdict(list)
        for s in samples:
            hour_start = s.timestamp.replace(minute=0, second=0, microsecond=0)
            hourly[hour_start].append(s)

        sorted_hours = sorted(hourly.keys())
        if len(sorted_hours) <= 1:
            return
        completed_hours = sorted_hours[:-1]

        v_stats: list[StatisticData] = []
        s_stats: list[StatisticData] = []
        t_stats: list[StatisticData] = []

        for hour in completed_hours:
            bucket = hourly[hour]
            volts = [x.voltage for x in bucket]
            v_stats.append(
                StatisticData(
                    start=hour,
                    mean=round(sum(volts) / len(volts), 3),
                    min=min(volts),
                    max=max(volts),
                )
            )
            if soc_eid:
                socs = [float(x.soc) for x in bucket]
                s_stats.append(
                    StatisticData(
                        start=hour,
                        mean=round(sum(socs) / len(socs), 1),
                        min=min(socs),
                        max=max(socs),
                    )
                )
            if temp_eid:
                temps = [float(x.temperature) for x in bucket]
                t_stats.append(
                    StatisticData(
                        start=hour,
                        mean=round(sum(temps) / len(temps), 1),
                        min=min(temps),
                        max=max(temps),
                    )
                )

        if v_stats:
            async_import_statistics(
                self.hass,
                StatisticMetaData(
                    has_mean=True,
                    has_sum=False,
                    name=f"{self.vehicle_name} Voltage",
                    source="recorder",
                    statistic_id=voltage_eid,
                    unit_of_measurement=UnitOfElectricPotential.VOLT,
                ),
                v_stats,
            )
        if soc_eid and s_stats:
            async_import_statistics(
                self.hass,
                StatisticMetaData(
                    has_mean=True,
                    has_sum=False,
                    name=f"{self.vehicle_name} State of Charge",
                    source="recorder",
                    statistic_id=soc_eid,
                    unit_of_measurement=PERCENTAGE,
                ),
                s_stats,
            )
        if temp_eid and t_stats:
            async_import_statistics(
                self.hass,
                StatisticMetaData(
                    has_mean=True,
                    has_sum=False,
                    name=f"{self.vehicle_name} Temperature",
                    source="recorder",
                    statistic_id=temp_eid,
                    unit_of_measurement=UnitOfTemperature.CELSIUS,
                ),
                t_stats,
            )
        _LOGGER.info(
            "%s: imported %d hours of offline history into Recorder",
            self.vehicle_name,
            len(completed_hours),
        )

    def _get_profile(self) -> dict[str, Any]:
        """Return active chemistry voltage thresholds."""
        if self.battery_type == BATTERY_TYPE_CUSTOM:
            v100 = self.custom_v_100
            v0 = self.custom_v_0
            sulf = round(v0 + (v100 - v0) * 0.45, 2)
            return {
                "v100": v100,
                "v0": v0,
                "sulfation": sulf,
                "charging": round(v100 + 0.35, 2),
                "temp_comp": True,
            }
        return BATTERY_PROFILES.get(self.battery_type, BATTERY_PROFILES[DEFAULT_BATTERY_TYPE])

    def get_effective_soc(self) -> int | None:
        """Return either native BM6 algorithm SoC or direct voltage-curve SoC."""
        t = self.last_valid_telemetry
        if t is None:
            return None
        if self.soc_mode == SOC_MODE_VOLTAGE:
            prof = self._get_profile()
            v100 = float(prof["v100"])
            v0 = float(prof["v0"])
            if v100 <= v0:
                return t.soc
            pct = ((t.voltage - v0) / (v100 - v0)) * 100.0
            return max(0, min(100, round(pct)))
        return t.soc

    def get_compensated_voltage(self) -> float | None:
        """Compute temperature-normalized voltage at 25 °C."""
        t = self.last_valid_telemetry
        if t is None:
            return None
        prof = self._get_profile()
        if not prof.get("temp_comp", True):
            return t.voltage
        return round(t.voltage + 0.024 * (t.temperature - 25.0), 2)

    def get_sulfation_threshold(self) -> float:
        """Return sulfation/undervoltage threshold for selected battery chemistry."""
        return float(self._get_profile()["sulfation"])

    def is_sulfation_risk(self) -> bool:
        """True if vehicle is in range, not charging, and normalized voltage is below threshold."""
        if not self.is_in_box or self.last_valid_telemetry is None:
            return False
        if self.compute_battery_state() == "charging":
            return False
        v25 = self.get_compensated_voltage()
        if v25 is None:
            return False
        return v25 < self.get_sulfation_threshold()

    def compute_battery_state(self) -> str:
        """Compute normalized battery state key."""
        if not self.is_in_box:
            return "away"
        if self.last_valid_telemetry is None:
            return "unknown"

        t = self.last_valid_telemetry
        prof = self._get_profile()
        if t.charging_flag == 0x02 or t.voltage >= float(prof["charging"]):
            return "charging"
        if t.voltage >= float(prof["sulfation"]):
            return "resting"
        if t.voltage >= float(prof["v0"]) + 0.20:
            return "discharging"
        return "low"

    def async_shutdown_listeners(self) -> None:
        """Unsubscribe BLE callbacks and timers."""
        if self._unsub_adv:
            self._unsub_adv()
        if self._unsub_watchdog:
            self._unsub_watchdog()
        if self._unsub_initial_bg:
            self._unsub_initial_bg()
