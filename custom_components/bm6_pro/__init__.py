"""BM6 Pro Battery Monitor integration setup (by Alessandro Volpi @ilVolpi)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.loader import async_get_integration

from .const import (
    CRANKING_ARCHIVE_MAX,
    DOMAIN,
    HISTORY_MANUAL_BUTTON_RECORDS,
    HISTORY_PROTOCOL_MAX_RECORDS,
    SERVICE_GET_CRANKING_HISTORY,
    SERVICE_SYNC_NOW,
)
from .coordinator import BM6ProCoordinator
from .frontend import async_register_frontend, async_unregister_frontend

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]

SERVICE_SCHEMA_CRANKING_HISTORY = vol.Schema(
    {
        vol.Optional("device_id"): vol.Any(str, [str]),
        vol.Optional("mac"): str,
        vol.Optional("limit", default=20): vol.All(
            vol.Coerce(int), vol.Range(min=1, max=CRANKING_ARCHIVE_MAX)
        ),
        vol.Optional("include_samples", default=True): bool,
    }
)

SERVICE_SCHEMA_SYNC_NOW = vol.Schema(
    {
        vol.Optional("device_id"): vol.Any(str, [str]),
        vol.Optional("mac"): str,
        vol.Optional("full_history", default=False): bool,
        vol.Optional("history_records", default=HISTORY_MANUAL_BUTTON_RECORDS): vol.All(
            vol.Coerce(int), vol.Range(min=0, max=HISTORY_PROTOCOL_MAX_RECORDS)
        ),
        vol.Optional("import_to_recorder", default=False): bool,
        vol.Optional("overwrite_existing", default=False): bool,
        vol.Optional("save_raw_dump"): bool,
    }
)


def _resolve_target_coordinators(
    hass: HomeAssistant,
    device_id: str | list[str] | None = None,
    mac: str | None = None,
) -> list[BM6ProCoordinator]:
    """Resolve matching BM6ProCoordinator instances from device_id and/or MAC filter."""
    domain_data = hass.data.get(DOMAIN, {})
    all_coords = [
        item for item in domain_data.values() if isinstance(item, BM6ProCoordinator)
    ]

    target_macs: set[str] = set()
    if isinstance(mac, str) and mac.strip():
        target_macs.add(mac.strip().upper())

    if device_id:
        dev_ids = [device_id] if isinstance(device_id, str) else list(device_id)
        dev_reg = dr.async_get(hass)
        for did in dev_ids:
            dev = dev_reg.async_get(did)
            if dev is None:
                continue
            for ident_domain, ident_val in dev.identifiers:
                if ident_domain == DOMAIN:
                    target_macs.add(str(ident_val).upper())

    if not target_macs and not device_id and not mac:
        return all_coords
    return [c for c in all_coords if c.mac in target_macs]


def _register_services(hass: HomeAssistant) -> None:
    """Register BM6 Pro domain services once."""
    if not hass.services.has_service(DOMAIN, SERVICE_GET_CRANKING_HISTORY):

        async def _handle_get_cranking_history(call: ServiceCall) -> ServiceResponse:
            targets = _resolve_target_coordinators(
                hass,
                device_id=call.data.get("device_id"),
                mac=call.data.get("mac"),
            )
            limit = int(call.data.get("limit", 20))
            include_samples = bool(call.data.get("include_samples", True))

            vehicles: dict[str, Any] = {}
            for item in targets:
                await item._async_load_storage()  # noqa: SLF001
                events = item.cranking_archive[-limit:]
                if not include_samples:
                    events = [
                        {k: v for k, v in ev.items() if k != "samples"}
                        for ev in events
                    ]
                vehicles[item.mac] = {
                    "vehicle_name": item.vehicle_name,
                    "count": len(events),
                    "total_archived": len(item.cranking_archive),
                    "events": events,
                }
            return {"vehicles": vehicles}

        hass.services.async_register(
            DOMAIN,
            SERVICE_GET_CRANKING_HISTORY,
            _handle_get_cranking_history,
            schema=SERVICE_SCHEMA_CRANKING_HISTORY,
            supports_response=SupportsResponse.ONLY,
        )

    if not hass.services.has_service(DOMAIN, SERVICE_SYNC_NOW):

        async def _handle_sync_now(call: ServiceCall) -> ServiceResponse:
            targets = _resolve_target_coordinators(
                hass,
                device_id=call.data.get("device_id"),
                mac=call.data.get("mac"),
            )
            full_history = bool(call.data.get("full_history", False))
            history_records = int(
                call.data.get("history_records", HISTORY_MANUAL_BUTTON_RECORDS)
            )
            import_to_recorder = bool(call.data.get("import_to_recorder", False))
            overwrite_existing = bool(call.data.get("overwrite_existing", False))
            save_raw_dump = call.data.get("save_raw_dump")

            results: dict[str, Any] = {}
            for item in targets:
                results[item.mac] = await item.async_manual_sync(
                    history_records=history_records,
                    import_to_recorder=import_to_recorder,
                    full_history=full_history,
                    overwrite_existing=overwrite_existing,
                    save_raw_dump=save_raw_dump,
                )
            return {"results": results}

        hass.services.async_register(
            DOMAIN,
            SERVICE_SYNC_NOW,
            _handle_sync_now,
            schema=SERVICE_SCHEMA_SYNC_NOW,
            supports_response=SupportsResponse.OPTIONAL,
        )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a BM6 Pro device from a config entry without blocking HA startup."""
    domain_data = hass.data.setdefault(DOMAIN, {})

    if not domain_data.get("_version_logged"):
        domain_data["_version_logged"] = True
        version = "unknown"
        try:
            integration = await async_get_integration(hass, DOMAIN)
            if integration and integration.version:
                version = str(integration.version)
        except Exception:  # noqa: BLE001
            pass
        domain_data["_version"] = version
        _LOGGER.info("BM6 Pro Battery Monitor v%s loaded", version)

    coordinator = BM6ProCoordinator(hass, entry)
    domain_data[entry.entry_id] = coordinator
    _register_services(hass)
    await async_register_frontend(hass, str(domain_data.get("_version", "0.7.1")))
    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    # v0.6.0 migration: remove deprecated redundant binary sensors superseded by 4-level Battery Advisory
    ent_reg = er.async_get(hass)
    for deprecated_suffix in ("sulfation_risk", "charge_recommended"):
        dep_eid = ent_reg.async_get_entity_id(
            "binary_sensor", DOMAIN, f"{coordinator.mac}_{deprecated_suffix}"
        )
        if dep_eid:
            ent_reg.async_remove(dep_eid)
            _LOGGER.info(
                "%s: removed deprecated entity %s (consolidated into Battery Advisory)",
                coordinator.log_label,
                dep_eid,
            )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _LOGGER.info(
        "%s: ready (profile=%s, scan=%ds, ble_slots=%d, history_sync=%s)",
        coordinator.log_label,
        coordinator.battery_type,
        int(coordinator.update_interval.total_seconds()) if coordinator.update_interval else 0,
        coordinator.max_concurrent_ble,
        coordinator.history_sync_enabled,
    )
    coordinator.schedule_initial_background_sync()
    return True


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a BM6 Pro config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        domain_data = hass.data.get(DOMAIN, {})
        coordinator = domain_data.pop(entry.entry_id, None)
        if isinstance(coordinator, BM6ProCoordinator):
            await coordinator.async_persist_state()
            coordinator.async_shutdown_listeners()
        has_remaining = any(isinstance(v, BM6ProCoordinator) for v in domain_data.values())
        if not has_remaining:
            async_unregister_frontend(hass)
            domain_data.pop("_version_logged", None)
            for svc in (SERVICE_GET_CRANKING_HISTORY, SERVICE_SYNC_NOW):
                if hass.services.has_service(DOMAIN, svc):
                    hass.services.async_remove(DOMAIN, svc)
    return unload_ok
