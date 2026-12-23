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


async def _serialize_vehicle(
    hass: HomeAssistant, coordinator: BM6ProCoordinator
) -> dict[str, Any]:
    """Build complete dashboard payload for a single BM6 vehicle."""
    await coordinator._async_load_storage()  # noqa: SLF001

    prof = coordinator._get_profile()  # noqa: SLF001
    t = coordinator.last_valid_telemetry
    advisory, reasons = coordinator.compute_battery_advisory()
    c = coordinator.last_cranking

    latest_cranking: dict[str, Any] | None = None
    if c is not None:
        latest_cranking = c.to_storage_dict()
        latest_cranking["computed_status"] = coordinator.compute_cranking_status()

    recent_archive = list(reversed(coordinator.cranking_archive[-MAX_PANEL_CRANKING_ARCHIVE:]))

    return {
        "entry_id": coordinator.entry.entry_id,
        "device_id": _resolve_device_id(hass, coordinator.mac),
        "mac": coordinator.mac,
        "vehicle_name": coordinator.vehicle_name,
        "battery_type": coordinator.battery_type,
        "soc_mode": coordinator.soc_mode,
        "entities": _resolve_vehicle_entities(hass, coordinator),
        "thresholds": {
            "v0": float(prof["v0"]),
            "damage": float(prof["damage"]),
            "asap": float(prof["asap"]),
            "charge": float(prof["charge"]),
            "v100": float(prof["v100"]),
            "charging": float(prof["charging"]),
            "sulfates": bool(prof.get("sulfates", True)),
        },
        "live": {
            "voltage": t.voltage if t else None,
            "voltage_25c": coordinator.get_compensated_voltage(),
            "soc": coordinator.get_effective_soc(),
            "temperature": t.temperature if t else None,
            "charging_flag": t.charging_flag if t else None,
            "state": coordinator.compute_battery_state(),
            "in_box": coordinator.is_in_box,
            "scanner_online": coordinator.scanner_online,
            "rssi": coordinator.rssi,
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
    version = str(hass.data.get(DOMAIN, {}).get("_version", "0.7.0"))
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
    """Return Recorder/LTS voltage trend series (mean/min/max) for a vehicle and time window."""
    mac = str(msg["mac"]).strip().upper()
    range_key = str(msg.get("range", "24h"))
    delta, primary_period, fallback_period = RANGE_CONFIG[range_key]

    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return

    ent_reg = er.async_get(hass)
    voltage_eid = ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_voltage")
    if not voltage_eid:
        connection.send_result(msg["id"], {"mac": mac, "range": range_key, "points": []})
        return

    end_time = dt_util.utcnow()
    start_time = end_time - delta

    points: list[dict[str, Any]] = []
    period_used = primary_period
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
