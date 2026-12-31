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
from homeassistant.components.recorder.history import get_significant_states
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

PRESET_DELTAS: dict[str, timedelta] = {
    "1h": timedelta(hours=1),
    "2h": timedelta(hours=2),
    "6h": timedelta(hours=6),
    "12h": timedelta(hours=12),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}

PERIOD_MS_MAP: dict[str, int] = {
    "5minute": 300_000,
    "hour": 3_600_000,
    "day": 86_400_000,
    "week": 604_800_000,
}

ALL_HISTORY_START = datetime(2020, 1, 1, tzinfo=dt_util.UTC)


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


def _read_state_float(
    hass: HomeAssistant, entity_id: str | None
) -> tuple[float | None, datetime | None]:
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
    """Build complete dashboard payload for a single BM6 vehicle including freshness & poll status."""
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
        "poll": coordinator.get_poll_status(),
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
        "live_session": coordinator.get_live_session_status(),
    }


def _stat_start_ms(raw_start: Any) -> int | None:
    """Normalize Recorder statistics row start value into epoch milliseconds."""
    if isinstance(raw_start, (int, float)):
        return int(raw_start) if raw_start > 1e12 else int(raw_start * 1000)
    if isinstance(raw_start, datetime):
        return int(dt_util.as_utc(raw_start).timestamp() * 1000)
    return None


def _select_stat_periods(span_s: float) -> tuple[str, str]:
    """Select primary and fallback Recorder statistics periods for a given span in seconds."""
    if span_s <= 48 * 3600:
        return "5minute", "hour"
    if span_s <= 45 * 86400:
        return "hour", "hour"
    if span_s <= 730 * 86400:
        return "day", "hour"
    return "week", "day"


