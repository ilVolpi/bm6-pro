"""Custom Sidebar Panel and WebSocket API for BM6 Pro Battery Monitor."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend as ha_frontend, panel_custom, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.recorder import get_instance as get_recorder_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .const import (
    ADVISORY_COLORS,
    ADVISORY_UNKNOWN,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    PANEL_ICON,
    PANEL_TITLE,
    PANEL_URL_PATH,
    STATIC_URL_PATH,
)
from .coordinator import BM6ProCoordinator

_LOGGER = logging.getLogger(__name__)

FRONTEND_DIR = Path(__file__).parent / "frontend"
MAX_PANEL_CRANKING_ARCHIVE = 30

RANGE_CONFIG: dict[str, tuple[timedelta, str, str]] = {
    "24h": (timedelta(hours=24), "5minute", "hour"),
    "7d": (timedelta(days=7), "hour", "hour"),
    "30d": (timedelta(days=30), "hour", "hour"),
}


def _get_coordinators(hass: HomeAssistant) -> list[BM6ProCoordinator]:
    """Return all active BM6ProCoordinator instances sorted by vehicle name."""
    domain_data = hass.data.get(DOMAIN, {})
    coords = [
        item for item in domain_data.values() if isinstance(item, BM6ProCoordinator)
    ]
    coords.sort(key=lambda c: c.vehicle_name.lower())
    return coords


def _resolve_vehicle_entities(
    hass: HomeAssistant, coordinator: BM6ProCoordinator
) -> dict[str, str | None]:
    """Resolve current entity_ids for a vehicle via EntityRegistry (resilient to user renames)."""
    ent_reg = er.async_get(hass)
    mac = coordinator.mac
    return {
        "voltage": ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_voltage"),
        "voltage_25c": ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_voltage_25c"),
        "soc": ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_soc"),
        "temperature": ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_temperature"),
        "state": ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_state"),
        "battery_advisory": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{mac}_battery_advisory"
        ),
        "cranking_voltage": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{mac}_cranking_voltage"
        ),
        "cranking_duration": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{mac}_cranking_duration"
        ),
        "cranking_status": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{mac}_cranking_status"
        ),
        "cranking_timestamp": ent_reg.async_get_entity_id(
            "sensor", DOMAIN, f"{mac}_cranking_timestamp"
        ),
        "rssi": ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_rssi"),
        "in_box": ent_reg.async_get_entity_id("binary_sensor", DOMAIN, f"{mac}_in_box"),
        "sync_now": ent_reg.async_get_entity_id("button", DOMAIN, f"{mac}_sync_now"),
    }


def _resolve_device_id(hass: HomeAssistant, mac: str) -> str | None:
    """Resolve Home Assistant DeviceRegistry ID for deep linking to Device Info."""
    dev_reg = dr.async_get(hass)
    dev = dev_reg.async_get_device(identifiers={(DOMAIN, mac)})
    return dev.id if dev is not None else None


def _read_state_float(hass: HomeAssistant, entity_id: str | None) -> tuple[float | None, datetime | None]:
    """Read numeric state and last_updated from HA state machine as bootstrap fallback."""
    if not entity_id or not hasattr(hass, "states"):
        return None, None
    st = hass.states.get(entity_id)
    if st is None or st.state in (None, "", "unknown", "unavailable"):
        return None, None
    try:
        return float(st.state), getattr(st, "last_updated", None)
    except (TypeError, ValueError):
        return None, None


def _compute_freshness(
    coordinator: BM6ProCoordinator,
    voltage: float | None,
    data_ts: datetime | None,
    now: datetime,
) -> tuple[bool, str | None, int | None]:
    """Return (is_live, stale_reason, data_age_s) consistently for dashboard and history."""
    scan_interval_s = (
        int(coordinator.update_interval.total_seconds())
        if coordinator.update_interval
        else DEFAULT_SCAN_INTERVAL
    )
    stale_after_s = max(scan_interval_s * 2 + 60, 720)
    data_age_s: int | None = None
    if data_ts is not None:
        data_age_s = max(0, int((now - dt_util.as_utc(data_ts)).total_seconds()))

    if voltage is None:
        return False, "no_data", data_age_s
    if not coordinator.scanner_online:
        return False, "proxy_offline", data_age_s
    if not coordinator.is_in_box:
        return False, "away", data_age_s
    if coordinator.consecutive_errors > 0:
        return False, "read_error", data_age_s
    if data_age_s is None or data_age_s > stale_after_s:
        return False, "outdated", data_age_s
    return True, None, data_age_s


def _normalize_cranking_entry(entry: dict[str, Any], charge_th: float) -> dict[str, Any]:
    """Ensure legacy archived cranking dicts expose pre_crank_voltage, voltage_drop & computed_status."""
    item = dict(entry)
    samples = item.get("samples")
    if not isinstance(samples, list):
        samples = []

    pre_v = item.get("pre_crank_voltage")
    if pre_v is None and samples:
        try:
            pre_v = round(float(samples[0]), 2)
            item["pre_crank_voltage"] = pre_v
        except (TypeError, ValueError):
            pre_v = None

    crank_v = item.get("cranking_voltage")
    if item.get("voltage_drop") is None and pre_v is not None and crank_v is not None:
        try:
            item["voltage_drop"] = round(float(pre_v) - float(crank_v), 2)
        except (TypeError, ValueError):
            pass

    if not item.get("computed_status"):
        raw_status = str(item.get("status", "unknown"))
        try:
            weak = (raw_status == "low") or (crank_v is not None and float(crank_v) < 9.6)
        except (TypeError, ValueError):
            weak = raw_status == "low"
        if not weak:
            item["computed_status"] = "normal" if raw_status != "unknown" else "unknown"
        else:
            rest_soc = item.get("resting_soc")
            well_charged = (
                (rest_soc is not None and int(rest_soc) >= 90)
                or (pre_v is not None and float(pre_v) >= charge_th + 0.15)
            )
            item["computed_status"] = "degraded" if well_charged else "low"

    return item


async def _serialize_vehicle(
    hass: HomeAssistant, coordinator: BM6ProCoordinator
) -> dict[str, Any]:
    """Build complete dashboard payload for a single BM6 vehicle including freshness status."""
    await coordinator._async_load_storage()  # noqa: SLF001

    now = dt_util.utcnow()
    prof = coordinator._get_profile()  # noqa: SLF001
    charge_th = float(prof["charge"])
    entities = _resolve_vehicle_entities(hass, coordinator)

    t = coordinator.last_valid_telemetry
    voltage = t.voltage if t else None
    voltage_25c = coordinator.get_compensated_voltage()
    soc = coordinator.get_effective_soc()
    temperature = t.temperature if t else None
    charging_flag = t.charging_flag if t else None
    data_ts: datetime | None = coordinator.last_poll_success

    # One-time bootstrap fallback from restored HA entity states (e.g. first boot after upgrade while Away)
    if voltage is None:
        v_fb, v_ts = _read_state_float(hass, entities.get("voltage"))
        if v_fb is not None:
            voltage = round(v_fb, 2)
            v25_fb, _ = _read_state_float(hass, entities.get("voltage_25c"))
            if v25_fb is not None:
                voltage_25c = round(v25_fb, 2)
            soc_fb, _ = _read_state_float(hass, entities.get("soc"))
            if soc_fb is not None:
                soc = int(round(soc_fb))
            temp_fb, _ = _read_state_float(hass, entities.get("temperature"))
            if temp_fb is not None:
                temperature = int(round(temp_fb))
            if data_ts is None:
                data_ts = coordinator.last_seen or v_ts

    advisory, reasons = coordinator.compute_battery_advisory()
    # Keep last known cached advisory visible (marked stale) when proxy is offline or after restart while Away
    if advisory == ADVISORY_UNKNOWN:
        if coordinator.current_advisory != ADVISORY_UNKNOWN:
            advisory = coordinator.current_advisory
            reasons = list(coordinator.current_advisory_reasons)
        elif entities.get("battery_advisory") and hasattr(hass, "states"):
            adv_st = hass.states.get(entities["battery_advisory"])
            if adv_st and adv_st.state in ADVISORY_COLORS and adv_st.state != ADVISORY_UNKNOWN:
                advisory = adv_st.state

    is_live, stale_reason, data_age_s = _compute_freshness(
        coordinator, voltage, data_ts, now
    )

    c = coordinator.last_cranking
    latest_cranking: dict[str, Any] | None = None
    if c is not None:
        latest_cranking = _normalize_cranking_entry(c.to_storage_dict(), charge_th)
        latest_cranking["computed_status"] = coordinator.compute_cranking_status()

    recent_archive = [
        _normalize_cranking_entry(ev, charge_th)
        for ev in reversed(coordinator.cranking_archive[-MAX_PANEL_CRANKING_ARCHIVE:])
    ]

    return {
        "entry_id": coordinator.entry.entry_id,
        "device_id": _resolve_device_id(hass, coordinator.mac),
        "mac": coordinator.mac,
        "vehicle_name": coordinator.vehicle_name,
        "battery_type": coordinator.battery_type,
        "soc_mode": coordinator.soc_mode,
        "entities": entities,
        "thresholds": {
            "v0": float(prof["v0"]),
            "damage": float(prof["damage"]),
            "asap": float(prof["asap"]),
            "charge": charge_th,
            "v100": float(prof["v100"]),
            "charging": float(prof["charging"]),
            "sulfates": bool(prof.get("sulfates", True)),
        },
        "live": {
            "voltage": voltage,
            "voltage_25c": voltage_25c,
            "soc": soc,
            "temperature": temperature,
            "charging_flag": charging_flag,
            "state": coordinator.compute_battery_state(),
            "in_box": coordinator.is_in_box,
            "scanner_online": coordinator.scanner_online,
            "rssi": coordinator.rssi,
            "is_live": is_live,
            "stale_reason": stale_reason,
            "data_timestamp": dt_util.as_utc(data_ts).isoformat() if data_ts else None,
            "data_age_s": data_age_s,
            "last_seen": (
                coordinator.last_seen.isoformat() if coordinator.last_seen else None
            ),
            "last_poll_success": (
                coordinator.last_poll_success.isoformat()
                if coordinator.last_poll_success
                else None
            ),
            "consecutive_errors": coordinator.consecutive_errors,
        },
        "advisory": {
            "state": advisory,
            "level_color": ADVISORY_COLORS.get(advisory, "unknown"),
            "reasons": reasons,
            "yellow_since": (
                coordinator.yellow_since.isoformat() if coordinator.yellow_since else None
            ),
            "red_since": (
                coordinator.red_since.isoformat() if coordinator.red_since else None
            ),
            "fast_slope_v_per_h": coordinator.fast_slope_v_per_h,
            "daily_drift_v": coordinator.daily_drift_v,
            "estimated_hours_to_charge": coordinator.estimated_hours_to_charge,
            "estimated_hours_to_damage": coordinator.estimated_hours_to_damage,
            "post_charge_lockout": coordinator.post_charge_lockout,
        },
        "cranking": {
            "latest": latest_cranking,
            "archive_count": len(coordinator.cranking_archive),
            "recent_archive": recent_archive,
        },
    }


def _stat_start_ms(raw_start: Any) -> int | None:
    """Normalize Recorder statistics row start value into epoch milliseconds."""
    if isinstance(raw_start, (int, float)):
        return int(raw_start) if raw_start > 1e12 else int(raw_start * 1000)
    if isinstance(raw_start, datetime):
        return int(dt_util.as_utc(raw_start).timestamp() * 1000)
    return None


@websocket_api.websocket_command({vol.Required("type"): "bm6_pro/dashboard"})
@websocket_api.async_response
async def ws_bm6_dashboard(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return structured live, advisory, threshold, and cranking data for all BM6 vehicles."""
    coords = _get_coordinators(hass)
    vehicles = [await _serialize_vehicle(hass, c) for c in coords]
    version = str(hass.data.get(DOMAIN, {}).get("_version", "0.7.3"))
    connection.send_result(
        msg["id"],
        {
            "version": version,
            "vehicles": vehicles,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/history",
        vol.Required("mac"): str,
        vol.Optional("range", default="24h"): vol.In(["24h", "7d", "30d"]),
    }
)
@websocket_api.async_response
async def ws_bm6_history(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return Recorder/LTS voltage trend series trimmed at real data_timestamp when stale/away."""
    mac = str(msg["mac"]).strip().upper()
    range_key = str(msg.get("range", "24h"))
    delta, primary_period, fallback_period = RANGE_CONFIG[range_key]

    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return

    await coord._async_load_storage()  # noqa: SLF001

    end_time = dt_util.utcnow()
    start_time = end_time - delta
    window_start_ms = int(start_time.timestamp() * 1000)
    window_end_ms = int(end_time.timestamp() * 1000)

    ent_reg = er.async_get(hass)
    voltage_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_voltage")

    live_v = coord.last_valid_telemetry.voltage if coord.last_valid_telemetry else None
    data_ts = coord.last_poll_success
    if live_v is None and voltage_eid:
        live_v, v_ts = _read_state_float(hass, voltage_eid)
        if data_ts is None:
            data_ts = coord.last_seen or v_ts

    is_live, stale_reason, _ = _compute_freshness(coord, live_v, data_ts, end_time)
    # When offline_mode=hold_last keeps the sensor available while Away/Proxy Offline,
    # HA Recorder writes flat synthetic statistics past data_ts. Trim them at data_ts
    # so the chart ends honestly at the last real BLE reading and leaves a visible gap.
    cutoff_ms: int | None = None
    if not is_live and data_ts is not None:
        cutoff_ms = int(dt_util.as_utc(data_ts).timestamp() * 1000)

    active_gaps: list[dict[str, Any]] = []
    for raw_g in coord.unfilled_gaps:
        try:
            gs = dt_util.as_utc(datetime.fromisoformat(str(raw_g["start"])))
            ge = dt_util.as_utc(datetime.fromisoformat(str(raw_g["end"])))
        except (KeyError, TypeError, ValueError):
            continue
        gs_ms = int(gs.timestamp() * 1000)
        ge_ms = int(ge.timestamp() * 1000)
        if ge_ms <= window_start_ms or gs_ms >= window_end_ms:
            continue
        active_gaps.append(
            {
                "start_ms": max(gs_ms, window_start_ms),
                "end_ms": min(ge_ms, window_end_ms),
                "raw_start_ms": gs_ms,
                "raw_end_ms": ge_ms,
                "reason": str(raw_g.get("reason", "unknown")),
            }
        )

    period_used = primary_period
    period_ms = 300_000 if period_used == "5minute" else 3_600_000

    if not voltage_eid:
        connection.send_result(
            msg["id"],
            {
                "mac": mac,
                "range": range_key,
                "period": period_used,
                "period_ms": period_ms,
                "window_start_ms": window_start_ms,
                "window_end_ms": window_end_ms,
                "cutoff_ms": cutoff_ms,
                "is_live": is_live,
                "stale_reason": stale_reason,
                "gaps": [
                    {"start_ms": g["start_ms"], "end_ms": g["end_ms"], "reason": g["reason"]}
                    for g in active_gaps
                ],
                "points": [],
            },
        )
        return

    points: list[dict[str, Any]] = []
    try:
        recorder = get_recorder_instance(hass)
        raw = await recorder.async_add_executor_job(
            statistics_during_period,
            hass,
            start_time,
            end_time,
            {voltage_eid},
            primary_period,
            None,
            {"mean", "min", "max"},
        )
        rows = (raw or {}).get(voltage_eid, [])
        if not rows and fallback_period != primary_period:
            period_used = fallback_period
            period_ms = 300_000 if period_used == "5minute" else 3_600_000
            raw = await recorder.async_add_executor_job(
                statistics_during_period,
                hass,
                start_time,
                end_time,
                {voltage_eid},
                fallback_period,
                None,
                {"mean", "min", "max"},
            )
            rows = (raw or {}).get(voltage_eid, [])

        for row in rows:
            t_ms = _stat_start_ms(row.get("start"))
            mean_v = row.get("mean")
            if t_ms is None or mean_v is None:
                continue
            if cutoff_ms is not None and t_ms > cutoff_ms:
                continue
            # Filter synthetic flat hold_last buckets strictly contained inside any unfilled gap
            if active_gaps and any(
                t_ms >= g["raw_start_ms"] and (t_ms + period_ms) <= g["raw_end_ms"]
                for g in active_gaps
            ):
                continue
            min_v = row.get("min", mean_v)
            max_v = row.get("max", mean_v)
            points.append(
                {
                    "t": t_ms,
                    "mean": round(float(mean_v), 3),
                    "min": round(float(min_v), 3),
                    "max": round(float(max_v), 3),
                }
            )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("%s: recorder history query error: %s", coord.log_label, err)

    connection.send_result(
        msg["id"],
        {
            "mac": mac,
            "range": range_key,
            "period": period_used,
            "period_ms": period_ms,
            "window_start_ms": window_start_ms,
            "window_end_ms": window_end_ms,
            "cutoff_ms": cutoff_ms,
            "is_live": is_live,
            "stale_reason": stale_reason,
            "gaps": [
                {"start_ms": g["start_ms"], "end_ms": g["end_ms"], "reason": g["reason"]}
                for g in active_gaps
            ],
            "points": points,
        },
    )


async def async_register_frontend(hass: HomeAssistant, version: str) -> None:
    """Register static assets, WebSocket commands, and the BM6 Pro sidebar panel."""
    domain_data = hass.data.setdefault(DOMAIN, {})

    if not domain_data.get("_ws_registered"):
        websocket_api.async_register_command(hass, ws_bm6_dashboard)
        websocket_api.async_register_command(hass, ws_bm6_history)
        domain_data["_ws_registered"] = True

    if not domain_data.get("_static_registered") and FRONTEND_DIR.is_dir():
        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    STATIC_URL_PATH,
                    str(FRONTEND_DIR),
                    cache_headers=False,
                )
            ]
        )
        domain_data["_static_registered"] = True

    if not domain_data.get("_panel_registered"):
        await panel_custom.async_register_panel(
            hass,
            webcomponent_name="bm6-pro-panel",
            frontend_url_path=PANEL_URL_PATH,
            sidebar_title=PANEL_TITLE,
            sidebar_icon=PANEL_ICON,
            module_url=f"{STATIC_URL_PATH}/bm6-pro-panel.js?v={version}",
            embed_iframe=False,
            require_admin=False,
        )
        domain_data["_panel_registered"] = True
        _LOGGER.debug("Registered BM6 Pro sidebar panel at /%s", PANEL_URL_PATH)


def async_unregister_frontend(hass: HomeAssistant) -> None:
    """Remove the BM6 Pro sidebar panel when the last vehicle entry is unloaded."""
    domain_data = hass.data.get(DOMAIN, {})
    if domain_data.pop("_panel_registered", False):
        try:
            ha_frontend.async_remove_panel(hass, PANEL_URL_PATH)
            _LOGGER.debug("Removed BM6 Pro sidebar panel")
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("Panel removal skipped: %s", err)
