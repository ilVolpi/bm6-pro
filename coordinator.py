"""Coordinator with shared BLE serialization, proxy-offline guard, cranking archive & advisory."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta
import json
import logging
import math
from pathlib import Path
import time
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import (
    ElectricPotentialConverter,
    TemperatureConverter,
)

from .bm6_protocol import BM6Telemetry, CrankingData, HistorySample, async_poll_bm6
from .const import (
    ADVISORY_BATTERY_DEGRADED,
    ADVISORY_CHARGE_AND_RETEST,
    ADVISORY_CHARGE_RECOMMENDED,
    ADVISORY_OK,
    ADVISORY_UNKNOWN,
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
    CRANKING_ARCHIVE_MAX,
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
    EVENT_CRANKING_RECORDED,
    HISTORY_MAX_RECORDS,
    HISTORY_STEP_SECONDS,
    OCV_TEMP_COEFF_V_PER_C,
    SHARED_BLE_SEMAPHORE_KEY,
    SOC_MODE_VOLTAGE,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)


def _write_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write a JSON export file atomically (runs in executor)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    tmp_path.write_text(
        json.dumps(payload, separators=(",", ":")),
        encoding="utf-8",
    )
    tmp_path.replace(path)


class BM6ProCoordinator(DataUpdateCoordinator[BM6Telemetry | None]):
    """Manages BLE presence, proxy-offline guard, shared semaphore polling, history & cranking."""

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
            opts.get(
                CONF_MAX_CONCURRENT_BLE,
                data.get(CONF_MAX_CONCURRENT_BLE, DEFAULT_MAX_CONCURRENT_BLE),
            )
        )

        # Presence & BLE scanner/proxy availability tracking (cold-start safe)
        self._started_monotonic: float = time.monotonic()
        self.is_in_box: bool = False
        self.scanner_online: bool = True
        self.last_scanner_source: str | None = None
        self.last_seen: datetime | None = None
        self._last_seen_monotonic: float | None = None
        self.last_departed: datetime | None = None
        self.last_returned: datetime | None = None
        self.rssi: int | None = None

        # Anti-unavailable, cranking archive & historical cache
        self.last_valid_telemetry: BM6Telemetry | None = None
        self.last_cranking: CrankingData | None = None
        self.cranking_archive: list[dict[str, Any]] = []
        self.last_poll_success: datetime | None = None
        self.last_history_sync: datetime | None = None
        self.last_history_count: int = 0
        self.last_history_samples: list[dict[str, Any]] = []
        self.consecutive_errors: int = 0
        self._first_poll_done: bool = False
        self._pending_history_records: int = 0
        self._pending_cranking_check: bool = True
        self._unsub_initial_bg: Any = None

        self._mac_slug = self.mac.lower().replace(":", "_")
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}_{self._mac_slug}"
        )
        self._storage_loaded: bool = False

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.mac}",
            update_interval=timedelta(seconds=scan_interval),
        )

        # Seed presence and scanner source accurately from HA's BLE scanner cache
        initial_info = bluetooth.async_last_service_info(hass, self.mac, connectable=True)
        if initial_info is not None:
            age = max(0.0, time.monotonic() - initial_info.time)
            self._last_seen_monotonic = initial_info.time
            self.last_seen = dt_util.utcnow() - timedelta(seconds=age)
            self.rssi = initial_info.rssi
            self.last_scanner_source = getattr(initial_info, "source", None)
            if age < self.away_timeout:
                self.is_in_box = True

        self.scanner_online = self._check_scanner_online()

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

    def _check_scanner_online(self) -> bool:
        """Check whether the BLE proxy/scanner serving this BM6 is currently online."""
        try:
            if bluetooth.async_scanner_count(self.hass, connectable=True) == 0:
                return False
            if self.last_scanner_source and hasattr(bluetooth, "async_current_scanners"):
                scanners = bluetooth.async_current_scanners(self.hass)
                if scanners:
                    active_sources = {
                        getattr(s, "source", None)
                        for s in scanners
                        if getattr(s, "connectable", True)
                    }
                    if self.last_scanner_source not in active_sources:
                        return False
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: scanner online check error: %s", self.vehicle_name, err)
        return True

    async def _async_load_storage(self) -> None:
        """Load persisted cranking event & rolling archive from .storage/."""
        if self._storage_loaded:
            return
        self._storage_loaded = True
        try:
            stored = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: failed loading cranking store: %s", self.vehicle_name, err)
            return
        if not isinstance(stored, dict):
            return
        raw_archive = stored.get("cranking_archive")
        if isinstance(raw_archive, list):
            self.cranking_archive = [x for x in raw_archive if isinstance(x, dict)][
                -CRANKING_ARCHIVE_MAX:
            ]
        raw_last = stored.get("last_cranking")
        if isinstance(raw_last, dict) and self.last_cranking is None:
            restored = CrankingData.from_storage_dict(raw_last)
            if restored is not None:
                self.last_cranking = restored

    async def _async_save_cranking(self, cranking: CrankingData) -> bool:
        """Persist latest cranking event, rolling archive, HA event and WWW JSON export.

        Returns True if this was a newly recorded (non-duplicate) cranking event.
        """
        entry_dict = cranking.to_storage_dict()
        sig = cranking.signature()
        is_duplicate = False
        if self.cranking_archive:
            prev = CrankingData.from_storage_dict(self.cranking_archive[-1])
            if prev is not None and prev.signature() == sig:
                is_duplicate = True
        if not is_duplicate:
            self.cranking_archive.append(entry_dict)
            if len(self.cranking_archive) > CRANKING_ARCHIVE_MAX:
                self.cranking_archive = self.cranking_archive[-CRANKING_ARCHIVE_MAX:]

        payload = {
            "mac": self.mac,
            "vehicle_name": self.vehicle_name,
            "updated_at": dt_util.utcnow().isoformat(),
            "last_cranking": entry_dict,
            "cranking_archive": self.cranking_archive,
        }
        try:
            await self._store.async_save(payload)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: failed saving cranking store: %s", self.vehicle_name, err)

        if not is_duplicate:
            self.hass.bus.async_fire(
                EVENT_CRANKING_RECORDED,
                {
                    "mac": self.mac,
                    "vehicle_name": self.vehicle_name,
                    "cranking_voltage": cranking.cranking_voltage,
                    "raw_min_voltage": cranking.raw_min_voltage,
                    "pre_crank_voltage": cranking.pre_crank_voltage,
                    "voltage_drop": cranking.voltage_drop,
                    "cranking_duration_ms": cranking.cranking_duration_ms,
                    "status": cranking.status,
                    "status_code": cranking.status_code,
                    "timestamp": cranking.timestamp.isoformat() if cranking.timestamp else None,
                    "timestamp_source": cranking.timestamp_source,
                    "battery_temp_c": cranking.battery_temp_c,
                    "resting_soc": cranking.resting_soc,
                    "archive_count": len(self.cranking_archive),
                },
            )
            # Optional non-blocking export to /config/www/bm6_pro/<mac>_cranking.json for charting
            try:
                export_path = Path(
                    self.hass.config.path("www", DOMAIN, f"{self._mac_slug}_cranking.json")
                )
                await self.hass.async_add_executor_job(_write_json_atomic, export_path, payload)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("%s: www cranking export skipped: %s", self.vehicle_name, err)

        return not is_duplicate

    def schedule_initial_background_sync(self) -> None:
        """Schedule non-blocking initial live + history sync right after startup."""
        if self.history_sync_enabled:
            self._pending_history_records = HISTORY_MAX_RECORDS

        @callback
        def _kickoff(_now: datetime) -> None:
            async def _init_and_refresh() -> None:
                await self._async_load_storage()
                self.scanner_online = self._check_scanner_online()
                if self.scanner_online and self.is_in_box:
                    await self.async_request_refresh()
                else:
                    self.async_set_updated_data(self.last_valid_telemetry)

            self.hass.async_create_task(_init_and_refresh())

        # Stagger slightly by MAC hash so multiple vehicles don't collide at t=0
        stagger = 1.5 + (int(self.mac.replace(":", ""), 16) % 5) * 0.8
        self._unsub_initial_bg = async_call_later(self.hass, stagger, _kickoff)

    async def async_manual_sync(self) -> None:
        """Force an immediate full sync (history + cranking + live) through the BLE semaphore."""
        self._pending_cranking_check = True
        if self.history_sync_enabled:
            self._pending_history_records = HISTORY_MAX_RECORDS
        _LOGGER.info(
            "%s (%s): manual Sync Now requested (history=%d, cranking_check=True)",
            self.vehicle_name,
            self.mac,
            self._pending_history_records,
        )
        await self.async_request_refresh()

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
            "%s (%s) returned in range (rssi=%s dBm, source=%s): scheduling refresh (history=%d, cranking_check=True)",
            self.vehicle_name,
            self.mac,
            self.rssi,
            self.last_scanner_source,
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
        """Update RSSI/source and trigger priority refresh on vehicle return."""
        now = dt_util.utcnow()
        self.last_seen = now
        self._last_seen_monotonic = service_info.time
        self.rssi = service_info.rssi
        src = getattr(service_info, "source", None)
        if src:
            self.last_scanner_source = src

        was_offline = not self.scanner_online
        self.scanner_online = True

        if not self.is_in_box:
            self._mark_returned(now, trigger_refresh=True)
        elif was_offline:
            _LOGGER.info(
                "%s (%s): BLE scanner %s back online (rssi=%s dBm)",
                self.vehicle_name,
                self.mac,
                self.last_scanner_source,
                self.rssi,
            )
            self.async_set_updated_data(self.last_valid_telemetry)

    @callback
    def _check_presence_timeout(self, now: datetime) -> None:
        """Check BLE scanner health first, then monotonic advertisement timestamps."""
        online_now = self._check_scanner_online()
        if not online_now:
            if self.scanner_online:
                self.scanner_online = False
                _LOGGER.warning(
                    "%s (%s): BLE scanner %s offline — freezing presence (entities set unavailable)",
                    self.vehicle_name,
                    self.mac,
                    self.last_scanner_source or "all",
                )
                self.async_set_updated_data(self.last_valid_telemetry)
            return

        if not self.scanner_online:
            # Scanner just recovered: grant a full away_timeout grace window before declaring Away
            self.scanner_online = True
            self._last_seen_monotonic = time.monotonic()
            _LOGGER.info(
                "%s (%s): BLE scanner %s recovered — resuming presence monitoring",
                self.vehicle_name,
                self.mac,
                self.last_scanner_source or "proxy",
            )
            self.async_set_updated_data(self.last_valid_telemetry)
            return

        info = bluetooth.async_last_service_info(self.hass, self.mac, connectable=True)
        if info is not None:
            self.rssi = info.rssi
            src = getattr(info, "source", None)
            if src:
                self.last_scanner_source = src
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
            elapsed = time.monotonic() - self._started_monotonic

        if self.is_in_box and elapsed > self.away_timeout:
            self.is_in_box = False
            self.last_departed = now
            _LOGGER.info(
                "%s (%s) marked away (no BLE signal for %ds, scanner=%s online)",
                self.vehicle_name,
                self.mac,
                int(elapsed),
                self.last_scanner_source,
            )
            self.async_set_updated_data(self.last_valid_telemetry)

    def get_ble_semaphore(self) -> asyncio.Semaphore:
        """Return BLE semaphore (shared with zoe_obd when any BM6 entry enforces 1 slot).

        Never recreates an active semaphore at runtime to avoid breaking mutual exclusion.
        """
        any_serialized = self.max_concurrent_ble <= 1
        if not any_serialized:
            for entry in self.hass.config_entries.async_entries(DOMAIN):
                val = int(
                    entry.options.get(
                        CONF_MAX_CONCURRENT_BLE,
                        entry.data.get(CONF_MAX_CONCURRENT_BLE, DEFAULT_MAX_CONCURRENT_BLE),
                    )
                )
                if val <= 1:
                    any_serialized = True
                    break

        if any_serialized:
            if SHARED_BLE_SEMAPHORE_KEY not in self.hass.data:
                self.hass.data[SHARED_BLE_SEMAPHORE_KEY] = asyncio.Semaphore(1)
            return self.hass.data[SHARED_BLE_SEMAPHORE_KEY]

        desired = max(1, min(3, self.max_concurrent_ble))
        domain_data: dict[str, Any] = self.hass.data.setdefault(DOMAIN, {})
        if "ble_semaphore" not in domain_data:
            domain_data["ble_semaphore"] = asyncio.Semaphore(desired)
        return domain_data["ble_semaphore"]

    async def _async_update_data(self) -> BM6Telemetry | None:
        """Execute GATT polling controlled by the shared BLE concurrency semaphore."""
        await self._async_load_storage()

        self.scanner_online = self._check_scanner_online()
        if not self.scanner_online:
            _LOGGER.debug(
                "%s (%s): scanner %s offline — skipping GATT poll",
                self.vehicle_name,
                self.mac,
                self.last_scanner_source or "all",
            )
            return self.last_valid_telemetry

        info = bluetooth.async_last_service_info(self.hass, self.mac, connectable=True)
        if info is not None:
            self.rssi = info.rssi
            src = getattr(info, "source", None)
            if src:
                self.last_scanner_source = src

        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.mac, connectable=True
        )
        if ble_device is not None and not self.is_in_box:
            now = dt_util.utcnow()
            self.last_seen = now
            self._last_seen_monotonic = time.monotonic()
            self._mark_returned(now, trigger_refresh=False)

        if not self.is_in_box:
            _LOGGER.debug("%s is away: skipping GATT poll", self.vehicle_name)
            return self.last_valid_telemetry

        if ble_device is None:
            self.consecutive_errors += 1
            if self.last_valid_telemetry is not None:
                return self.last_valid_telemetry
            raise UpdateFailed(f"BLE device {self.mac} not reachable")

        records_to_fetch = self._pending_history_records if self.history_sync_enabled else 0
        extended_crank = (
            (not self._first_poll_done)
            or self._pending_cranking_check
            or (records_to_fetch > 0)
        )
        post_ack_wait = 1.2 if extended_crank else 0.4

        _LOGGER.debug(
            "%s (%s) starting poll (rssi=%s dBm, source=%s, history=%d, crank_wait=%.1fs)",
            self.vehicle_name,
            self.mac,
            self.rssi,
            self.last_scanner_source,
            records_to_fetch,
            post_ack_wait,
        )

        async with self.get_ble_semaphore():
            try:
                now = dt_util.utcnow()
                telemetry = await async_poll_bm6(
                    ble_device,
                    reference_time=now,
                    fetch_cranking=True,
                    cranking_post_ack_timeout=post_ack_wait,
                    history_records=records_to_fetch,
                )
            except Exception as err:  # noqa: BLE001
                self.consecutive_errors += 1
                _LOGGER.warning(
                    "Polling failed for %s (%s) [attempt %d, rssi=%s dBm, source=%s]: %s",
                    self.vehicle_name,
                    self.mac,
                    self.consecutive_errors,
                    self.rssi,
                    self.last_scanner_source,
                    err,
                )
                if self.last_valid_telemetry is not None:
                    return self.last_valid_telemetry
                raise UpdateFailed(f"Error reading {self.vehicle_name}: {err}") from err
            finally:
                await asyncio.sleep(0.5)

        self._first_poll_done = True
        self._pending_history_records = 0
        self._pending_cranking_check = False
        self.consecutive_errors = 0
        self.last_poll_success = dt_util.utcnow()
        self.last_seen = self.last_poll_success
        self._last_seen_monotonic = time.monotonic()
        self.is_in_box = True
        self.last_valid_telemetry = telemetry

        if telemetry.cranking is not None:
            self.last_cranking = telemetry.cranking
            is_new = await self._async_save_cranking(telemetry.cranking)
            _LOGGER.info(
                "%s (%s): cranking captured (%.2fV, %dms, %s, new=%s, archive=%d)",
                self.vehicle_name,
                self.mac,
                telemetry.cranking.cranking_voltage,
                telemetry.cranking.cranking_duration_ms,
                telemetry.cranking.status,
                is_new,
                len(self.cranking_archive),
            )

        if telemetry.history:
            self.last_history_sync = self.last_poll_success
            self.last_history_count = len(telemetry.history)
            self.last_history_samples = [
                {
                    "t": s.timestamp.isoformat(),
                    "v": s.voltage,
                    "soc": s.soc,
                    "temp": s.temperature,
                    "flag": s.flag,
                }
                for s in telemetry.history
            ]
            try:
                self._import_history_to_recorder(telemetry.history)
            except Exception as err:  # noqa: BLE001
                _LOGGER.warning(
                    "%s: failed importing offline history into Recorder: %s",
                    self.vehicle_name,
                    err,
                )

        return telemetry

    def _import_history_to_recorder(self, samples: list[HistorySample]) -> None:
        """Import completed past hours of offline samples into HA Long-Term Statistics."""
        ent_reg = er.async_get(self.hass)
        voltage_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_voltage")
        soc_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_soc")
        temp_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_temperature")

        if not voltage_eid:
            return

        current_hour_start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        hourly: dict[datetime, list[HistorySample]] = defaultdict(list)
        for s in samples:
            hour_start = s.timestamp.replace(minute=0, second=0, microsecond=0)
            if hour_start < current_hour_start:
                hourly[hour_start].append(s)

        completed_hours = sorted(hourly.keys())
        if not completed_hours:
            return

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
                    mean_type=StatisticMeanType.ARITHMETIC,
                    has_sum=False,
                    name=f"{self.vehicle_name} Voltage",
                    source="recorder",
                    statistic_id=voltage_eid,
                    unit_class=ElectricPotentialConverter.UNIT_CLASS,
                    unit_of_measurement=UnitOfElectricPotential.VOLT,
                ),
                v_stats,
            )
        if soc_eid and s_stats:
            async_import_statistics(
                self.hass,
                StatisticMetaData(
                    mean_type=StatisticMeanType.ARITHMETIC,
                    has_sum=False,
                    name=f"{self.vehicle_name} State of Charge",
                    source="recorder",
                    statistic_id=soc_eid,
                    unit_class=None,
                    unit_of_measurement=PERCENTAGE,
                ),
                s_stats,
            )
        if temp_eid and t_stats:
            async_import_statistics(
                self.hass,
                StatisticMetaData(
                    mean_type=StatisticMeanType.ARITHMETIC,
                    has_sum=False,
                    name=f"{self.vehicle_name} Temperature",
                    source="recorder",
                    statistic_id=temp_eid,
                    unit_class=TemperatureConverter.UNIT_CLASS,
                    unit_of_measurement=UnitOfTemperature.CELSIUS,
                ),
                t_stats,
            )
        _LOGGER.info(
            "%s: imported %d completed hours of offline history into Recorder",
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
        """Compute OCV temperature-normalized voltage at 25 °C (~+1.2 mV/°C for lead-acid)."""
        t = self.last_valid_telemetry
        if t is None:
            return None
        prof = self._get_profile()
        if not prof.get("temp_comp", True):
            return t.voltage
        return round(t.voltage - OCV_TEMP_COEFF_V_PER_C * (t.temperature - 25.0), 2)

    def get_sulfation_threshold(self) -> float:
        """Return sulfation/undervoltage threshold for selected battery chemistry."""
        return float(self._get_profile()["sulfation"])

    def is_sulfation_risk(self) -> bool:
        """True if vehicle is in range, strictly resting (not charging), and OCV is below threshold."""
        if not self.scanner_online or not self.is_in_box or self.last_valid_telemetry is None:
            return False
        if self.compute_battery_state() == "charging":
            return False
        if self.last_valid_telemetry.charging_flag != 0x00:
            return False
        v25 = self.get_compensated_voltage()
        if v25 is None:
            return False
        return v25 < self.get_sulfation_threshold()

    def compute_battery_advisory(self) -> tuple[str, list[str]]:
        """Evaluate combined resting voltage + cranking health into an actionable advisory.

        Separates low-charge conditions (where attaching a charger is the right first action)
        from weak cranking despite a fully charged / maintained battery (high internal resistance).
        """
        t = self.last_valid_telemetry
        if not self.scanner_online or t is None:
            return ADVISORY_UNKNOWN, []

        prof = self._get_profile()
        is_charging = t.charging_flag == 0x02 or t.voltage >= float(prof["charging"])
        v25 = self.get_compensated_voltage()
        thresh = self.get_sulfation_threshold()
        low_ocv = (not is_charging) and (v25 is not None) and (v25 < thresh)

        c = self.last_cranking
        weak_crank = c is not None and (c.status == "low" or c.cranking_voltage < 9.6)

        reasons: list[str] = []
        if low_ocv and weak_crank:
            reasons.extend(["low_resting_voltage", "weak_cranking"])
            return ADVISORY_CHARGE_AND_RETEST, reasons
        if low_ocv:
            reasons.append("low_resting_voltage")
            return ADVISORY_CHARGE_RECOMMENDED, reasons
        if weak_crank:
            well_charged = (
                is_charging
                or (self.get_effective_soc() or 0) >= 90
                or (v25 is not None and v25 >= thresh + 0.15)
            )
            if well_charged:
                reasons.append("weak_cranking_despite_charged")
                return ADVISORY_BATTERY_DEGRADED, reasons
            reasons.extend(["borderline_resting_voltage", "weak_cranking"])
            return ADVISORY_CHARGE_AND_RETEST, reasons

        return ADVISORY_OK, reasons

    def is_charge_recommended(self) -> bool:
        """True when attaching a battery charger is the recommended immediate action.

        Designed to drive a simple garage status indicator (e.g. Red LED) without
        staying stuck ON for an already-maintained battery with degraded CCA.
        """
        advisory, _ = self.compute_battery_advisory()
        return advisory in (ADVISORY_CHARGE_RECOMMENDED, ADVISORY_CHARGE_AND_RETEST)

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