def _parse_iso_utc(raw: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string into an aware UTC datetime."""
    if not isinstance(raw, str) or not raw.strip():
        return None
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=dt_util.UTC)
    return dt_util.as_utc(parsed)


def _merge_gap_dicts(gaps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sort and merge overlapping gap dicts ({start_ms, end_ms, reason})."""
    valid = [g for g in gaps if g["end_ms"] > g["start_ms"]]
    if not valid:
        return []
    valid.sort(key=lambda g: g["start_ms"])
    merged: list[dict[str, Any]] = [dict(valid[0])]
    for g in valid[1:]:
        prev = merged[-1]
        if g["start_ms"] <= prev["end_ms"] + 60_000:
            if g["end_ms"] > prev["end_ms"]:
                prev["end_ms"] = g["end_ms"]
        else:
            merged.append(dict(g))
    return merged


def _query_raw_states_sync(
    hass: HomeAssistant,
    start_time: datetime,
    end_time: datetime,
    entity_id: str,
) -> list[Any]:
    """Run Recorder get_significant_states in executor with safe version fallback."""
    try:
        res = get_significant_states(
            hass,
            start_time,
            end_time,
            [entity_id],
            include_start_time_state=True,
            significant_changes_only=False,
            minimal_response=False,
            no_attributes=True,
        )
    except TypeError:
        res = get_significant_states(
            hass,
            start_time,
            end_time,
            [entity_id],
            include_start_time_state=True,
            significant_changes_only=False,
        )
    return list((res or {}).get(entity_id, []))


def _extract_raw_points_and_gaps(
    states: list[Any],
    window_start_ms: int,
    window_end_ms: int,
    cutoff_ms: int | None,
    active_gaps: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Convert raw HA State rows into (points, raw_gaps) handling steady-state & unavailable intervals."""
    effective_end_ms = (
        min(window_end_ms, cutoff_ms) if cutoff_ms is not None else window_end_ms
    )
    points: list[dict[str, Any]] = []
    raw_gaps: list[dict[str, Any]] = []
    prev_valid: tuple[int, float] | None = None
    gap_open_ms: int | None = None

    def _in_explicit_gap(ts_ms: int) -> bool:
        return any(
            g["raw_start_ms"] <= ts_ms <= g["raw_end_ms"] for g in active_gaps
        )

    for st in states:
        raw_val = getattr(st, "state", None)
        if raw_val is None and isinstance(st, dict):
            raw_val = st.get("state", st.get("s"))
        st_dt = getattr(st, "last_changed", None) or getattr(st, "last_updated", None)
        if st_dt is None and isinstance(st, dict):
            st_dt = st.get("last_changed", st.get("last_updated", st.get("lu")))
        st_ms = _stat_start_ms(st_dt)
        if st_ms is None:
            continue
        t_ms = max(window_start_ms, st_ms)
        if t_ms > effective_end_ms:
            break

        if raw_val in (None, "", "unknown", "unavailable"):
            if prev_valid is not None and t_ms > prev_valid[0] + 10_000 and gap_open_ms is None:
                hold_t = t_ms - 1_000
                if not _in_explicit_gap(hold_t):
                    points.append(
                        {
                            "t": hold_t,
                            "mean": prev_valid[1],
                            "min": prev_valid[1],
                            "max": prev_valid[1],
                        }
                    )
            if gap_open_ms is None:
                gap_open_ms = t_ms
            continue

        try:
            val = round(float(raw_val), 3)
        except (TypeError, ValueError):
            continue

        if _in_explicit_gap(t_ms):
            continue

        if gap_open_ms is not None:
            if t_ms - gap_open_ms >= 60_000:
                raw_gaps.append(
                    {
                        "start_ms": gap_open_ms,
                        "end_ms": t_ms,
                        "reason": "unavailable",
                    }
                )
            gap_open_ms = None

        if points and points[-1]["t"] == t_ms:
            points[-1] = {"t": t_ms, "mean": val, "min": val, "max": val}
        else:
            points.append({"t": t_ms, "mean": val, "min": val, "max": val})
        prev_valid = (t_ms, val)

    if gap_open_ms is not None:
        if effective_end_ms - gap_open_ms >= 60_000:
            raw_gaps.append(
                {
                    "start_ms": gap_open_ms,
                    "end_ms": effective_end_ms,
                    "reason": "unavailable",
                }
            )
    elif prev_valid is not None and effective_end_ms > prev_valid[0] + 10_000:
        if not _in_explicit_gap(effective_end_ms):
            points.append(
                {
                    "t": effective_end_ms,
                    "mean": prev_valid[1],
                    "min": prev_valid[1],
                    "max": prev_valid[1],
                }
            )

    return points, raw_gaps


def _fill_raw_gaps_with_flash(
    points: list[dict[str, Any]],
    raw_gaps: list[dict[str, Any]],
    flash_samples: list[tuple[int, float]],
    window_start_ms: int,
    window_end_ms: int,
    cutoff_ms: int | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Backfill raw 'unavailable' gaps AND >10m hold_last jumps in <=6h charts using cached 2-min flash."""
    if not flash_samples:
        return points, raw_gaps

    eff_end = min(window_end_ms, cutoff_ms) if cutoff_ms is not None else window_end_ms
    flash_pts = [
        (ts_s * 1000, v)
        for ts_s, v in flash_samples
        if window_start_ms <= ts_s * 1000 <= eff_end
    ]
    if not flash_pts:
        return points, raw_gaps

    added_pts: list[dict[str, Any]] = []
    remaining_gaps: list[dict[str, Any]] = []
    for g in raw_gaps:
        gs, ge = g["start_ms"], g["end_ms"]
        in_gap = [(t, v) for t, v in flash_pts if gs <= t <= ge]
        if not in_gap:
            remaining_gaps.append(g)
            continue
        for t, v in in_gap:
            added_pts.append({"t": t, "mean": v, "min": v, "max": v})
        # Preserve only uncovered sub-gaps >= 10 minutes
        if in_gap[0][0] - gs >= 600_000:
            remaining_gaps.append({"start_ms": gs, "end_ms": in_gap[0][0], "reason": g["reason"]})
        for i in range(1, len(in_gap)):
            if in_gap[i][0] - in_gap[i - 1][0] >= 600_000:
                remaining_gaps.append(
                    {"start_ms": in_gap[i - 1][0], "end_ms": in_gap[i][0], "reason": g["reason"]}
                )
        if ge - in_gap[-1][0] >= 600_000:
            remaining_gaps.append({"start_ms": in_gap[-1][0], "end_ms": ge, "reason": g["reason"]})

    # Also fill >10m silent spans between consecutive raw points (e.g. hold_last while Away)
    for i in range(1, len(points)):
        t_prev = points[i - 1]["t"]
        t_cur = points[i]["t"]
        if t_cur - t_prev > 600_000:
            for t, v in flash_pts:
                if t_prev < t < t_cur:
                    added_pts.append({"t": t, "mean": v, "min": v, "max": v})

    if not added_pts:
        return points, remaining_gaps

    by_t: dict[int, dict[str, Any]] = {p["t"]: p for p in points}
    for p in added_pts:
        by_t.setdefault(p["t"], p)
    merged_pts = sorted(by_t.values(), key=lambda p: p["t"])
    return merged_pts, remaining_gaps


def _merge_5min_with_flash(
    points: list[dict[str, Any]],
    flash_samples: list[tuple[int, float]],
    window_start_ms: int,
    window_end_ms: int,
    cutoff_ms: int | None,
    active_gaps: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Fill missing (or replace flat hold_last) 5-minute buckets in 12h/24h charts using 2-min flash."""
    if not flash_samples:
        return points
    eff_end = min(window_end_ms, cutoff_ms) if cutoff_ms is not None else window_end_ms
    buckets: dict[int, list[float]] = {}
    for ts_s, v in flash_samples:
        t_ms = ts_s * 1000
        if t_ms < window_start_ms or t_ms > eff_end:
            continue
        b_ms = (t_ms // 300_000) * 300_000
        if active_gaps and any(
            b_ms >= g["raw_start_ms"] and (b_ms + 300_000) <= g["raw_end_ms"]
            for g in active_gaps
        ):
            continue
        buckets.setdefault(b_ms, []).append(v)

    if not buckets:
        return points

    by_bucket: dict[int, dict[str, Any]] = {
        (p["t"] // 300_000) * 300_000: p for p in points
    }
    changed = False
    for b_ms, vals in buckets.items():
        existing = by_bucket.get(b_ms)
        flash_mean = round(sum(vals) / len(vals), 3)
        # Fill missing bucket, or replace synthetic flat hold_last bucket with real BM6 flash data
        if existing is None or (existing["min"] == existing["max"] and abs(existing["mean"] - flash_mean) >= 0.015):
            by_bucket[b_ms] = {
                "t": b_ms,
                "mean": flash_mean,
                "min": min(vals),
                "max": max(vals),
            }
            changed = True
    if changed:
        return sorted(by_bucket.values(), key=lambda p: p["t"])
    return points


@websocket_api.websocket_command({vol.Required("type"): "bm6_pro/dashboard"})
@websocket_api.async_response
async def ws_bm6_dashboard(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return structured live, advisory, threshold, poll countdown, and cranking data."""
    coords = _get_coordinators(hass)
    vehicles = [await _serialize_vehicle(hass, c) for c in coords]
    version = str(hass.data.get(DOMAIN, {}).get("_version", "0.9.0"))
    connection.send_result(
        msg["id"],
        {
            "version": version,
            "server_now": dt_util.utcnow().isoformat(),
            "vehicles": vehicles,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/history",
        vol.Required("mac"): str,
        vol.Optional("range", default="24h"): vol.In(
            ["1h", "2h", "6h", "12h", "24h", "7d", "30d", "all", "custom"]
        ),
        vol.Optional("start"): str,
        vol.Optional("end"): str,
    }
)
@websocket_api.async_response
async def ws_bm6_history(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return adaptive Recorder raw/LTS voltage trend series with honest gap filtering."""
    mac = str(msg["mac"]).strip().upper()
    range_key = str(msg.get("range", "24h"))

    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return

    await coord._async_load_storage()  # noqa: SLF001

    now = dt_util.utcnow()
    end_time = now
    if range_key == "custom":
        start_parsed = _parse_iso_utc(msg.get("start"))
        end_parsed = _parse_iso_utc(msg.get("end")) or now
        if start_parsed is None:
            connection.send_error(
                msg["id"], "invalid_range", "Custom range requires a valid ISO start timestamp"
            )
            return
        end_time = min(end_parsed, now)
        start_time = start_parsed
        if (end_time - start_time).total_seconds() < 60:
            connection.send_error(
                msg["id"], "invalid_range", "Custom range must span at least 1 minute"
            )
            return
    elif range_key == "all":
        start_time = ALL_HISTORY_START
    else:
        start_time = now - PRESET_DELTAS[range_key]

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

    is_live, stale_reason, _ = _compute_freshness(coord, live_v, data_ts, now)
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

    scan_interval_s = (
        int(coord.update_interval.total_seconds())
        if coord.update_interval
        else DEFAULT_SCAN_INTERVAL
    )
    span_s = max(60.0, (end_time - start_time).total_seconds())

    if not voltage_eid:
        primary_period, _ = _select_stat_periods(span_s)
        connection.send_result(
            msg["id"],
            {
                "mac": mac,
                "range": range_key,
                "period": primary_period,
                "period_ms": PERIOD_MS_MAP.get(primary_period, 3_600_000),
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
    extra_gaps: list[dict[str, Any]] = []
    period_used = "hour"
    period_ms = 3_600_000

    try:
        recorder = get_recorder_instance(hass)

        # Short windows (<= 6h): prefer raw Recorder states for exact per-poll resolution
        if range_key != "all" and span_s <= 6 * 3600:
            raw_states = await recorder.async_add_executor_job(
                _query_raw_states_sync,
                hass,
                start_time,
                end_time,
                voltage_eid,
            )
            raw_pts, raw_gaps = _extract_raw_points_and_gaps(
                raw_states,
                window_start_ms=window_start_ms,
                window_end_ms=window_end_ms,
                cutoff_ms=cutoff_ms,
                active_gaps=active_gaps,
            )
            if len(raw_pts) >= 2:
                raw_pts, raw_gaps = _fill_raw_gaps_with_flash(
                    raw_pts,
                    raw_gaps,
                    coord.recent_flash_samples,
                    window_start_ms=window_start_ms,
                    window_end_ms=window_end_ms,
                    cutoff_ms=cutoff_ms,
                )
                points = raw_pts
                extra_gaps = raw_gaps
                period_used = "raw"
                period_ms = max(60_000, scan_interval_s * 1000)

        # Statistics path (for > 6h, "all", or short-window fallback when raw states were purged)
        if not points:
            if range_key == "all":
                raw = await recorder.async_add_executor_job(
                    statistics_during_period,
                    hass,
                    ALL_HISTORY_START,
                    end_time,
                    {voltage_eid},
                    "day",
                    None,
                    {"mean", "min", "max"},
                )
                rows = (raw or {}).get(voltage_eid, [])
                period_used = "day"
                if rows:
                    first_ms = _stat_start_ms(rows[0].get("start"))
                    if first_ms is not None:
                        window_start_ms = first_ms
                        actual_start = datetime.fromtimestamp(
                            first_ms / 1000.0, tz=dt_util.UTC
                        )
                        actual_span_s = max(
                            60.0, (end_time - actual_start).total_seconds()
                        )
                        refined_period, _ = _select_stat_periods(actual_span_s)
                        if refined_period != "day":
                            raw_ref = await recorder.async_add_executor_job(
                                statistics_during_period,
                                hass,
                                actual_start,
                                end_time,
                                {voltage_eid},
                                refined_period,
                                None,
                                {"mean", "min", "max"},
                            )
                            ref_rows = (raw_ref or {}).get(voltage_eid, [])
                            if ref_rows:
                                rows = ref_rows
                                period_used = refined_period
                                ref_first = _stat_start_ms(rows[0].get("start"))
                                if ref_first is not None:
                                    window_start_ms = ref_first
                else:
                    # Brand new installation with <1 completed day bucket: fall back to hourly/5min
                    for fb in ("hour", "5minute"):
                        raw_fb = await recorder.async_add_executor_job(
                            statistics_during_period,
                            hass,
                            end_time - timedelta(days=30),
                            end_time,
                            {voltage_eid},
                            fb,
                            None,
                            {"mean", "min", "max"},
                        )
                        fb_rows = (raw_fb or {}).get(voltage_eid, [])
                        if fb_rows:
                            rows = fb_rows
                            period_used = fb
                            fb_first = _stat_start_ms(rows[0].get("start"))
                            if fb_first is not None:
                                window_start_ms = fb_first
                            break
                period_ms = PERIOD_MS_MAP.get(period_used, 86_400_000)
            else:
                primary_period, fallback_period = _select_stat_periods(span_s)
                period_used = primary_period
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
                period_ms = PERIOD_MS_MAP.get(period_used, 3_600_000)

            for row in rows:
                t_ms = _stat_start_ms(row.get("start"))
                mean_v = row.get("mean")
                if t_ms is None or mean_v is None:
                    continue
                if cutoff_ms is not None and t_ms > cutoff_ms:
                    continue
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
            if period_used == "5minute" and coord.recent_flash_samples:
                points = _merge_5min_with_flash(
                    points,
                    coord.recent_flash_samples,
                    window_start_ms=window_start_ms,
                    window_end_ms=window_end_ms,
                    cutoff_ms=cutoff_ms,
                    active_gaps=active_gaps,
                )
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("%s: recorder history query error: %s", coord.log_label, err)

    out_gaps = _merge_gap_dicts(
        [
            {
                "start_ms": max(g["raw_start_ms"], window_start_ms),
                "end_ms": min(g["raw_end_ms"], window_end_ms),
                "reason": g["reason"],
            }
            for g in active_gaps
            if g["raw_end_ms"] > window_start_ms and g["raw_start_ms"] < window_end_ms
        ]
        + extra_gaps
    )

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
            "gaps": out_gaps,
            "points": points,
        },
    )


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/history_preview",
        vol.Required("mac"): str,
    }
)
@websocket_api.async_response
async def ws_bm6_history_preview(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Download full BM6 flash history and return a diff report against HA Recorder LTS."""
    mac = str(msg["mac"]).strip().upper()
    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return
    result = await coord.async_preview_full_history()
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/history_apply",
        vol.Required("mac"): str,
        vol.Required("mode"): vol.In(["merge", "overwrite", "discard"]),
        vol.Optional("save_raw_dump", default=False): bool,
    }
)
@websocket_api.async_response
async def ws_bm6_history_apply(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Apply (merge/overwrite) or discard the cached full-history preview."""
    mac = str(msg["mac"]).strip().upper()
    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return
    result = await coord.async_apply_history_preview(
        mode=str(msg["mode"]),
        save_raw_dump=bool(msg.get("save_raw_dump", False)),
    )
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/live_start",
        vol.Required("mac"): str,
        vol.Required("duration_minutes"): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=1440)
        ),
    }
)
@websocket_api.async_response
async def ws_bm6_live_start(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Start a dedicated time-bounded Live NOW GATT session."""
    mac = str(msg["mac"]).strip().upper()
    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return
    result = await coord.async_start_live_session(int(msg["duration_minutes"]))
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/live_extend",
        vol.Required("mac"): str,
        vol.Required("add_minutes"): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=720)
        ),
    }
)
@websocket_api.async_response
async def ws_bm6_live_extend(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Extend an active Live NOW GATT session without dropping the connection."""
    mac = str(msg["mac"]).strip().upper()
    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return
    result = await coord.async_extend_live_session(int(msg["add_minutes"]))
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/live_stop",
        vol.Required("mac"): str,
    }
)
@websocket_api.async_response
async def ws_bm6_live_stop(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Stop an active Live NOW GATT session."""
    mac = str(msg["mac"]).strip().upper()
    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return
    result = await coord.async_stop_live_session()
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): "bm6_pro/live_csv",
        vol.Required("mac"): str,
    }
)
@websocket_api.async_response
async def ws_bm6_live_csv(
    hass: HomeAssistant,
    connection: websocket_api.ActiveConnection,
    msg: dict[str, Any],
) -> None:
    """Return the latest Live NOW CSV log for browser download."""
    mac = str(msg["mac"]).strip().upper()
    coord = next((c for c in _get_coordinators(hass) if c.mac == mac), None)
    if coord is None:
        connection.send_error(msg["id"], "not_found", f"Vehicle {mac} not found")
        return
    result = await coord.async_get_live_csv()
    connection.send_result(msg["id"], result)


async def async_register_frontend(hass: HomeAssistant, version: str) -> None:
    """Register static assets, WebSocket commands, and the BM6 Pro sidebar panel."""
    domain_data = hass.data.setdefault(DOMAIN, {})

    if not domain_data.get("_ws_registered"):
        websocket_api.async_register_command(hass, ws_bm6_dashboard)
        websocket_api.async_register_command(hass, ws_bm6_history)
        websocket_api.async_register_command(hass, ws_bm6_history_preview)
        websocket_api.async_register_command(hass, ws_bm6_history_apply)
        websocket_api.async_register_command(hass, ws_bm6_live_start)
        websocket_api.async_register_command(hass, ws_bm6_live_extend)
        websocket_api.async_register_command(hass, ws_bm6_live_stop)
        websocket_api.async_register_command(hass, ws_bm6_live_csv)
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
