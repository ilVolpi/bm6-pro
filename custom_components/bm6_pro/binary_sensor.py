"""Binary sensor for BLE vehicle presence in BM6 Pro."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import BM6ProCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: BM6ProCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([BM6InBoxBinarySensor(coordinator)])


class BM6InBoxBinarySensor(CoordinatorEntity[BM6ProCoordinator], BinarySensorEntity):
    """Indicates whether the vehicle is within BLE range.

    Preserves the `{mac}_in_box` unique_id for backward compatibility while displaying as
    Presence (Presenza). Becomes unavailable when the BLE proxy/scanner is offline.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "in_box"
    _attr_device_class = BinarySensorDeviceClass.PRESENCE

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_in_box"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    @property
    def is_on(self) -> bool:
        return self.coordinator.is_in_box

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "last_seen": self.coordinator.last_seen.isoformat() if self.coordinator.last_seen else None,
            "last_departed": self.coordinator.last_departed.isoformat() if self.coordinator.last_departed else None,
            "last_returned": self.coordinator.last_returned.isoformat() if self.coordinator.last_returned else None,
            "rssi": self.coordinator.rssi,
            "scanner_online": self.coordinator.scanner_online,
            "scanner_source": self.coordinator.last_scanner_source,
            "consecutive_errors": self.coordinator.consecutive_errors,
            "last_connect_error": self.coordinator.last_connect_error,
            "suspected_stuck_proxy_slot": self.coordinator.suspected_stuck_proxy_slot,
        }
