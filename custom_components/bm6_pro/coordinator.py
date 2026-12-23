"""Coordinator with shared BLE serialization, proxy-offline guard, cranking archive & history backfill."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import datetime, timedelta
import gzip
import json
import logging
import math
from pathlib import Path
import time
from typing import Any

from homeassistant.components import bluetooth
from homeassistant.components.recorder import get_instance as get_recorder_instance
from homeassistant.components.recorder.models import (
    StatisticData,
    StatisticMeanType,
    StatisticMetaData,
)
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STOP,
    PERCENTAGE,
    UnitOfElectricPotential,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.event import async_call_later, async_track_time_interval
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import (
    ElectricPotentialConverter,
    TemperatureConverter,
)

from .bm6_protocol import (
    BM6Telemetry,
    CrankingData,
    HistorySample,
    HistoryTransferStats,
    async_poll_bm6,
)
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
    CONF_RAW_HISTORY_DUMP,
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
    DEFAULT_RAW_HISTORY_DUMP,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_MODE,
    DOMAIN,
    EVENT_CRANKING_RECORDED,
    HISTORY_MANUAL_BUTTON_RECORDS,
    HISTORY_MAX_RETRIES,
    HISTORY_MIN_GAP_SECONDS,
    HISTORY_MIN_SAMPLES_PER_HOUR,
    HISTORY_PROTOCOL_MAX_RECORDS,
    HISTORY_RETURN_MAX_RECORDS,
    HISTORY_STEP_SECONDS,
    OCV_TEMP_COEFF_V_PER_C,
    PRESENCE_PERSIST_INTERVAL_S,
    RAW_DUMP_DIR,
    RAW_DUMP_PERIODIC_INTERVAL_S,
    RAW_DUMP_SCHEMA_VERSION,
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


def _write_gzip_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    """Write a gzip-compressed JSON raw dump atomically (runs in executor)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_suffix(".tmp")
    with gzip.open(tmp_path, "wt", encoding="utf-8", compresslevel=6) as fh:
        json.dump(payload, fh, separators=(",", ":"))
    tmp_path.replace(path)


