"""Coordinator with shared BLE serialization, proxy-offline guard, cranking archive & history backfill."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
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
    async_run_live_session,
)
from .const import (
    ADVISORY_CHARGE_ASAP,
    ADVISORY_CHARGE_RECOMMENDED,
    ADVISORY_DAMAGE_RISK,
    ADVISORY_HYSTERESIS_V,
    ADVISORY_OK,
    ADVISORY_PROACTIVE_RED_ETA_H,
    ADVISORY_PROACTIVE_YELLOW_ETA_H,
    ADVISORY_RED_TO_PURPLE_HOURS,
    ADVISORY_UNKNOWN,
    ADVISORY_YELLOW_TO_RED_HOURS,
    ALERT_ADVISORY_ALL,
    ALERT_ADVISORY_ASAP_DAMAGE,
    ALERT_ADVISORY_OFF,
    BATTERY_PROFILES,
    BATTERY_TYPE_CUSTOM,
    BLE_CONSECUTIVE_ERRORS_ALERT_THRESHOLD,
    BLE_POST_ERROR_COOLDOWN_S,
    BLE_POST_POLL_COOLDOWN_S,
    BLE_PRIORITY_YIELD_TIMEOUT_S,
    CONF_ALERT_ADVISORY_LEVEL,
    CONF_ALERT_BLE_HEALTH,
    CONF_ALERT_COOLDOWN_HOURS,
    CONF_ALERT_CRANKING,
    CONF_ALERT_NOTIFY_SERVICE,
    CONF_ALERTS_ENABLED,
    CONF_AWAY_TIMEOUT,
    CONF_BATTERY_TYPE,
    CONF_CUSTOM_V_0,
    CONF_CUSTOM_V_100,
    CONF_HISTORY_RECONCILE_HOURS,
    CONF_HISTORY_SYNC,
    CONF_MAC,
    CONF_MAX_CONCURRENT_BLE,
    CONF_NAME,
    CONF_RAW_HISTORY_DUMP,
    CONF_SCAN_INTERVAL,
    CONF_SOC_MODE,
    CRANKING_ARCHIVE_MAX,
    DEFAULT_ALERT_ADVISORY_LEVEL,
    DEFAULT_ALERT_BLE_HEALTH,
    DEFAULT_ALERT_COOLDOWN_HOURS,
    DEFAULT_ALERT_CRANKING,
    DEFAULT_ALERT_NOTIFY_SERVICE,
    DEFAULT_ALERTS_ENABLED,
    DEFAULT_AWAY_TIMEOUT,
    DEFAULT_BATTERY_TYPE,
    DEFAULT_CUSTOM_V_0,
    DEFAULT_CUSTOM_V_100,
    DEFAULT_HISTORY_RECONCILE_HOURS,
    DEFAULT_HISTORY_SYNC,
    DEFAULT_MAX_CONCURRENT_BLE,
    DEFAULT_RAW_HISTORY_DUMP,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_MODE,
    DISCHARGE_FAST_MIN_DROP_V,
    DISCHARGE_FAST_MIN_SAMPLES,
    DISCHARGE_FAST_MIN_SPAN_S,
    DISCHARGE_FAST_SLOPE_V_PER_H,
    DISCHARGE_FAST_WINDOW_S,
    DISCHARGE_POST_CHARGE_LOCKOUT_S,
    DOMAIN,
    DRIFT_SLOW_BUCKET_S,
    DRIFT_SLOW_MAX_SLOPE_V_PER_H,
    DRIFT_SLOW_MIN_DROP_V,
    DRIFT_SLOW_MIN_SAMPLES,
    DRIFT_SLOW_MIN_SPAN_S,
    DRIFT_SLOW_WINDOW_S,
    EVENT_ALERT,
    EVENT_CRANKING_RECORDED,
    HISTORY_MANUAL_BUTTON_RECORDS,
    HISTORY_MAX_RETRIES,
    HISTORY_MIN_GAP_SECONDS,
    HISTORY_MIN_SAMPLES_PER_HOUR,
    HISTORY_PROTOCOL_MAX_RECORDS,
    HISTORY_RETURN_MAX_RECORDS,
    HISTORY_STEP_SECONDS,
    LIVE_CSV_DIR,
    LIVE_SESSION_SAMPLE_INTERVAL_S,
    OCV_TEMP_COEFF_V_PER_C,
    PRESENCE_PERSIST_INTERVAL_S,
    RAW_DUMP_DIR,
    RAW_DUMP_PERIODIC_INTERVAL_S,
    RAW_DUMP_SCHEMA_VERSION,
    SHARED_BLE_SEMAPHORE_KEY,
    SOC_MODE_VOLTAGE,
    STORAGE_VERSION,
    TRAFFIC_LIGHT_RGB,
    UNFILLED_GAP_MAX_ENTRIES,
    UNFILLED_GAP_MIN_SECONDS,
    UNFILLED_GAP_RETENTION_DAYS,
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


def _append_csv_lines(path: Path, header: str, lines: list[str]) -> None:
    """Append CSV lines to a file, writing header if new (runs in executor)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    is_new = not path.exists()
    with path.open("a", encoding="utf-8", newline="") as fh:
        if is_new:
            fh.write(header + "\n")
        for line in lines:
            fh.write(line + "\n")


