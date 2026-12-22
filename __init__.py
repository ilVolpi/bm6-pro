"""BM6 Pro Battery Monitor integration setup (by Alessandro Volpi @ilVolpi)."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse

from .const import CRANKING_ARCHIVE_MAX, DOMAIN, SERVICE_GET_CRANKING_HISTORY
from .coordinator import BM6ProCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]

SERVICE_SCHEMA_CRANKING_HISTORY = vol.Schema(
    {
        vol.Optional("mac"): str,
        vol.Optional("limit", default=20): vol.All(vol.Coerce(int), vol.Range(min=1, max=CRANKING_ARCHIVE_MAX)),
        vol.Optional("include_samples", default=True): bool,
    }
)


def _register_services(hass: HomeAssistant) -> None:
    """Register BM6 Pro domain services once."""
    if hass.services.has_service(DOMAIN, SERVICE_GET_CRANKING_HISTORY):
        return

    async def _handle_get_cranking_history(call: ServiceCall) -> ServiceResponse:
        target_mac = call.data.get("mac")
        if isinstance(target_mac, str):
            target_mac = target_mac.strip().upper()
        limit = int(call.data.get("limit", 20))
        include_samples = bool(call.data.get("include_samples", True))

        domain_data = hass.data.get(DOMAIN, {})
        vehicles: dict[str, Any] = {}
        for item in domain_data.values():
            if not isinstance(item, BM6ProCoordinator):
                continue
            if target_mac and item.mac != target_mac:
                continue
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


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a BM6 Pro device from a config entry without blocking HA startup."""
    coordinator = BM6ProCoordinator(hass, entry)

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    _register_services(hass)
    entry.async_on_unload(entry.add_update_listener(_async_update_options))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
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
            coordinator.async_shutdown_listeners()
        has_remaining = any(isinstance(v, BM6ProCoordinator) for v in domain_data.values())
        if not has_remaining and hass.services.has_service(DOMAIN, SERVICE_GET_CRANKING_HISTORY):
            hass.services.async_remove(DOMAIN, SERVICE_GET_CRANKING_HISTORY)
    return unload_ok