def _parse_iso_dt(value: Any) -> datetime | None:
    """Safely parse an ISO-8601 datetime string from storage."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


class BM6ProCoordinator(DataUpdateCoordinator[BM6Telemetry | None]):
    """Manages BLE presence, proxy-offline guard, shared semaphore polling, history & cranking."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.mac: str = entry.data[CONF_MAC].upper()
        self.vehicle_name: str = entry.data[CONF_NAME]
        self.log_label: str = f"{self.vehicle_name} ({self.mac})"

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
        self.raw_history_dump_enabled: bool = bool(
            opts.get(
                CONF_RAW_HISTORY_DUMP,
                data.get(CONF_RAW_HISTORY_DUMP, DEFAULT_RAW_HISTORY_DUMP),
            )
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
        self._stored_last_seen: datetime | None = None
        self._last_seen_monotonic: float | None = None
        self.last_departed: datetime | None = None
        self.last_returned: datetime | None = None
        self.rssi: int | None = None

        # Anti-unavailable, cranking archive & history transfer summary (kept out of Recorder states)
        self.last_valid_telemetry: BM6Telemetry | None = None
        self.last_cranking: CrankingData | None = None
        self.cranking_archive: list[dict[str, Any]] = []
        self.last_poll_success: datetime | None = None
        self.last_history_sync: datetime | None = None
        self.last_raw_dump: datetime | None = None
        self.last_raw_dump_path: str | None = None
        self.last_history_count: int = 0
        self.last_history_stats: HistoryTransferStats | None = None
        self.last_imported_hours: int = 0
        self.last_skipped_existing_hours: int = 0
        self.consecutive_errors: int = 0
        self._first_poll_done: bool = False
        self._pending_history_records: int = 0
        self._pending_history_force: bool = False
        self._pending_history_import: bool = True
        self._pending_history_overwrite: bool = False
        self._pending_history_save_raw: bool = False
        self._pending_history_window_start: datetime | None = None
        self._pending_history_is_auto: bool = False
        self._pending_history_seq: int = 0
        self._last_completed_history_seq: int = 0
        self._history_retry_count: int = 0
        self._pending_cranking_check: bool = True
        self._manual_sync_lock = asyncio.Lock()
        self._active_manual_sync_task: asyncio.Task[dict[str, Any]] | None = None
        self._active_manual_sync_spec: tuple[int, bool, bool, bool] | None = None
        self._poll_done_event = asyncio.Event()
        self._poll_done_event.set()
        self._last_persisted_monotonic: float | None = None
        self._unsub_initial_bg: Any = None
        self._unsub_stop: Any = None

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
        self._unsub_stop = hass.bus.async_listen_once(
            EVENT_HOMEASSISTANT_STOP,
            self._on_ha_stop,
        )

    @property
    def device_info(self) -> DeviceInfo:
        """Return shared Home Assistant DeviceInfo exposing Bluetooth MAC & serial number."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.mac)},
            connections={(dr.CONNECTION_BLUETOOTH, self.mac)},
            name=self.vehicle_name,
            manufacturer="BM6 Pro (@ilVolpi)",
            model="Battery Monitor BM6",
            serial_number=self.mac,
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
            _LOGGER.debug("%s: scanner online check error: %s", self.log_label, err)
        return True

    def _build_storage_payload(self) -> dict[str, Any]:
        """Build complete persistent payload (cranking archive + presence timestamps)."""
        return {
            "mac": self.mac,
            "vehicle_name": self.vehicle_name,
            "updated_at": dt_util.utcnow().isoformat(),
            "presence": {
                "last_departed": self.last_departed.isoformat() if self.last_departed else None,
                "last_returned": self.last_returned.isoformat() if self.last_returned else None,
                "last_seen": self.last_seen.isoformat() if self.last_seen else None,
                "last_history_sync": (
                    self.last_history_sync.isoformat() if self.last_history_sync else None
                ),
                "last_raw_dump": (
                    self.last_raw_dump.isoformat() if self.last_raw_dump else None
                ),
            },
            "last_cranking": self.last_cranking.to_storage_dict() if self.last_cranking else None,
            "cranking_archive": self.cranking_archive,
        }

    async def _async_load_storage(self) -> None:
        """Load persisted cranking archive & presence timestamps from .storage/."""
        if self._storage_loaded:
            return
        self._storage_loaded = True
        try:
            stored = await self._store.async_load()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: failed loading bm6 store: %s", self.log_label, err)
            return
        if not isinstance(stored, dict):
            return

        raw_presence = stored.get("presence")
        if isinstance(raw_presence, dict):
            if self.last_departed is None:
                self.last_departed = _parse_iso_dt(raw_presence.get("last_departed"))
            if self.last_returned is None:
                self.last_returned = _parse_iso_dt(raw_presence.get("last_returned"))
            self._stored_last_seen = _parse_iso_dt(raw_presence.get("last_seen"))
            if self.last_seen is None and self._stored_last_seen is not None:
                self.last_seen = self._stored_last_seen
            if self.last_history_sync is None:
                self.last_history_sync = _parse_iso_dt(raw_presence.get("last_history_sync"))
            if self.last_raw_dump is None:
                self.last_raw_dump = _parse_iso_dt(raw_presence.get("last_raw_dump"))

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

    async def _on_ha_stop(self, _event: Any) -> None:
        """Persist fresh last_seen before Home Assistant shuts down or restarts."""
        self._unsub_stop = None
        await self.async_persist_state()

    async def async_persist_state(self) -> None:
        """Persist current presence timestamps & cranking archive to .storage/."""
        await self._async_load_storage()
        try:
            await self._store.async_save(self._build_storage_payload())
            self._last_persisted_monotonic = time.monotonic()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: failed saving bm6 store: %s", self.log_label, err)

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

        payload = self._build_storage_payload()
        try:
            await self._store.async_save(payload)
            self._last_persisted_monotonic = time.monotonic()
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: failed saving cranking store: %s", self.log_label, err)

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
            try:
                export_path = Path(
                    self.hass.config.path("www", DOMAIN, f"{self._mac_slug}_cranking.json")
                )
                await self.hass.async_add_executor_job(_write_json_atomic, export_path, payload)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("%s: www cranking export skipped: %s", self.log_label, err)

        return not is_duplicate

    def _compute_needed_history_records(self, gap_seconds: float) -> int:
        """Compute records needed to cover a real absence/downtime plus 1h boundary margin."""
        needed = math.ceil(gap_seconds / HISTORY_STEP_SECONDS) + 35
        return max(10, min(HISTORY_RETURN_MAX_RECORDS, needed))

    def schedule_initial_background_sync(self) -> None:
        """Schedule non-blocking initial live sync; only request history if a real gap occurred."""

        @callback
        def _kickoff(_now: datetime) -> None:
            async def _init_and_refresh() -> None:
                await self._async_load_storage()
                self.scanner_online = self._check_scanner_online()
                now = dt_util.utcnow()

                if self.history_sync_enabled and self.scanner_online and self.is_in_box:
                    gap_start: datetime | None = None
                    if self.last_departed is not None and (
                        self.last_returned is None or self.last_departed > self.last_returned
                    ):
                        gap_start = self.last_departed
                    elif self._stored_last_seen is not None:
                        gap_start = self._stored_last_seen

                    if gap_start is not None:
                        gap_s = max(0.0, (now - gap_start).total_seconds())
                        if gap_s > max(self.away_timeout, HISTORY_MIN_GAP_SECONDS):
                            self._pending_history_records = self._compute_needed_history_records(
                                gap_s
                            )
                            self._pending_history_force = False
                            self._pending_history_import = True
                            self._pending_history_overwrite = False
                            self._pending_history_save_raw = self.raw_history_dump_enabled
                            self._pending_history_window_start = gap_start
                            self._pending_history_is_auto = True
                            self._history_retry_count = 0
                            self._pending_history_seq += 1
                            _LOGGER.info(
                                "%s (%s): startup detected %dm gap since %s — scheduling backfill (history=%d)",
                                self.vehicle_name,
                                self.mac,
                                int(gap_s // 60),
                                gap_start.isoformat(),
                                self._pending_history_records,
                            )

                if self.scanner_online and self.is_in_box:
                    await self.async_request_refresh()
                else:
                    self.async_set_updated_data(self.last_valid_telemetry)

            self.hass.async_create_task(_init_and_refresh())

        # Stagger slightly by MAC hash so multiple vehicles don't collide at t=0
        stagger = 1.5 + (int(self.mac.replace(":", ""), 16) % 5) * 0.8
        self._unsub_initial_bg = async_call_later(self.hass, stagger, _kickoff)

    async def _async_save_raw_history_dump(
        self,
        telemetry: BM6Telemetry,
        captured_at: datetime,
    ) -> str | None:
        """Save an immutable gzipped raw d15505 dump outside /www/ for offline analysis."""
        if not telemetry.raw_history_hex or telemetry.history_stats is None:
            return None

        stats = telemetry.history_stats
        ts_slug = dt_util.as_utc(captured_at).strftime("%Y%m%dT%H%M%SZ")
        rec_tag = stats.trailer_records or stats.parsed_samples or stats.requested
        dump_path = Path(
            self.hass.config.path(
                RAW_DUMP_DIR,
                self._mac_slug,
                f"{ts_slug}_{rec_tag}r.json.gz",
            )
        )

        integration_version = str(
            self.hass.data.get(DOMAIN, {}).get("_version", "unknown")
        )
        payload = {
            "schema_version": RAW_DUMP_SCHEMA_VERSION,
            "integration_version": integration_version,
            "captured_at_utc": dt_util.as_utc(captured_at).isoformat(),
            "mac": self.mac,
            "vehicle_name": self.vehicle_name,
            "battery_type": self.battery_type,
            "soc_mode": self.soc_mode,
            "in_box": self.is_in_box,
            "rssi": self.rssi,
            "device_flag": telemetry.device_flag,
            "live": {
                "voltage": telemetry.voltage,
                "soc": telemetry.soc,
                "temperature": telemetry.temperature,
                "charging_flag": telemetry.charging_flag,
            },
            "history_stats": stats.to_dict(),
            "raw_payload_hex": telemetry.raw_history_hex,
        }
        try:
            await self.hass.async_add_executor_job(_write_gzip_json_atomic, dump_path, payload)
            self.last_raw_dump = captured_at
            self.last_raw_dump_path = str(dump_path)
            _LOGGER.info(
                "%s: saved raw flash dump to %s (%d records)",
                self.log_label,
                dump_path.name,
                rec_tag,
            )
            return str(dump_path)
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("%s: failed saving raw flash dump: %s", self.log_label, err)
            return None

    async def async_manual_sync(
        self,
        history_records: int | None = None,
        import_to_recorder: bool = True,
        full_history: bool = False,
        overwrite_existing: bool = False,
        save_raw_dump: bool | None = None,
    ) -> dict[str, Any]:
        """Force an immediate poll via the shared BLE semaphore and return diagnostic results.

        Coalesces duplicate presses (e.g. repeated UI Sync Now button clicks while waiting on
        the BLE semaphore) so identical requests share the in-flight run instead of stacking.
        Stronger requests (higher record count, import or overwrite upgrade) run sequentially
        via _manual_sync_lock and bypass the 10-second HA coordinator debouncer via async_refresh().
        """
        if full_history:
            req_records = HISTORY_PROTOCOL_MAX_RECORDS
            req_force = True
            req_import = bool(import_to_recorder)
        elif history_records is not None:
            req_records = max(0, min(int(history_records), HISTORY_PROTOCOL_MAX_RECORDS))
            req_force = req_records > 0
            req_import = bool(import_to_recorder)
        elif self.history_sync_enabled:
            req_records = HISTORY_MANUAL_BUTTON_RECORDS
            req_force = False
            req_import = bool(import_to_recorder)
        else:
            req_records = 0
            req_force = False
            req_import = False
        req_overwrite = bool(overwrite_existing) and req_import
        req_save_raw = (
            bool(save_raw_dump)
            if save_raw_dump is not None
            else self.raw_history_dump_enabled
        ) and (req_records > 0)

        # Coalesce duplicate clicks if an equal-or-stronger manual sync is already in flight
        if (
            self._active_manual_sync_task is not None
            and not self._active_manual_sync_task.done()
            and self._active_manual_sync_spec is not None
        ):
            act_rec, act_imp, act_ovw, act_raw = self._active_manual_sync_spec
            if (
                act_rec >= req_records
                and (act_imp or not req_import)
                and (act_ovw or not req_overwrite)
                and (act_raw or not req_save_raw)
            ):
                _LOGGER.debug(
                    "%s: coalescing duplicate manual Sync Now (active history=%d >= requested=%d)",
                    self.log_label,
                    act_rec,
                    req_records,
                )
                return await asyncio.shield(self._active_manual_sync_task)

        async def _execute_manual_sync() -> dict[str, Any]:
            async with self._manual_sync_lock:
                await self._async_load_storage()
                self._pending_cranking_check = True
                self._pending_history_window_start = None
                self._pending_history_is_auto = False
                self._history_retry_count = 0
                self.last_history_stats = None
                self.last_imported_hours = 0
                self.last_skipped_existing_hours = 0
                self.last_raw_dump_path = None

                self._pending_history_records = req_records
                self._pending_history_force = req_force
                self._pending_history_import = req_import
                self._pending_history_overwrite = req_overwrite
                self._pending_history_save_raw = req_save_raw

                self._pending_history_seq += 1
                target_seq = self._pending_history_seq

                _LOGGER.info(
                    "%s: manual Sync Now requested (history=%d, import=%s, overwrite=%s, save_raw=%s)",
                    self.log_label,
                    req_records,
                    req_import,
                    req_overwrite,
                    req_save_raw,
                )

                # If a poll is already in flight, wait for it to finish:
                # - if it had not acquired the BLE semaphore yet, it will pick up target_seq directly
                # - if it was already talking over BLE, it will preserve target_seq for async_refresh()
                if not self._poll_done_event.is_set():
                    await self._poll_done_event.wait()

                if self._last_completed_history_seq < target_seq:
                    await self.async_refresh()

                t = self.last_valid_telemetry
                c = self.last_cranking
                return {
                    "vehicle_name": self.vehicle_name,
                    "mac": self.mac,
                    "in_box": self.is_in_box,
                    "scanner_online": self.scanner_online,
                    "rssi": self.rssi,
                    "voltage": t.voltage if t else None,
                    "soc": self.get_effective_soc(),
                    "temperature": t.temperature if t else None,
                    "state": self.compute_battery_state(),
                    "last_cranking_voltage": c.cranking_voltage if c else None,
                    "last_cranking_timestamp": (
                        c.timestamp.isoformat() if (c and c.timestamp) else None
                    ),
                    "history_stats": (
                        self.last_history_stats.to_dict() if self.last_history_stats else None
                    ),
                    "imported_hours": self.last_imported_hours,
                    "skipped_existing_hours": self.last_skipped_existing_hours,
                    "overwrite_existing": req_overwrite,
                    "raw_dump_path": self.last_raw_dump_path,
                }

        task = asyncio.create_task(_execute_manual_sync())
        self._active_manual_sync_task = task
        self._active_manual_sync_spec = (req_records, req_import, req_overwrite, req_save_raw)
        try:
            return await asyncio.shield(task)
        finally:
            if self._active_manual_sync_task is task:
                self._active_manual_sync_task = None
                self._active_manual_sync_spec = None

    def _mark_returned(self, now: datetime, trigger_refresh: bool = True) -> None:
        """Centralize Away -> Home transition so history and cranking are always scheduled."""
        self.is_in_box = True
        self.last_returned = now
        self._pending_cranking_check = True
        self._pending_history_force = False
        self._pending_history_import = True
        self._pending_history_overwrite = False
        self._pending_history_save_raw = self.raw_history_dump_enabled
        self._pending_history_is_auto = True
        self._history_retry_count = 0

        if self.history_sync_enabled:
            cursor = self.last_departed or self.last_history_sync
            if cursor is not None:
                away_seconds = max(0.0, (now - cursor).total_seconds())
                self._pending_history_records = self._compute_needed_history_records(away_seconds)
                self._pending_history_window_start = cursor
            else:
                self._pending_history_records = HISTORY_RETURN_MAX_RECORDS
                self._pending_history_window_start = None
            self._pending_history_seq += 1

        _LOGGER.info(
            "%s (%s) returned in range (rssi=%s dBm, source=%s): scheduling refresh (history=%d, cranking_check=True)",
            self.vehicle_name,
            self.mac,
            self.rssi,
            self.last_scanner_source,
            self._pending_history_records,
        )
        self.hass.async_create_task(self.async_persist_state())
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
            self.hass.async_create_task(self.async_persist_state())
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
            _LOGGER.debug("%s is away: skipping GATT poll", self.log_label)
            return self.last_valid_telemetry

        if ble_device is None:
            self.consecutive_errors += 1
            if self.last_valid_telemetry is not None:
                return self.last_valid_telemetry
            raise UpdateFailed(f"BLE device {self.mac} not reachable")

        self._poll_done_event.clear()
        try:
            async with self.get_ble_semaphore():
                # Snapshot pending history parameters AFTER acquiring the shared BLE semaphore so
                # any manual Sync Now queued while waiting is picked up immediately instead of dropped.
                seq_started = self._pending_history_seq
                records_to_fetch = (
                    self._pending_history_records
                    if (self.history_sync_enabled or self._pending_history_force)
                    else 0
                )
                should_import_history = self._pending_history_import
                should_overwrite_history = self._pending_history_overwrite
                should_save_raw = self._pending_history_save_raw or (
                    self.raw_history_dump_enabled and records_to_fetch > 0
                )
                history_window_start = self._pending_history_window_start
                is_auto_backfill = self._pending_history_is_auto

                # Periodic archival snapshot for long-parked vehicles when raw archive is enabled
                if (
                    records_to_fetch == 0
                    and self.raw_history_dump_enabled
                    and self._first_poll_done
                ):
                    now_chk = dt_util.utcnow()
                    if self.last_raw_dump is None:
                        records_to_fetch = HISTORY_RETURN_MAX_RECORDS
                        should_import_history = False
                        should_overwrite_history = False
                        should_save_raw = True
                    else:
                        age_s = (now_chk - self.last_raw_dump).total_seconds()
                        if age_s >= RAW_DUMP_PERIODIC_INTERVAL_S:
                            # Overlap by +120 records (~4h) for exact hex stitching
                            records_to_fetch = min(
                                HISTORY_RETURN_MAX_RECORDS,
                                math.ceil(age_s / HISTORY_STEP_SECONDS) + 120,
                            )
                            should_import_history = False
                            should_overwrite_history = False
                            should_save_raw = True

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

                try:
                    now = dt_util.utcnow()
                    telemetry = await async_poll_bm6(
                        ble_device,
                        reference_time=now,
                        fetch_cranking=True,
                        cranking_post_ack_timeout=post_ack_wait,
                        history_records=records_to_fetch,
                        device_label=self.log_label,
                        keep_raw_history=should_save_raw,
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

            if telemetry.history_stats is not None:
                self.last_history_stats = telemetry.history_stats

            history_ok = bool(
                telemetry.history_stats is not None and telemetry.history_stats.integrity_ok
            )
            pending_unchanged = self._pending_history_seq == seq_started

            if records_to_fetch > 0 and not history_ok:
                # Never import incomplete or dropped-packet dumps into Recorder (timestamps would shift)
                self.last_imported_hours = 0
                self.last_skipped_existing_hours = 0
                if pending_unchanged:
                    if is_auto_backfill and self._history_retry_count < HISTORY_MAX_RETRIES:
                        self._history_retry_count += 1
                        _LOGGER.warning(
                            "%s: flash history integrity failed (complete=%s, chunks=%s) — scheduling retry %d/%d on next poll",
                            self.log_label,
                            telemetry.history_stats.complete if telemetry.history_stats else False,
                            telemetry.history_stats.chunks if telemetry.history_stats else 0,
                            self._history_retry_count,
                            HISTORY_MAX_RETRIES,
                        )
                    else:
                        _LOGGER.warning(
                            "%s: flash history integrity failed — skipping Recorder import",
                            self.log_label,
                        )
                        self._pending_history_records = 0
                        self._pending_history_force = False
                        self._pending_history_import = True
                        self._pending_history_overwrite = False
                        self._pending_history_save_raw = False
                        self._pending_history_window_start = None
                        self._pending_history_is_auto = False
                        self._history_retry_count = 0
            else:
                if pending_unchanged:
                    self._pending_history_records = 0
                    self._pending_history_force = False
                    self._pending_history_import = True
                    self._pending_history_overwrite = False
                    self._pending_history_save_raw = False
                    self._pending_history_window_start = None
                    self._pending_history_is_auto = False
                    self._history_retry_count = 0

                if telemetry.history:
                    self.last_history_sync = self.last_poll_success
                    self.last_history_count = len(telemetry.history)
                    if should_save_raw and telemetry.raw_history_hex:
                        await self._async_save_raw_history_dump(
                            telemetry, self.last_poll_success
                        )
                        await self.async_persist_state()
                    if should_import_history:
                        try:
                            imported, skipped = await self._async_import_history_to_recorder(
                                telemetry.history,
                                window_start=history_window_start,
                                overwrite_existing=should_overwrite_history,
                            )
                            self.last_imported_hours = imported
                            self.last_skipped_existing_hours = skipped
                        except Exception as err:  # noqa: BLE001
                            self.last_imported_hours = 0
                            self.last_skipped_existing_hours = 0
                            _LOGGER.warning(
                                "%s: failed importing offline history into Recorder: %s",
                                self.log_label,
                                err,
                            )
                        await self.async_persist_state()
                    else:
                        self.last_imported_hours = 0
                        self.last_skipped_existing_hours = 0

                    stats = telemetry.history_stats
                    _LOGGER.info(
                        "%s: flash history sync complete (parsed=%d/%s, imported=%dh, skipped_existing=%dh, overwrite=%s, elapsed=%dms)",
                        self.log_label,
                        len(telemetry.history),
                        stats.trailer_records if stats else len(telemetry.history),
                        self.last_imported_hours,
                        self.last_skipped_existing_hours,
                        should_overwrite_history,
                        stats.elapsed_ms if stats else 0,
                    )

            # Free large decrypted hex payload from RAM once archival save is complete
            telemetry.raw_history_hex = None

            if seq_started > self._last_completed_history_seq:
                self._last_completed_history_seq = seq_started

            # Throttled periodic checkpoint of last_seen (every 30 min) so even an unclean crash
            # never triggers a multi-hour false startup backfill.
            now_mono = time.monotonic()
            if (
                self._last_persisted_monotonic is None
                or (now_mono - self._last_persisted_monotonic) >= PRESENCE_PERSIST_INTERVAL_S
            ):
                await self.async_persist_state()

            return telemetry
        finally:
            self._poll_done_event.set()

    async def _async_get_existing_statistic_hours(
        self,
        statistic_ids: set[str],
        start_time: datetime,
        end_time: datetime,
    ) -> dict[str, set[datetime]]:
        """Query Recorder LTS for hours that already have recorded data in [start_time, end_time)."""
        existing_by_id: dict[str, set[datetime]] = {sid: set() for sid in statistic_ids}
        if not statistic_ids:
            return existing_by_id

        try:
            recorder = get_recorder_instance(self.hass)
            raw = await recorder.async_add_executor_job(
                statistics_during_period,
                self.hass,
                start_time,
                end_time,
                statistic_ids,
                "hour",
                None,
                {"mean"},
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "%s: could not query existing Recorder hours (falling back to full import): %s",
                self.log_label,
                err,
            )
            return existing_by_id

        for sid, rows in (raw or {}).items():
            target_set = existing_by_id.setdefault(sid, set())
            for row in rows:
                raw_start = row.get("start")
                if isinstance(raw_start, (int, float)):
                    ts_s = raw_start / 1000.0 if raw_start > 1e12 else float(raw_start)
                    hr = datetime.fromtimestamp(ts_s, tz=dt_util.UTC).replace(
                        minute=0, second=0, microsecond=0
                    )
                elif isinstance(raw_start, datetime):
                    hr = dt_util.as_utc(raw_start).replace(
                        minute=0, second=0, microsecond=0
                    )
                else:
                    continue
                if start_time <= hr < end_time:
                    target_set.add(hr)
        return existing_by_id

    async def _async_import_history_to_recorder(
        self,
        samples: list[HistorySample],
        window_start: datetime | None = None,
        overwrite_existing: bool = False,
    ) -> tuple[int, int]:
        """Import full completed past hours of offline samples into HA Long-Term Statistics.

        Returns (imported_hours, skipped_existing_hours).
        Protects existing live Recorder hours by:
          - skipping the ongoing current hour (`hour_start >= current_hour_start`)
          - skipping the oldest truncated boundary hour if the dump starts past minute 4
          - requiring at least HISTORY_MIN_SAMPLES_PER_HOUR (20/30) samples per bucket
          - restricting to hours overlapping `window_start` when known (Away -> Home / downtime gap)
          - skipping hours already present in Recorder LTS unless `overwrite_existing=True`
        """
        if not samples:
            return 0, 0

        ent_reg = er.async_get(self.hass)
        voltage_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_voltage")
        soc_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_soc")
        temp_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_temperature")

        if not voltage_eid:
            return 0, 0

        current_hour_start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
        oldest_ts = samples[0].timestamp
        oldest_hour_start = oldest_ts.replace(minute=0, second=0, microsecond=0)
        skip_oldest_partial = oldest_ts.minute > 4
        min_hour_start = (
            window_start.replace(minute=0, second=0, microsecond=0)
            if window_start is not None
            else None
        )

        hourly: dict[datetime, list[HistorySample]] = defaultdict(list)
        for s in samples:
            hour_start = s.timestamp.replace(minute=0, second=0, microsecond=0)
            if hour_start >= current_hour_start:
                continue
            if skip_oldest_partial and hour_start == oldest_hour_start:
                continue
            if min_hour_start is not None and hour_start < min_hour_start:
                continue
            hourly[hour_start].append(s)

        completed_hours = sorted(
            h for h, b in hourly.items() if len(b) >= HISTORY_MIN_SAMPLES_PER_HOUR
        )
        if not completed_hours:
            return 0, 0

        existing_map: dict[str, set[datetime]] = {}
        if not overwrite_existing:
            target_sids = {eid for eid in (voltage_eid, soc_eid, temp_eid) if eid}
            existing_map = await self._async_get_existing_statistic_hours(
                target_sids,
                completed_hours[0],
                completed_hours[-1] + timedelta(hours=1),
            )

        existing_v = existing_map.get(voltage_eid, set())
        existing_s = existing_map.get(soc_eid, set()) if soc_eid else set()
        existing_t = existing_map.get(temp_eid, set()) if temp_eid else set()

        v_stats: list[StatisticData] = []
        s_stats: list[StatisticData] = []
        t_stats: list[StatisticData] = []
        skipped_existing = 0

        for hour in completed_hours:
            bucket = hourly[hour]
            if overwrite_existing or hour not in existing_v:
                volts = [x.voltage for x in bucket]
                v_stats.append(
                    StatisticData(
                        start=hour,
                        mean=round(sum(volts) / len(volts), 3),
                        min=min(volts),
                        max=max(volts),
                    )
                )
            else:
                skipped_existing += 1

            if soc_eid and (overwrite_existing or hour not in existing_s):
                socs = [float(x.soc) for x in bucket]
                s_stats.append(
                    StatisticData(
                        start=hour,
                        mean=round(sum(socs) / len(socs), 1),
                        min=min(socs),
                        max=max(socs),
                    )
                )
            if temp_eid and (overwrite_existing or hour not in existing_t):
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
        return len(v_stats), skipped_existing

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
        if self._unsub_stop:
            self._unsub_stop()
            self._unsub_stop = None