def _parse_iso_dt(value: Any) -> datetime | None:
    """Safely parse an ISO-8601 datetime string from storage."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _compute_ols_slope_v_per_h(samples: list[tuple[float, float]]) -> float | None:
    """Compute Ordinary Least Squares slope in V/hour for (epoch_s, voltage) pairs."""
    n = len(samples)
    if n < 2:
        return None
    t0 = samples[0][0]
    xs = [(t - t0) / 3600.0 for t, _ in samples]
    ys = [v for _, v in samples]
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    denom = sum((x - mean_x) ** 2 for x in xs)
    if denom <= 1e-9:
        return None
    num = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys))
    return num / denom


class BM6ProCoordinator(DataUpdateCoordinator[BM6Telemetry | None]):
    """Manages BLE presence, proxy-offline guard, per-proxy semaphore polling, history & cranking."""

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
        self.history_reconcile_hours: int = max(
            0,
            min(
                24,
                int(
                    opts.get(
                        CONF_HISTORY_RECONCILE_HOURS,
                        data.get(
                            CONF_HISTORY_RECONCILE_HOURS,
                            DEFAULT_HISTORY_RECONCILE_HOURS,
                        ),
                    )
                ),
            ),
        )
        self.last_reconcile_at: datetime | None = None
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
        self.alerts_enabled: bool = bool(
            opts.get(CONF_ALERTS_ENABLED, data.get(CONF_ALERTS_ENABLED, DEFAULT_ALERTS_ENABLED))
        )
        self.alert_advisory_level: str = str(
            opts.get(
                CONF_ALERT_ADVISORY_LEVEL,
                data.get(CONF_ALERT_ADVISORY_LEVEL, DEFAULT_ALERT_ADVISORY_LEVEL),
            )
        )
        self.alert_cranking: bool = bool(
            opts.get(CONF_ALERT_CRANKING, data.get(CONF_ALERT_CRANKING, DEFAULT_ALERT_CRANKING))
        )
        self.alert_ble_health: bool = bool(
            opts.get(
                CONF_ALERT_BLE_HEALTH,
                data.get(CONF_ALERT_BLE_HEALTH, DEFAULT_ALERT_BLE_HEALTH),
            )
        )
        self.alert_cooldown_hours: int = max(
            1,
            min(
                168,
                int(
                    opts.get(
                        CONF_ALERT_COOLDOWN_HOURS,
                        data.get(CONF_ALERT_COOLDOWN_HOURS, DEFAULT_ALERT_COOLDOWN_HOURS),
                    )
                ),
            ),
        )
        self.alert_notify_service: str = str(
            opts.get(
                CONF_ALERT_NOTIFY_SERVICE,
                data.get(CONF_ALERT_NOTIFY_SERVICE, DEFAULT_ALERT_NOTIFY_SERVICE),
            )
            or ""
        ).strip()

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

        # Stuck BLE proxy slot diagnostics
        self._last_connect_error_mono: float | None = None
        self._last_connect_error_msg: str | None = None
        self.last_connect_error: str | None = None
        self.suspected_stuck_proxy_slot: bool = False

        # Anti-unavailable, cranking archive & history transfer summary (kept out of Recorder states)
        self.last_valid_telemetry: BM6Telemetry | None = None
        self.last_cranking: CrankingData | None = None
        self.cranking_archive: list[dict[str, Any]] = []
        self.unfilled_gaps: list[dict[str, Any]] = []
        self.recent_flash_samples: list[tuple[int, float]] = []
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
        self._manual_sync_pending: bool = False
        self._last_poll_skipped_reason: str | None = None
        self._active_poll_phase: str | None = None
        self._priority_poll_pending: bool = False
        self._alert_last_sent: dict[str, float] = {}
        self._alert_last_signature: dict[str, str] = {}
        self._active_alerts: set[str] = set()
        self.next_poll_at: datetime | None = None
        self._active_manual_sync_task: asyncio.Task[dict[str, Any]] | None = None
        self._active_manual_sync_spec: tuple[int, bool, bool, bool] | None = None
        self._pending_history_preview: dict[str, Any] | None = None
        self._live_session_task: asyncio.Task[None] | None = None
        self._live_session_stop_event: asyncio.Event | None = None
        self._live_session_started_at: datetime | None = None
        self._live_session_ends_at: datetime | None = None
        self._live_session_end_mono: float = 0.0
        self._live_session_samples: int = 0
        self._live_session_csv_path: Path | None = None
        self._live_session_error: str | None = None
        self._live_session_latest: BM6Telemetry | None = None
        self._live_session_ring: list[dict[str, Any]] = []
        self._poll_done_event = asyncio.Event()
        self._poll_done_event.set()
        self._last_persisted_monotonic: float | None = None
        self._unsub_initial_bg: Any = None
        self._unsub_stop: Any = None

        # Dual-horizon voltage analytics (fast dV/dt discharging + slow standby drift + traffic-light timers)
        self._fast_resting_samples: list[tuple[float, float]] = []
        self._slow_resting_samples: list[tuple[float, float]] = []
        self.last_charging_end: datetime | None = None
        self.yellow_since: datetime | None = None
        self.red_since: datetime | None = None
        self.current_advisory: str = ADVISORY_UNKNOWN
        self.current_advisory_reasons: list[str] = []
        self.is_active_discharging: bool = False
        self.post_charge_lockout: bool = False
        self.fast_slope_v_per_h: float | None = None
        self.slow_slope_v_per_h: float | None = None
        self.daily_drift_v: float | None = None
        self.estimated_hours_to_charge: float | None = None
        self.estimated_hours_to_damage: float | None = None

        self._mac_slug = self.mac.lower().replace(":", "_")
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}_{self._mac_slug}"
        )
        self._storage_loaded: bool = False

        super().__init__(
            hass,
            _LOGGER,
            name=self.log_label,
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
                "last_poll_success": (
                    self.last_poll_success.isoformat() if self.last_poll_success else None
                ),
            },
            "last_telemetry": (
                {
                    "voltage": self.last_valid_telemetry.voltage,
                    "soc": self.last_valid_telemetry.soc,
                    "temperature": self.last_valid_telemetry.temperature,
                    "charging_flag": self.last_valid_telemetry.charging_flag,
                    "device_flag": self.last_valid_telemetry.device_flag,
                }
                if self.last_valid_telemetry is not None
                else None
            ),
            "analytics": {
                "last_charging_end": (
                    self.last_charging_end.isoformat() if self.last_charging_end else None
                ),
                "yellow_since": self.yellow_since.isoformat() if self.yellow_since else None,
                "red_since": self.red_since.isoformat() if self.red_since else None,
                "current_advisory": self.current_advisory,
                "current_advisory_reasons": list(self.current_advisory_reasons),
                "fast_resting_samples": [
                    [round(ts, 1), round(v, 3)] for ts, v in self._fast_resting_samples[-32:]
                ],
                "slow_resting_samples": [
                    [round(ts, 1), round(v, 3)] for ts, v in self._slow_resting_samples[-175:]
                ],
            },
            "unfilled_gaps": self.unfilled_gaps,
            "recent_flash_samples": [
                [ts, v] for ts, v in self.recent_flash_samples[-1440:]
            ],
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
            if self.last_poll_success is None:
                self.last_poll_success = _parse_iso_dt(raw_presence.get("last_poll_success"))

        raw_tel = stored.get("last_telemetry")
        if isinstance(raw_tel, dict) and self.last_valid_telemetry is None:
            try:
                self.last_valid_telemetry = BM6Telemetry(
                    voltage=float(raw_tel["voltage"]),
                    soc=int(raw_tel["soc"]),
                    temperature=int(raw_tel["temperature"]),
                    charging_flag=int(raw_tel.get("charging_flag", 0)),
                    device_flag=int(raw_tel.get("device_flag", 1)),
                )
            except (KeyError, TypeError, ValueError):
                pass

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

        raw_gaps = stored.get("unfilled_gaps")
        if isinstance(raw_gaps, list) and not self.unfilled_gaps:
            cutoff = dt_util.utcnow() - timedelta(days=UNFILLED_GAP_RETENTION_DAYS)
            cleaned_gaps: list[dict[str, Any]] = []
            for item in raw_gaps:
                if not isinstance(item, dict):
                    continue
                gs = _parse_iso_dt(item.get("start"))
                ge = _parse_iso_dt(item.get("end"))
                if gs is None or ge is None:
                    continue
                gs_u = dt_util.as_utc(gs)
                ge_u = dt_util.as_utc(ge)
                if ge_u > cutoff and (ge_u - gs_u).total_seconds() >= UNFILLED_GAP_MIN_SECONDS:
                    cleaned_gaps.append(
                        {
                            "start": gs_u.isoformat(),
                            "end": ge_u.isoformat(),
                            "reason": str(item.get("reason", "unknown")),
                        }
                    )
            self.unfilled_gaps = cleaned_gaps[-UNFILLED_GAP_MAX_ENTRIES:]

        raw_recent_flash = stored.get("recent_flash_samples")
        if isinstance(raw_recent_flash, list) and not self.recent_flash_samples:
            cutoff_s = int(dt_util.utcnow().timestamp()) - 48 * 3600
            loaded_flash: list[tuple[int, float]] = []
            for pair in raw_recent_flash:
                if isinstance(pair, list) and len(pair) == 2:
                    try:
                        ts_s = int(pair[0])
                        v_val = round(float(pair[1]), 3)
                        if ts_s >= cutoff_s:
                            loaded_flash.append((ts_s, v_val))
                    except (TypeError, ValueError):
                        continue
            loaded_flash.sort(key=lambda x: x[0])
            self.recent_flash_samples = loaded_flash[-1440:]

        raw_analytics = stored.get("analytics")
        if isinstance(raw_analytics, dict):
            if self.last_charging_end is None:
                self.last_charging_end = _parse_iso_dt(raw_analytics.get("last_charging_end"))
            if self.yellow_since is None:
                self.yellow_since = _parse_iso_dt(raw_analytics.get("yellow_since"))
            if self.red_since is None:
                self.red_since = _parse_iso_dt(raw_analytics.get("red_since"))
            saved_adv = raw_analytics.get("current_advisory")
            if self.current_advisory == ADVISORY_UNKNOWN and saved_adv in (
                ADVISORY_OK,
                ADVISORY_CHARGE_RECOMMENDED,
                ADVISORY_CHARGE_ASAP,
                ADVISORY_DAMAGE_RISK,
            ):
                self.current_advisory = saved_adv
            saved_reasons = raw_analytics.get("current_advisory_reasons")
            if isinstance(saved_reasons, list):
                self.current_advisory_reasons = [str(r) for r in saved_reasons]
            if not self._fast_resting_samples and isinstance(
                raw_analytics.get("fast_resting_samples"), list
            ):
                self._fast_resting_samples = [
                    (float(pair[0]), float(pair[1]))
                    for pair in raw_analytics["fast_resting_samples"]
                    if isinstance(pair, list) and len(pair) == 2
                ][-32:]
            if not self._slow_resting_samples and isinstance(
                raw_analytics.get("slow_resting_samples"), list
            ):
                self._slow_resting_samples = [
                    (float(pair[0]), float(pair[1]))
                    for pair in raw_analytics["slow_resting_samples"]
                    if isinstance(pair, list) and len(pair) == 2
                ][-175:]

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
                    "computed_status": self.compute_cranking_status(),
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

    def _merge_recent_flash_samples(self, samples: list[HistorySample]) -> None:
        """Cache the last 48h of 2-minute flash samples so 1h–24h charts have zero gaps."""
        if not samples:
            return
        cutoff_s = int(dt_util.utcnow().timestamp()) - 48 * 3600
        by_min: dict[int, tuple[int, float]] = {
            ts // 60: (ts, v) for ts, v in self.recent_flash_samples if ts >= cutoff_s
        }
        for s in samples:
            ts_s = int(dt_util.as_utc(s.timestamp).timestamp())
            if ts_s >= cutoff_s:
                by_min[ts_s // 60] = (ts_s, round(float(s.voltage), 3))
        merged = sorted(by_min.values(), key=lambda x: x[0])
        self.recent_flash_samples = merged[-1440:]

    def _compute_needed_history_records(self, gap_seconds: float) -> int:
        """Compute records needed to cover a real absence/downtime plus 1h boundary margin."""
        needed = math.ceil(gap_seconds / HISTORY_STEP_SECONDS) + 35
        return max(10, min(HISTORY_RETURN_MAX_RECORDS, needed))

    def _record_unfilled_gap(
        self, start: datetime, end: datetime, reason: str
    ) -> bool:
        """Record an absence/reset window not covered by flash backfill (merged & pruned)."""
        gs = dt_util.as_utc(start)
        ge = dt_util.as_utc(end)
        if (ge - gs).total_seconds() < UNFILLED_GAP_MIN_SECONDS:
            return False

        cutoff = dt_util.utcnow() - timedelta(days=UNFILLED_GAP_RETENTION_DAYS)
        intervals: list[tuple[datetime, datetime, str]] = []
        for item in self.unfilled_gaps:
            s0 = _parse_iso_dt(item.get("start"))
            e0 = _parse_iso_dt(item.get("end"))
            if s0 is None or e0 is None:
                continue
            s0_u, e0_u = dt_util.as_utc(s0), dt_util.as_utc(e0)
            if e0_u > cutoff and (e0_u - s0_u).total_seconds() >= UNFILLED_GAP_MIN_SECONDS:
                intervals.append((s0_u, e0_u, str(item.get("reason", "unknown"))))
        intervals.append((gs, ge, reason))
        intervals.sort(key=lambda x: x[0])

        merged: list[tuple[datetime, datetime, str]] = []
        for cur_s, cur_e, cur_r in intervals:
            if not merged:
                merged.append((cur_s, cur_e, cur_r))
                continue
            prev_s, prev_e, prev_r = merged[-1]
            if cur_s <= prev_e + timedelta(minutes=5):
                merged[-1] = (prev_s, max(prev_e, cur_e), cur_r if cur_e >= prev_e else prev_r)
            else:
                merged.append((cur_s, cur_e, cur_r))

        self.unfilled_gaps = [
            {"start": s.isoformat(), "end": e.isoformat(), "reason": r}
            for s, e, r in merged[-UNFILLED_GAP_MAX_ENTRIES:]
        ]
        return True

    def _resolve_unfilled_gaps_with_range(
        self, covered_start: datetime, covered_end: datetime
    ) -> bool:
        """Trim or remove stored unfilled gaps now covered by verified imported flash history."""
        if not self.unfilled_gaps:
            return False
        cs = dt_util.as_utc(covered_start)
        ce = dt_util.as_utc(covered_end)
        if ce <= cs:
            return False

        updated: list[dict[str, Any]] = []
        changed = False
        for item in self.unfilled_gaps:
            s0 = _parse_iso_dt(item.get("start"))
            e0 = _parse_iso_dt(item.get("end"))
            if s0 is None or e0 is None:
                changed = True
                continue
            gs, ge = dt_util.as_utc(s0), dt_util.as_utc(e0)
            r = str(item.get("reason", "unknown"))
            # No overlap
            if ce <= gs or cs >= ge:
                updated.append({"start": gs.isoformat(), "end": ge.isoformat(), "reason": r})
                continue
            changed = True
            # Left remainder
            if gs < cs and (cs - gs).total_seconds() >= UNFILLED_GAP_MIN_SECONDS:
                updated.append({"start": gs.isoformat(), "end": cs.isoformat(), "reason": r})
            # Right remainder
            if ce < ge and (ge - ce).total_seconds() >= UNFILLED_GAP_MIN_SECONDS:
                updated.append({"start": ce.isoformat(), "end": ge.isoformat(), "reason": r})

        if changed:
            self.unfilled_gaps = updated[-UNFILLED_GAP_MAX_ENTRIES:]
        return changed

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
                            self._pending_history_overwrite = True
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
        """Force an immediate poll via the BLE semaphore and return diagnostic results.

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
                self._priority_poll_pending = True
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

                self._last_poll_skipped_reason = None
                self._manual_sync_pending = True
                try:
                    if self._last_completed_history_seq < target_seq:
                        await self.async_refresh()
                finally:
                    self._manual_sync_pending = False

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
                    "skipped_reason": self._last_poll_skipped_reason,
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
        self.suspected_stuck_proxy_slot = False
        self._last_connect_error_mono = None
        self._last_connect_error_msg = None
        self.last_connect_error = None
        self._fast_resting_samples.clear()
        self._slow_resting_samples.clear()
        self.is_active_discharging = False
        self.fast_slope_v_per_h = None
        self.slow_slope_v_per_h = None
        self.daily_drift_v = None
        self._pending_cranking_check = True
        self._priority_poll_pending = True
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
                # Replace synthetic flat hold_last Recorder hours inside [cursor, current_hour)
                self._pending_history_overwrite = True
            else:
                self._pending_history_records = HISTORY_RETURN_MAX_RECORDS
                self._pending_history_window_start = None
                self._pending_history_overwrite = False
            self._pending_history_seq += 1
        else:
            cursor = self.last_departed or self.last_poll_success or self.last_seen
            if cursor is not None:
                self._record_unfilled_gap(cursor, now, "history_sync_disabled")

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

        self.suspected_stuck_proxy_slot = False
        self._last_connect_error_mono = None
        self._last_connect_error_msg = None
        self.last_connect_error = None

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
                self.next_poll_at = None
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
            self.suspected_stuck_proxy_slot = False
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
                self.suspected_stuck_proxy_slot = False
                self._last_connect_error_mono = None
                self._last_connect_error_msg = None
                self.last_connect_error = None
                if not self.is_in_box and delta_mono < self.away_timeout:
                    self._mark_returned(now, trigger_refresh=True)
                    return

        # Never declare Away while a dedicated Live NOW GATT session is open (advertising pauses while connected)
        if self.is_live_session_active:
            self._last_seen_monotonic = time.monotonic()
            return

        # Never declare Away mid-poll while waiting on the BLE semaphore or talking over GATT
        if self._active_poll_phase in ("queued", "polling"):
            return

        now_mono = time.monotonic()
        if self._last_seen_monotonic is not None:
            elapsed = now_mono - self._last_seen_monotonic
        elif self.last_seen is not None:
            elapsed = (now - self.last_seen).total_seconds()
        else:
            elapsed = now_mono - self._started_monotonic

        if self.is_in_box and elapsed > self.away_timeout:
            self.is_in_box = False
            self.last_departed = now
            self.next_poll_at = None

            err_recent = (
                self._last_connect_error_mono is not None
                and (now_mono - self._last_connect_error_mono) <= (self.away_timeout + 90)
            )
            no_adv_since_err = (
                self._last_seen_monotonic is None
                or self._last_connect_error_mono is None
                or self._last_seen_monotonic <= self._last_connect_error_mono
            )
            err_lower = (self._last_connect_error_msg or "").lower()
            is_stuck_signature = (
                "disconnected" in err_lower
                or "esp_gatt_error" in err_lower
                or "status=133" in err_lower
            )

            if err_recent and no_adv_since_err and is_stuck_signature:
                self.suspected_stuck_proxy_slot = True
                _LOGGER.warning(
                    "%s (%s) marked away %ds after a BLE disconnect error (%s) with zero advertisements since — "
                    "possible stuck GATT slot on BLE proxy %s (verify with nRF Connect or ESPHome Bluetooth Proxy diagnostics/reload)",
                    self.vehicle_name,
                    self.mac,
                    int(now_mono - self._last_connect_error_mono),
                    self._last_connect_error_msg,
                    self.last_scanner_source,
                )
            else:
                self.suspected_stuck_proxy_slot = False
                _LOGGER.info(
                    "%s (%s) marked away (no BLE signal for %ds, scanner=%s online)",
                    self.vehicle_name,
                    self.mac,
                    int(elapsed),
                    self.last_scanner_source,
                )

            self.hass.async_create_task(self.async_persist_state())
            self.async_set_updated_data(self.last_valid_telemetry)
            if self.suspected_stuck_proxy_slot:
                self.hass.async_create_task(self._async_evaluate_alerts())

    def _get_effective_max_concurrent_ble(self) -> int:
        """Return effective per-proxy BLE concurrency (1 if any vehicle enforces serialization)."""
        if self.max_concurrent_ble <= 1:
            return 1
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            val = int(
                entry.options.get(
                    CONF_MAX_CONCURRENT_BLE,
                    entry.data.get(CONF_MAX_CONCURRENT_BLE, DEFAULT_MAX_CONCURRENT_BLE),
                )
            )
            if val <= 1:
                return 1
        return max(1, min(3, self.max_concurrent_ble))

    def get_ble_semaphore(self) -> asyncio.Semaphore:
        """Return per-proxy BLE semaphore enabling multi-proxy parallelism while preserving
        strict serialization with peer integrations (e.g. zoe_obd) on the primary proxy.

        Never recreates an active semaphore at runtime to avoid breaking mutual exclusion.
        """
        desired = self._get_effective_max_concurrent_ble()
        source = self.last_scanner_source or "_default"

        if desired <= 1:
            # Ensure the canonical shared semaphore exists (used by zoe_obd & single-proxy setups)
            primary_sem = self.hass.data.get(SHARED_BLE_SEMAPHORE_KEY)
            if not isinstance(primary_sem, asyncio.Semaphore):
                primary_sem = asyncio.Semaphore(1)
                self.hass.data[SHARED_BLE_SEMAPHORE_KEY] = primary_sem

            if source == "_default":
                return primary_sem

            by_source: dict[str, asyncio.Semaphore] = self.hass.data.setdefault(
                f"{SHARED_BLE_SEMAPHORE_KEY}_by_source", {}
            )
            if source not in by_source:
                # Bind the first seen scanner source to the canonical shared semaphore so
                # single-proxy deployments stay 100% serialized with peer BLE integrations,
                # while any 2nd/3rd BLE proxy gets its own independent Semaphore(1).
                if not by_source:
                    by_source[source] = primary_sem
                else:
                    by_source[source] = asyncio.Semaphore(1)
            return by_source[source]

        domain_data: dict[str, Any] = self.hass.data.setdefault(DOMAIN, {})
        per_source: dict[str, asyncio.Semaphore] = domain_data.setdefault(
            "ble_semaphores_by_source", {}
        )
        if source not in per_source:
            per_source[source] = asyncio.Semaphore(desired)
        return per_source[source]

    def _get_priority_queue_state(
        self, sem: asyncio.Semaphore
    ) -> tuple[set[str], asyncio.Event]:
        """Return (priority_waiters, drained_event) for a given proxy semaphore."""
        queues: dict[int, tuple[set[str], asyncio.Event]] = self.hass.data.setdefault(
            f"{DOMAIN}_ble_priority_queues", {}
        )
        key = id(sem)
        entry = queues.get(key)
        if entry is None:
            ev = asyncio.Event()
            ev.set()
            entry = (set(), ev)
            queues[key] = entry
        return entry

    @asynccontextmanager
    async def _acquire_ble_semaphore(self, priority: bool) -> AsyncIterator[None]:
        """Acquire the per-proxy BLE semaphore, letting returning/manual polls jump ahead."""
        sem = self.get_ble_semaphore()
        waiters, drained_event = self._get_priority_queue_state(sem)
        if priority:
            waiters.add(self.mac)
            drained_event.clear()
        try:
            if not priority:
                deadline = time.monotonic() + BLE_PRIORITY_YIELD_TIMEOUT_S
                while waiters and self.mac not in waiters:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        break
                    try:
                        await asyncio.wait_for(
                            drained_event.wait(), timeout=min(remaining, 5.0)
                        )
                    except asyncio.TimeoutError:
                        continue

            while True:
                await sem.acquire()
                if not priority and waiters and self.mac not in waiters:
                    sem.release()
                    try:
                        await asyncio.wait_for(
                            drained_event.wait(), timeout=BLE_PRIORITY_YIELD_TIMEOUT_S
                        )
                    except asyncio.TimeoutError:
                        pass
                    continue
                break

            try:
                yield
            finally:
                sem.release()
        finally:
            if priority:
                waiters.discard(self.mac)
                if not waiters:
                    drained_event.set()

    def get_traffic_light_info(self) -> dict[str, Any]:
        """Return normalized garage RGB traffic-light state derived from advisory, state & cranking."""
        advisory, _ = self.compute_battery_advisory()
        state = self.compute_battery_state()
        cranking_status = self.compute_cranking_status()
        if not self.is_in_box or not self.scanner_online:
            mode = "off"
        elif state == "charging":
            mode = "charging"
        else:
            mode = advisory
        return {
            "mode": mode,
            "rgb": list(TRAFFIC_LIGHT_RGB.get(mode, TRAFFIC_LIGHT_RGB["unknown"])),
            "cranking_attention": cranking_status in ("degraded", "low"),
        }

    async def _async_dispatch_alert(
        self, alert_kind: str, severity: str, title: str, message: str, signature: str
    ) -> None:
        """Create/update HA persistent notification, fire event, and optionally notify mobile."""
        now_mono = time.monotonic()
        cooldown_s = self.alert_cooldown_hours * 3600.0
        prev_mono = self._alert_last_sent.get(alert_kind)
        prev_sig = self._alert_last_signature.get(alert_kind)
        if (
            prev_mono is not None
            and prev_sig == signature
            and (now_mono - prev_mono) < cooldown_s
        ):
            return

        self._alert_last_sent[alert_kind] = now_mono
        self._alert_last_signature[alert_kind] = signature
        self._active_alerts.add(alert_kind)

        notif_id = f"{DOMAIN}_{self._mac_slug}_{alert_kind}"
        try:
            await self.hass.services.async_call(
                "persistent_notification",
                "create",
                {"notification_id": notif_id, "title": title, "message": message},
                blocking=False,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: persistent_notification create failed: %s", self.log_label, err)

        self.hass.bus.async_fire(
            EVENT_ALERT,
            {
                "mac": self.mac,
                "vehicle_name": self.vehicle_name,
                "alert_kind": alert_kind,
                "severity": severity,
                "title": title,
                "message": message,
            },
        )

        if self.alert_notify_service:
            svc = self.alert_notify_service
            if "." in svc:
                domain, service = svc.split(".", 1)
            else:
                domain, service = "notify", svc
            try:
                await self.hass.services.async_call(
                    domain,
                    service,
                    {"title": title, "message": message},
                    blocking=False,
                )
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("%s: notify service %s.%s failed: %s", self.log_label, domain, service, err)

    async def _async_dismiss_alert(self, alert_kind: str) -> None:
        """Dismiss an active persistent notification when the condition clears."""
        if alert_kind not in self._active_alerts:
            return
        self._active_alerts.discard(alert_kind)
        self._alert_last_signature.pop(alert_kind, None)
        notif_id = f"{DOMAIN}_{self._mac_slug}_{alert_kind}"
        try:
            await self.hass.services.async_call(
                "persistent_notification",
                "dismiss",
                {"notification_id": notif_id},
                blocking=False,
            )
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s: persistent_notification dismiss failed: %s", self.log_label, err)

    async def _async_evaluate_alerts(self) -> None:
        """Evaluate battery advisory, cranking health and BLE/proxy health alerts."""
        if not self.alerts_enabled:
            for kind in list(self._active_alerts):
                await self._async_dismiss_alert(kind)
            return

        # 1. Battery Advisory alerts
        advisory, reasons = self.compute_battery_advisory()
        state = self.compute_battery_state()
        if self.alert_advisory_level == ALERT_ADVISORY_OFF:
            await self._async_dismiss_alert("battery")
        else:
            trigger_levels = (
                (ADVISORY_CHARGE_RECOMMENDED, ADVISORY_CHARGE_ASAP, ADVISORY_DAMAGE_RISK)
                if self.alert_advisory_level == ALERT_ADVISORY_ALL
                else (ADVISORY_CHARGE_ASAP, ADVISORY_DAMAGE_RISK)
            )
            if state != "charging" and advisory in trigger_levels:
                v25 = self.get_compensated_voltage()
                v_str = f"{v25:.2f} V @ 25°C" if v25 is not None else "n/a"
                reason_str = ", ".join(reasons) if reasons else advisory
                await self._async_dispatch_alert(
                    "battery",
                    advisory,
                    f"BM6 Pro — {self.vehicle_name}: {advisory.replace('_', ' ').title()}",
                    f"Battery voltage {v_str} ({reason_str}). Connect charger.",
                    signature=advisory,
                )
            elif advisory == ADVISORY_OK or state == "charging":
                await self._async_dismiss_alert("battery")

        # 2. Cranking health alerts
        crank_status = self.compute_cranking_status()
        if self.alert_cranking and crank_status in ("degraded", "low") and self.last_cranking is not None:
            sig = f"{crank_status}:{self.last_cranking.signature()}"
            await self._async_dispatch_alert(
                "cranking",
                crank_status,
                f"BM6 Pro — {self.vehicle_name}: Cranking {crank_status.title()}",
                (
                    f"Last engine start dipped to {self.last_cranking.cranking_voltage:.2f} V "
                    f"({self.last_cranking.cranking_duration_ms} ms, status={crank_status})."
                ),
                signature=sig,
            )
        elif not self.alert_cranking or crank_status == "normal":
            await self._async_dismiss_alert("cranking")

        # 3. BLE & Proxy health alerts
        if self.alert_ble_health and self.suspected_stuck_proxy_slot:
            await self._async_dispatch_alert(
                "ble_health",
                "warning",
                f"BM6 Pro — {self.vehicle_name}: Suspected Stuck BLE Proxy Slot",
                (
                    f"Vehicle went away shortly after a BLE disconnect error "
                    f"({self.last_connect_error or 'disconnected'}) on scanner "
                    f"{self.last_scanner_source or 'unknown'}. Check/reload the ESPHome Bluetooth Proxy."
                ),
                signature="stuck_slot",
            )
        elif self.alert_ble_health and self.consecutive_errors >= BLE_CONSECUTIVE_ERRORS_ALERT_THRESHOLD:
            await self._async_dispatch_alert(
                "ble_health",
                "warning",
                f"BM6 Pro — {self.vehicle_name}: Repeated BLE Connection Errors",
                (
                    f"{self.consecutive_errors} consecutive BLE poll errors "
                    f"(last: {self.last_connect_error or 'unknown'}, scanner={self.last_scanner_source or 'unknown'})."
                ),
                signature=f"errors:{self.consecutive_errors >= BLE_CONSECUTIVE_ERRORS_ALERT_THRESHOLD}",
            )
        elif not self.alert_ble_health or (not self.suspected_stuck_proxy_slot and self.consecutive_errors == 0):
            await self._async_dismiss_alert("ble_health")

    async def _async_update_data(self) -> BM6Telemetry | None:
        """Execute GATT polling controlled by the per-proxy BLE concurrency semaphore."""
        await self._async_load_storage()

        self.scanner_online = self._check_scanner_online()
        if not self.scanner_online:
            self._last_poll_skipped_reason = "proxy_offline"
            if self._manual_sync_pending:
                _LOGGER.warning(
                    "%s: manual Sync Now skipped — BLE proxy/scanner %s is offline",
                    self.log_label,
                    self.last_scanner_source or "all",
                )
            else:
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

        if not self.is_in_box and not self.is_live_session_active:
            self._last_poll_skipped_reason = "away"
            if self._manual_sync_pending:
                _LOGGER.warning(
                    "%s: manual Sync Now skipped — device is away (no BLE advertisement received by any proxy)",
                    self.log_label,
                )
            else:
                _LOGGER.debug("%s is away: skipping GATT poll", self.log_label)
            return self.last_valid_telemetry

        # When a dedicated Live NOW session is streaming, feed HA sensors at normal scan_interval
        # without opening a competing GATT connection.
        if (
            self.is_live_session_active
            and self._live_session_latest is not None
            and not self._manual_sync_pending
            and self._pending_history_records == 0
        ):
            now = dt_util.utcnow()
            self.last_poll_success = now
            self.last_seen = now
            self._last_seen_monotonic = time.monotonic()
            self.is_in_box = True
            self.last_valid_telemetry = self._live_session_latest
            self._update_voltage_analytics(now)
            if self.update_interval:
                self.next_poll_at = now + self.update_interval
            return self.last_valid_telemetry

        if ble_device is None:
            self._last_poll_skipped_reason = "not_reachable"
            self.consecutive_errors += 1
            if self.last_valid_telemetry is not None:
                return self.last_valid_telemetry
            raise UpdateFailed(f"BLE device {self.mac} not reachable")

        self._last_poll_skipped_reason = None

        self._poll_done_event.clear()
        self._active_poll_phase = "queued"
        use_priority = self._priority_poll_pending or self._manual_sync_pending
        self._priority_poll_pending = False
        try:
            async with self._acquire_ble_semaphore(priority=use_priority):
                self._active_poll_phase = "polling"
                # Refresh BLEDevice right after acquiring semaphore in case a better proxy appeared
                fresh_dev = bluetooth.async_ble_device_from_address(
                    self.hass, self.mac, connectable=True
                )
                if fresh_dev is not None:
                    ble_device = fresh_dev

                # Snapshot pending history parameters AFTER acquiring the BLE semaphore so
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
                is_reconcile_run = False

                # Periodic LTS reconciliation against BM6 flash (Overwrite Differing)
                if (
                    records_to_fetch == 0
                    and self.history_sync_enabled
                    and self.history_reconcile_hours > 0
                    and self._first_poll_done
                ):
                    now_rec = dt_util.utcnow()
                    if (
                        self.last_reconcile_at is None
                        or (now_rec - self.last_reconcile_at).total_seconds()
                        >= self.history_reconcile_hours * 3600
                    ):
                        records_to_fetch = min(
                            HISTORY_RETURN_MAX_RECORDS,
                            self.history_reconcile_hours * 30 + 35,
                        )
                        should_import_history = True
                        should_overwrite_history = True
                        history_window_start = now_rec - timedelta(
                            hours=self.history_reconcile_hours + 1
                        )
                        is_reconcile_run = True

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

                def _resolve_ble_device() -> Any:
                    return (
                        bluetooth.async_ble_device_from_address(
                            self.hass, self.mac, connectable=True
                        )
                        or ble_device
                    )

                poll_failed = False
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
                        ble_device_callback=_resolve_ble_device,
                    )
                except Exception as err:  # noqa: BLE001
                    poll_failed = True
                    self.consecutive_errors += 1
                    self._last_connect_error_mono = time.monotonic()
                    self._last_connect_error_msg = str(err)
                    self.last_connect_error = str(err)
                    _LOGGER.warning(
                        "Polling failed for %s (%s) [attempt %d, rssi=%s dBm, source=%s]: %s",
                        self.vehicle_name,
                        self.mac,
                        self.consecutive_errors,
                        self.rssi,
                        self.last_scanner_source,
                        err,
                    )
                    if self.consecutive_errors >= BLE_CONSECUTIVE_ERRORS_ALERT_THRESHOLD:
                        await self._async_evaluate_alerts()
                    if self.last_valid_telemetry is not None:
                        return self.last_valid_telemetry
                    raise UpdateFailed(f"Error reading {self.vehicle_name}: {err}") from err
                finally:
                    await asyncio.sleep(
                        BLE_POST_ERROR_COOLDOWN_S
                        if poll_failed
                        else BLE_POST_POLL_COOLDOWN_S
                    )

            self._first_poll_done = True
            self._pending_cranking_check = False
            self.consecutive_errors = 0
            self.suspected_stuck_proxy_slot = False
            self._last_connect_error_mono = None
            self._last_connect_error_msg = None
            self.last_connect_error = None
            self.last_poll_success = dt_util.utcnow()
            self.last_seen = self.last_poll_success
            self._last_seen_monotonic = time.monotonic()
            self.is_in_box = True
            self.last_valid_telemetry = telemetry
            self._update_voltage_analytics(self.last_poll_success)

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
                        if is_auto_backfill and history_window_start is not None:
                            if self._record_unfilled_gap(
                                history_window_start,
                                self.last_poll_success,
                                "history_integrity_failed",
                            ):
                                await self.async_persist_state()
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
                    self._merge_recent_flash_samples(telemetry.history)
                    self.last_history_sync = self.last_poll_success
                    if is_reconcile_run:
                        self.last_reconcile_at = self.last_poll_success
                    self.last_history_count = len(telemetry.history)
                    oldest_sample_ts = dt_util.as_utc(telemetry.history[0].timestamp)
                    newest_sample_ts = dt_util.as_utc(telemetry.history[-1].timestamp)
                    gap_state_changed = False

                    if should_save_raw and telemetry.raw_history_hex:
                        await self._async_save_raw_history_dump(
                            telemetry, self.last_poll_success
                        )
                        gap_state_changed = True
                    if should_import_history:
                        try:
                            imported, skipped = await self._async_import_history_to_recorder(
                                telemetry.history,
                                window_start=history_window_start,
                                overwrite_existing=should_overwrite_history,
                            )
                            self.last_imported_hours = imported
                            self.last_skipped_existing_hours = skipped
                            if imported > 0 and self._resolve_unfilled_gaps_with_range(
                                oldest_sample_ts, newest_sample_ts
                            ):
                                gap_state_changed = True
                        except Exception as err:  # noqa: BLE001
                            self.last_imported_hours = 0
                            self.last_skipped_existing_hours = 0
                            _LOGGER.warning(
                                "%s: failed importing offline history into Recorder: %s",
                                self.log_label,
                                err,
                            )
                        gap_state_changed = True
                    else:
                        self.last_imported_hours = 0
                        self.last_skipped_existing_hours = 0

                    # Detect flash reset / power-cycle / frozen BM6 leaving an uncovered absence gap
                    if is_auto_backfill and history_window_start is not None:
                        ws_utc = dt_util.as_utc(history_window_start)
                        uncovered_end = min(oldest_sample_ts, self.last_poll_success)
                        uncovered_s = (uncovered_end - ws_utc).total_seconds()
                        if uncovered_s >= UNFILLED_GAP_MIN_SECONDS:
                            if self._record_unfilled_gap(
                                ws_utc, uncovered_end, "flash_reset_or_truncated"
                            ):
                                gap_state_changed = True
                            _LOGGER.warning(
                                "%s: flash history did not cover %.1fh of absence (%s -> %s; oldest flash sample=%s) — possible BM6 reset/freeze or power disconnect; marking as data gap",
                                self.log_label,
                                uncovered_s / 3600.0,
                                ws_utc.isoformat(),
                                uncovered_end.isoformat(),
                                oldest_sample_ts.isoformat(),
                            )

                    if gap_state_changed:
                        await self.async_persist_state()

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
                elif records_to_fetch > 0 and is_auto_backfill and history_window_start is not None:
                    ws_utc = dt_util.as_utc(history_window_start)
                    uncovered_s = (self.last_poll_success - ws_utc).total_seconds()
                    if uncovered_s >= UNFILLED_GAP_MIN_SECONDS:
                        if self._record_unfilled_gap(
                            ws_utc, self.last_poll_success, "no_flash_samples"
                        ):
                            await self.async_persist_state()
                        _LOGGER.warning(
                            "%s: flash history returned 0 samples for %.1fh absence (%s -> %s) — possible BM6 reset or power disconnect; marking as data gap",
                            self.log_label,
                            uncovered_s / 3600.0,
                            ws_utc.isoformat(),
                            self.last_poll_success.isoformat(),
                        )

            # Free large decrypted hex payload from RAM once archival save is complete
            telemetry.raw_history_hex = None

            if seq_started > self._last_completed_history_seq:
                self._last_completed_history_seq = seq_started

            await self._async_evaluate_alerts()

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
            self._active_poll_phase = None
            if self.update_interval and self.is_in_box and self.scanner_online:
                self.next_poll_at = dt_util.utcnow() + self.update_interval
            else:
                self.next_poll_at = None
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

    def _bucket_completed_hourly_samples(
        self,
        samples: list[HistorySample],
        window_start: datetime | None = None,
    ) -> dict[datetime, list[HistorySample]]:
        """Group offline samples into complete past UTC hours meeting minimum sample density."""
        if not samples:
            return {}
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

        return {
            h: b for h, b in hourly.items() if len(b) >= HISTORY_MIN_SAMPLES_PER_HOUR
        }

    async def async_preview_full_history(self) -> dict[str, Any]:
        """Download full BM6 flash history and diff hourly buckets against HA Recorder LTS."""
        async with self._manual_sync_lock:
            await self._async_load_storage()
            self.scanner_online = self._check_scanner_online()
            if not self.scanner_online:
                return {"ok": False, "error": "proxy_offline"}
            if not self.is_in_box:
                return {"ok": False, "error": "away"}

            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.mac, connectable=True
            )
            if ble_device is None:
                return {"ok": False, "error": "not_reachable"}

            if not self._poll_done_event.is_set():
                await self._poll_done_event.wait()

            self._poll_done_event.clear()
            self._active_poll_phase = "queued"
            telemetry: BM6Telemetry | None = None
            try:
                async with self.get_ble_semaphore():
                    self._active_poll_phase = "polling"
                    fresh_dev = bluetooth.async_ble_device_from_address(
                        self.hass, self.mac, connectable=True
                    )
                    if fresh_dev is not None:
                        ble_device = fresh_dev

                    def _resolve_ble_device() -> Any:
                        return (
                            bluetooth.async_ble_device_from_address(
                                self.hass, self.mac, connectable=True
                            )
                            or ble_device
                        )

                    poll_failed = False
                    try:
                        now = dt_util.utcnow()
                        telemetry = await async_poll_bm6(
                            ble_device,
                            reference_time=now,
                            fetch_cranking=True,
                            cranking_post_ack_timeout=1.2,
                            history_records=HISTORY_PROTOCOL_MAX_RECORDS,
                            device_label=self.log_label,
                            keep_raw_history=True,
                            ble_device_callback=_resolve_ble_device,
                        )
                    except Exception as err:  # noqa: BLE001
                        poll_failed = True
                        self.consecutive_errors += 1
                        self._last_connect_error_mono = time.monotonic()
                        self._last_connect_error_msg = str(err)
                        self.last_connect_error = str(err)
                        _LOGGER.warning(
                            "%s: full history preview failed: %s",
                            self.log_label,
                            err,
                        )
                        return {"ok": False, "error": str(err)}
                    finally:
                        await asyncio.sleep(
                            BLE_POST_ERROR_COOLDOWN_S
                            if poll_failed
                            else BLE_POST_POLL_COOLDOWN_S
                        )
            finally:
                self._active_poll_phase = None
                if self.update_interval and self.is_in_box and self.scanner_online:
                    self.next_poll_at = dt_util.utcnow() + self.update_interval
                else:
                    self.next_poll_at = None
                self._poll_done_event.set()

            assert telemetry is not None
            self._first_poll_done = True
            self.consecutive_errors = 0
            self.suspected_stuck_proxy_slot = False
            self._last_connect_error_mono = None
            self._last_connect_error_msg = None
            self.last_connect_error = None
            captured_at = dt_util.utcnow()
            self.last_poll_success = captured_at
            self.last_seen = captured_at
            self._last_seen_monotonic = time.monotonic()
            self.last_valid_telemetry = telemetry
            self._update_voltage_analytics(captured_at)
            if telemetry.cranking is not None:
                self.last_cranking = telemetry.cranking
                await self._async_save_cranking(telemetry.cranking)
            if telemetry.history_stats is not None:
                self.last_history_stats = telemetry.history_stats
            self.async_set_updated_data(telemetry)

            stats = telemetry.history_stats
            if stats is None or not stats.integrity_ok:
                self._pending_history_preview = None
                return {
                    "ok": False,
                    "error": "integrity_failed",
                    "history_stats": stats.to_dict() if stats else None,
                }

            if telemetry.history:
                self._merge_recent_flash_samples(telemetry.history)
            hourly = self._bucket_completed_hourly_samples(telemetry.history)
            completed_hours = sorted(hourly.keys())
            if not completed_hours:
                self._pending_history_preview = None
                return {
                    "ok": True,
                    "history_stats": stats.to_dict(),
                    "completed_hours": 0,
                    "missing_hours": 0,
                    "matching_hours": 0,
                    "differing_hours": 0,
                    "max_abs_delta_v": 0.0,
                    "diffs": [],
                    "oldest_timestamp": stats.oldest_timestamp,
                    "newest_timestamp": stats.newest_timestamp,
                }

            ent_reg = er.async_get(self.hass)
            voltage_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{self.mac}_voltage")
            ha_means: dict[datetime, float] = {}
            if voltage_eid:
                try:
                    recorder = get_recorder_instance(self.hass)
                    raw = await recorder.async_add_executor_job(
                        statistics_during_period,
                        self.hass,
                        completed_hours[0],
                        completed_hours[-1] + timedelta(hours=1),
                        {voltage_eid},
                        "hour",
                        None,
                        {"mean"},
                    )
                    for row in (raw or {}).get(voltage_eid, []):
                        raw_start = row.get("start")
                        mean_v = row.get("mean")
                        if mean_v is None:
                            continue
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
                        ha_means[hr] = round(float(mean_v), 3)
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("%s: history preview recorder query error: %s", self.log_label, err)

            missing_hours = 0
            matching_hours = 0
            diff_rows: list[dict[str, Any]] = []
            max_abs_delta = 0.0
            for hr in completed_hours:
                volts = [s.voltage for s in hourly[hr]]
                bm6_mean = round(sum(volts) / len(volts), 3)
                ha_mean = ha_means.get(hr)
                if ha_mean is None:
                    missing_hours += 1
                    continue
                delta = round(bm6_mean - ha_mean, 3)
                abs_d = abs(delta)
                if abs_d < 0.02:
                    matching_hours += 1
                else:
                    if abs_d > max_abs_delta:
                        max_abs_delta = abs_d
                    diff_rows.append(
                        {
                            "hour": hr.isoformat(),
                            "bm6_mean": bm6_mean,
                            "ha_mean": ha_mean,
                            "delta": delta,
                        }
                    )

            diff_rows.sort(key=lambda r: abs(r["delta"]), reverse=True)
            self._pending_history_preview = {
                "captured_at": captured_at,
                "telemetry": telemetry,
                "samples": list(telemetry.history),
                "oldest_ts": dt_util.as_utc(telemetry.history[0].timestamp),
                "newest_ts": dt_util.as_utc(telemetry.history[-1].timestamp),
            }
            return {
                "ok": True,
                "history_stats": stats.to_dict(),
                "completed_hours": len(completed_hours),
                "missing_hours": missing_hours,
                "matching_hours": matching_hours,
                "differing_hours": len(diff_rows),
                "max_abs_delta_v": round(max_abs_delta, 3),
                "diffs": diff_rows[:15],
                "oldest_timestamp": stats.oldest_timestamp,
                "newest_timestamp": stats.newest_timestamp,
            }

    async def async_apply_history_preview(
        self,
        mode: str,
        save_raw_dump: bool = False,
    ) -> dict[str, Any]:
        """Apply or discard the cached full-history preview without re-polling BLE."""
        preview = self._pending_history_preview
        self._pending_history_preview = None

        if mode == "discard" or preview is None:
            if preview is not None and preview.get("telemetry") is not None:
                preview["telemetry"].raw_history_hex = None
            return {
                "ok": True,
                "mode": "discard",
                "imported_hours": 0,
                "skipped_existing_hours": 0,
            }

        if mode not in ("merge", "overwrite"):
            return {"ok": False, "error": f"invalid_mode: {mode}"}

        overwrite = mode == "overwrite"
        samples: list[HistorySample] = preview["samples"]
        telemetry: BM6Telemetry = preview["telemetry"]
        captured_at: datetime = preview["captured_at"]

        if save_raw_dump and telemetry.raw_history_hex:
            await self._async_save_raw_history_dump(telemetry, captured_at)
        telemetry.raw_history_hex = None

        imported, skipped = await self._async_import_history_to_recorder(
            samples,
            window_start=None,
            overwrite_existing=overwrite,
        )
        self.last_history_sync = captured_at
        self.last_history_count = len(samples)
        self.last_imported_hours = imported
        self.last_skipped_existing_hours = skipped
        if imported > 0:
            self._resolve_unfilled_gaps_with_range(
                preview["oldest_ts"], preview["newest_ts"]
            )
        self._merge_recent_flash_samples(samples)
        await self.async_persist_state()
        self.async_set_updated_data(self.last_valid_telemetry)

        _LOGGER.info(
            "%s: applied full history preview (mode=%s, imported=%dh, skipped=%dh)",
            self.log_label,
            mode,
            imported,
            skipped,
        )
        return {
            "ok": True,
            "mode": mode,
            "imported_hours": imported,
            "skipped_existing_hours": skipped,
        }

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

        hourly = self._bucket_completed_hourly_samples(samples, window_start=window_start)
        completed_hours = sorted(hourly.keys())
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
        """Return active chemistry voltage thresholds (Green/Yellow/Red/Purple)."""
        if self.battery_type == BATTERY_TYPE_CUSTOM:
            v100 = self.custom_v_100
            v0 = self.custom_v_0
            span = max(0.2, v100 - v0)
            return {
                "v100": v100,
                "v0": v0,
                "charge": round(v0 + span * 0.55, 2),
                "asap": round(v0 + span * 0.38, 2),
                "damage": round(v0 + span * 0.22, 2),
                "charging": round(v100 + 0.35, 2),
                "temp_comp": True,
                "sulfates": True,
            }
        return BATTERY_PROFILES.get(self.battery_type, BATTERY_PROFILES[DEFAULT_BATTERY_TYPE])

    def get_advisory_thresholds(self) -> dict[str, float]:
        """Return 25 °C resting OCV thresholds for Yellow/Red/Purple advisory levels."""
        prof = self._get_profile()
        return {
            "charge": float(prof["charge"]),
            "asap": float(prof["asap"]),
            "damage": float(prof["damage"]),
        }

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

    def _update_voltage_analytics(self, now: datetime) -> None:
        """Update fast dV/dt discharge detector, slow standby drift, and 4-level traffic-light advisory.

        Called once per valid live BLE poll so state transitions, hysteresis and persistent
        Yellow/Red timers evolve deterministically without mutating on UI reads.
        """
        t = self.last_valid_telemetry
        if t is None:
            return

        prof = self._get_profile()
        v25 = self.get_compensated_voltage()
        if v25 is None:
            return

        v100 = float(prof["v100"])
        charge_th = float(prof["charge"])
        asap_th = float(prof["asap"])
        damage_th = float(prof["damage"])
        is_charging = t.charging_flag == 0x02 or t.voltage >= float(prof["charging"])
        now_ts = dt_util.as_utc(now).timestamp()

        if is_charging:
            self.last_charging_end = now
            self._fast_resting_samples.clear()
            self._slow_resting_samples.clear()
            self.is_active_discharging = False
            self.post_charge_lockout = True
            self.fast_slope_v_per_h = None
            self.slow_slope_v_per_h = None
            self.daily_drift_v = None
            self.estimated_hours_to_charge = None
            self.estimated_hours_to_damage = None
            self.yellow_since = None
            self.red_since = None
            self.current_advisory = ADVISORY_OK
            self.current_advisory_reasons = ["charging_active"]
            return

        # 1. Surface-charge relaxation guard (90 min after charging OR while v25 > v100)
        in_post_charge_time = (
            self.last_charging_end is not None
            and (now - self.last_charging_end).total_seconds() < DISCHARGE_POST_CHARGE_LOCKOUT_S
        )
        self.post_charge_lockout = in_post_charge_time or (v25 > v100)

        # 2. Fast OLS window (30-60 min resting samples for active Discharging detection)
        self._fast_resting_samples.append((now_ts, v25))
        fast_cutoff = now_ts - DISCHARGE_FAST_WINDOW_S
        self._fast_resting_samples = [
            (ts, v) for ts, v in self._fast_resting_samples if ts >= fast_cutoff
        ]

        fast_slope: float | None = None
        active_discharging = False
        if len(self._fast_resting_samples) >= DISCHARGE_FAST_MIN_SAMPLES:
            span_s = self._fast_resting_samples[-1][0] - self._fast_resting_samples[0][0]
            if span_s >= DISCHARGE_FAST_MIN_SPAN_S:
                raw_slope = _compute_ols_slope_v_per_h(self._fast_resting_samples)
                if raw_slope is not None:
                    fast_slope = round(raw_slope, 4)
                    v_first = self._fast_resting_samples[0][1]
                    v_last = self._fast_resting_samples[-1][1]
                    v_min = min(v for _, v in self._fast_resting_samples)
                    net_drop = round(v_last - v_first, 3)
                    no_rebound = v_last <= (v_min + 0.011)
                    # Allow bypass of 90-min post-charge lockout only if voltage already dropped below Red threshold
                    lockout_active = self.post_charge_lockout and (v25 >= asap_th)
                    if (
                        not lockout_active
                        and raw_slope <= DISCHARGE_FAST_SLOPE_V_PER_H
                        and net_drop <= DISCHARGE_FAST_MIN_DROP_V
                        and no_rebound
                    ):
                        active_discharging = True

        self.fast_slope_v_per_h = fast_slope
        self.is_active_discharging = active_discharging

        # 3. Slow standby drift window (hourly resting samples over 1-7 days, excluded during lockout)
        if not self.post_charge_lockout:
            if (
                not self._slow_resting_samples
                or (now_ts - self._slow_resting_samples[-1][0]) >= DRIFT_SLOW_BUCKET_S
            ):
                self._slow_resting_samples.append((now_ts, v25))
            slow_cutoff = now_ts - DRIFT_SLOW_WINDOW_S
            self._slow_resting_samples = [
                (ts, v) for ts, v in self._slow_resting_samples if ts >= slow_cutoff
            ]

        slow_slope: float | None = None
        daily_drift: float | None = None
        if len(self._slow_resting_samples) >= DRIFT_SLOW_MIN_SAMPLES:
            slow_span_s = self._slow_resting_samples[-1][0] - self._slow_resting_samples[0][0]
            if slow_span_s >= DRIFT_SLOW_MIN_SPAN_S:
                raw_slow = _compute_ols_slope_v_per_h(self._slow_resting_samples)
                net_slow_drop = round(
                    self._slow_resting_samples[-1][1] - self._slow_resting_samples[0][1], 3
                )
                if (
                    raw_slow is not None
                    and raw_slow <= DRIFT_SLOW_MAX_SLOPE_V_PER_H
                    and net_slow_drop <= DRIFT_SLOW_MIN_DROP_V
                ):
                    slow_slope = round(raw_slow, 5)
                    daily_drift = round(raw_slow * 24.0, 3)

        self.slow_slope_v_per_h = slow_slope
        self.daily_drift_v = daily_drift

        # 4. Estimate hours to Yellow (charge_th) and Purple (damage_th)
        eta_slope: float | None = None
        if active_discharging and fast_slope is not None and fast_slope < 0:
            eta_slope = fast_slope
        elif slow_slope is not None and slow_slope < 0:
            eta_slope = slow_slope

        eta_to_charge: float | None = None
        eta_to_damage: float | None = None
        if eta_slope is not None and abs(eta_slope) > 1e-6:
            if v25 > charge_th:
                eta_to_charge = round((v25 - charge_th) / abs(eta_slope), 1)
            if v25 > damage_th:
                eta_to_damage = round((v25 - damage_th) / abs(eta_slope), 1)

        self.estimated_hours_to_charge = eta_to_charge
        self.estimated_hours_to_damage = eta_to_damage

        # 5. 4-level traffic-light evaluation with +0.05 V recovery hysteresis
        rank_by_adv = {
            ADVISORY_OK: 0,
            ADVISORY_CHARGE_RECOMMENDED: 1,
            ADVISORY_CHARGE_ASAP: 2,
            ADVISORY_DAMAGE_RISK: 3,
        }
        adv_by_rank = {v: k for k, v in rank_by_adv.items()}
        prev_rank = rank_by_adv.get(self.current_advisory, 0)

        rank = 0
        reasons: list[str] = []

        if v25 < damage_th or (prev_rank >= 3 and v25 < damage_th + ADVISORY_HYSTERESIS_V):
            rank = 3
            reasons.append("critical_resting_voltage")
        elif v25 < asap_th or (prev_rank >= 2 and v25 < asap_th + ADVISORY_HYSTERESIS_V):
            rank = 2
            reasons.append("very_low_resting_voltage")
        elif v25 < charge_th or (prev_rank >= 1 and v25 < charge_th + ADVISORY_HYSTERESIS_V):
            rank = 1
            reasons.append("low_resting_voltage")

        # 6. Proactive ETA pre-warning (12h Red on active discharge, 24h Yellow on fast or slow drift)
        if active_discharging:
            if eta_to_damage is not None and eta_to_damage <= ADVISORY_PROACTIVE_RED_ETA_H:
                if rank < 2:
                    rank = 2
                    reasons.append("active_discharge_eta_under_12h")
            elif eta_to_charge is not None and eta_to_charge <= ADVISORY_PROACTIVE_YELLOW_ETA_H:
                if rank < 1:
                    rank = 1
                    reasons.append("active_discharge_eta_under_24h")
        elif slow_slope is not None and eta_to_charge is not None and eta_to_charge <= ADVISORY_PROACTIVE_YELLOW_ETA_H:
            if rank < 1:
                rank = 1
                reasons.append("projected_charge_within_24h")

        # 7. Persistent time-in-state escalation (48 h Yellow -> Red, 24 h Red -> Purple)
        if rank >= 1:
            if self.yellow_since is None:
                self.yellow_since = now
            yellow_hours = (now - self.yellow_since).total_seconds() / 3600.0
            if yellow_hours >= ADVISORY_YELLOW_TO_RED_HOURS and rank < 2:
                rank = 2
                reasons.append("prolonged_low_charge_48h")
        else:
            self.yellow_since = None
            self.red_since = None

        if rank >= 2:
            if self.red_since is None:
                self.red_since = now
            red_hours = (now - self.red_since).total_seconds() / 3600.0
            if red_hours >= ADVISORY_RED_TO_PURPLE_HOURS and rank < 3:
                rank = 3
                reasons.append("prolonged_critical_low_24h")
        else:
            self.red_since = None

        if rank >= 3:
            reasons.append(
                "sulfation_damage_risk"
                if prof.get("sulfates", True)
                else "deep_discharge_damage_risk"
            )

        self.current_advisory = adv_by_rank[rank]
        self.current_advisory_reasons = reasons

    def compute_battery_advisory(self) -> tuple[str, list[str]]:
        """Return the 4-level traffic-light charge/damage advisory and reason tags."""
        if not self.scanner_online or self.last_valid_telemetry is None:
            return ADVISORY_UNKNOWN, []
        if self.current_advisory == ADVISORY_UNKNOWN:
            self._update_voltage_analytics(self.last_poll_success or dt_util.utcnow())
        return self.current_advisory, list(self.current_advisory_reasons)

    def compute_cranking_status(self) -> str:
        """Evaluate engine cranking health separately from the charge traffic light.

        Returns `degraded` when cranking is weak despite a well-charged battery (high internal
        resistance / degraded CCA), `low` when weak on a discharged/uncertain battery, or `normal`.
        """
        c = self.last_cranking
        if c is None:
            return "unknown"
        weak_crank = (c.status == "low") or (c.cranking_voltage < 9.6)
        if not weak_crank:
            return "normal"

        prof = self._get_profile()
        charge_th = float(prof["charge"])
        well_charged_at_crank = (
            (c.resting_soc is not None and c.resting_soc >= 90)
            or (c.pre_crank_voltage is not None and c.pre_crank_voltage >= charge_th + 0.15)
        )
        if well_charged_at_crank:
            return "degraded"
        return "low"

    def compute_battery_state(self) -> str:
        """Compute normalized battery operating state using real dV/dt for `discharging`."""
        if not self.is_in_box:
            return "away"
        if self.last_valid_telemetry is None:
            return "unknown"

        t = self.last_valid_telemetry
        prof = self._get_profile()
        if t.charging_flag == 0x02 or t.voltage >= float(prof["charging"]):
            return "charging"
        if self.is_active_discharging:
            return "discharging"
        v25 = self.get_compensated_voltage()
        if v25 is not None and v25 < float(prof["asap"]):
            return "low"
        return "resting"

    def get_poll_status(self) -> dict[str, Any]:
        """Return live polling phase and next scheduled poll timestamp for UI countdown."""
        scan_interval_s = (
            int(self.update_interval.total_seconds())
            if self.update_interval
            else DEFAULT_SCAN_INTERVAL
        )
        if not self.scanner_online or not self.is_in_box:
            phase = "paused"
            next_at = None
        elif self._active_poll_phase in ("queued", "polling"):
            phase = self._active_poll_phase
            next_at = None
        else:
            phase = "countdown"
            next_dt = self.next_poll_at
            if next_dt is None and self.last_poll_success is not None and self.update_interval:
                next_dt = dt_util.as_utc(self.last_poll_success) + self.update_interval
            next_at = dt_util.as_utc(next_dt).isoformat() if next_dt is not None else None
        return {
            "scan_interval_s": scan_interval_s,
            "poll_phase": phase,
            "next_poll_at": next_at,
        }

    @property
    def is_live_session_active(self) -> bool:
        """Return True while a dedicated Live NOW GATT session is running."""
        return (
            self._live_session_task is not None
            and not self._live_session_task.done()
        )

    def get_live_session_status(self) -> dict[str, Any]:
        """Return current Live NOW session status, latest reading, and recent ring samples."""
        latest = self._live_session_latest
        return {
            "active": self.is_live_session_active,
            "started_at": (
                dt_util.as_utc(self._live_session_started_at).isoformat()
                if self._live_session_started_at
                else None
            ),
            "ends_at": (
                dt_util.as_utc(self._live_session_ends_at).isoformat()
                if self._live_session_ends_at
                else None
            ),
            "samples_count": self._live_session_samples,
            "csv_filename": (
                self._live_session_csv_path.name
                if self._live_session_csv_path is not None
                else None
            ),
            "error": self._live_session_error,
            "latest": (
                {
                    "voltage": latest.voltage,
                    "soc": latest.soc,
                    "temperature": latest.temperature,
                    "charging_flag": latest.charging_flag,
                }
                if latest is not None
                else None
            ),
            "recent_samples": list(self._live_session_ring[-1800:]),
        }

    async def async_start_live_session(self, duration_minutes: int) -> dict[str, Any]:
        """Start a time-bounded dedicated GATT Live NOW session logging to CSV."""
        if self.is_live_session_active:
            return {"ok": True, **self.get_live_session_status()}

        self.scanner_online = self._check_scanner_online()
        if not self.scanner_online:
            return {"ok": False, "error": "proxy_offline"}
        if not self.is_in_box:
            return {"ok": False, "error": "away"}

        ble_device = bluetooth.async_ble_device_from_address(
            self.hass, self.mac, connectable=True
        )
        if ble_device is None:
            return {"ok": False, "error": "not_reachable"}

        dur_min = max(1, min(1440, int(duration_minutes)))
        now = dt_util.utcnow()
        ts_slug = now.strftime("%Y%m%dT%H%M%SZ")
        csv_path = Path(
            self.hass.config.path(LIVE_CSV_DIR, f"{self._mac_slug}_{ts_slug}.csv")
        )

        stop_event = asyncio.Event()
        self._live_session_stop_event = stop_event
        self._live_session_started_at = now
        self._live_session_ends_at = now + timedelta(minutes=dur_min)
        self._live_session_end_mono = time.monotonic() + dur_min * 60.0
        self._live_session_samples = 0
        self._live_session_csv_path = csv_path
        self._live_session_error = None
        self._live_session_ring = []
        self._live_session_latest = None

        csv_header = "timestamp_utc,voltage,voltage_25c,soc,temperature,charging_flag,device_flag"
        prof = self._get_profile()
        temp_comp = bool(prof.get("temp_comp", True))

        async def _live_runner() -> None:
            csv_buffer: list[str] = []

            async def _flush_csv() -> None:
                if not csv_buffer:
                    return
                batch = list(csv_buffer)
                csv_buffer.clear()
                try:
                    await self.hass.async_add_executor_job(
                        _append_csv_lines, csv_path, csv_header, batch
                    )
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("%s: live CSV write failed: %s", self.log_label, err)

            def _resolve_live_dev() -> Any:
                return (
                    bluetooth.async_ble_device_from_address(
                        self.hass, self.mac, connectable=True
                    )
                    or ble_device
                )

            async def _on_live_sample(tel: BM6Telemetry) -> None:
                sample_dt = dt_util.utcnow()
                v25 = (
                    round(
                        tel.voltage - OCV_TEMP_COEFF_V_PER_C * (tel.temperature - 25.0),
                        2,
                    )
                    if temp_comp
                    else tel.voltage
                )
                self._live_session_latest = tel
                self._live_session_samples += 1
                self._live_session_ring.append(
                    {
                        "t": int(sample_dt.timestamp() * 1000),
                        "v": tel.voltage,
                        "temp": tel.temperature,
                        "soc": tel.soc,
                    }
                )
                if len(self._live_session_ring) > 1800:
                    self._live_session_ring = self._live_session_ring[-1800:]
                csv_buffer.append(
                    f"{sample_dt.isoformat()},{tel.voltage:.2f},{v25:.2f},"
                    f"{tel.soc},{tel.temperature},{tel.charging_flag},{tel.device_flag}"
                )
                if len(csv_buffer) >= 5:
                    await _flush_csv()

            try:
                _LOGGER.info(
                    "%s: starting Live NOW session (%d min -> %s)",
                    self.log_label,
                    dur_min,
                    csv_path.name,
                )
                while not stop_event.is_set() and time.monotonic() < self._live_session_end_mono:
                    remaining_s = max(1.0, self._live_session_end_mono - time.monotonic())
                    dev = _resolve_live_dev()
                    try:
                        await async_run_live_session(
                            dev,
                            stop_event=stop_event,
                            duration_s=remaining_s,
                            on_sample=_on_live_sample,
                            sample_interval_s=LIVE_SESSION_SAMPLE_INTERVAL_S,
                            device_label=self.log_label,
                            ble_device_callback=_resolve_live_dev,
                            end_mono_getter=lambda: self._live_session_end_mono,
                        )
                    except Exception as err:  # noqa: BLE001
                        self._live_session_error = str(err)
                        _LOGGER.warning(
                            "%s: Live NOW session interrupted (%s), retrying in 2s",
                            self.log_label,
                            err,
                        )
                        try:
                            await asyncio.wait_for(stop_event.wait(), timeout=2.0)
                        except (asyncio.TimeoutError, TimeoutError):
                            pass
            finally:
                await _flush_csv()
                _LOGGER.info(
                    "%s: Live NOW session ended (%d samples logged)",
                    self.log_label,
                    self._live_session_samples,
                )

        self._live_session_task = self.hass.async_create_task(_live_runner())
        return {"ok": True, **self.get_live_session_status()}

    async def async_extend_live_session(self, add_minutes: int) -> dict[str, Any]:
        """Extend an active Live NOW session without dropping the BLE connection."""
        if not self.is_live_session_active or self._live_session_ends_at is None:
            return {"ok": False, "error": "not_active"}
        add_m = max(1, min(720, int(add_minutes)))
        now = dt_util.utcnow()
        max_ends = now + timedelta(hours=24)
        new_ends = min(max_ends, self._live_session_ends_at + timedelta(minutes=add_m))
        added_s = max(0.0, (new_ends - self._live_session_ends_at).total_seconds())
        self._live_session_ends_at = new_ends
        self._live_session_end_mono += added_s
        _LOGGER.info(
            "%s: extended Live NOW session by %d min (until %s)",
            self.log_label,
            add_m,
            new_ends.isoformat(),
        )
        return {"ok": True, **self.get_live_session_status()}

    async def async_stop_live_session(self) -> dict[str, Any]:
        """Stop any active Live NOW session cleanly and flush its CSV."""
        if self._live_session_stop_event is not None:
            self._live_session_stop_event.set()
        if self._live_session_task is not None and not self._live_session_task.done():
            try:
                await asyncio.wait_for(self._live_session_task, timeout=8.0)
            except (asyncio.TimeoutError, TimeoutError):
                self._live_session_task.cancel()
        return {"ok": True, **self.get_live_session_status()}

    async def async_get_live_csv(self) -> dict[str, Any]:
        """Read the latest Live NOW CSV file for UI download."""
        path = self._live_session_csv_path
        if path is None or not path.exists():
            return {"ok": False, "error": "no_csv"}
        try:
            text = await self.hass.async_add_executor_job(path.read_text, "utf-8")
            return {"ok": True, "filename": path.name, "csv_text": text}
        except Exception as err:  # noqa: BLE001
            return {"ok": False, "error": str(err)}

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
        if self._live_session_stop_event is not None:
            self._live_session_stop_event.set()
        if self._live_session_task is not None and not self._live_session_task.done():
            self._live_session_task.cancel()
        if (
            self._active_manual_sync_task is not None
            and not self._active_manual_sync_task.done()
        ):
            self._active_manual_sync_task.cancel()
