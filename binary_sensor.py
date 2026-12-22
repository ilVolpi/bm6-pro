"""Binary sensors for range presence, sulfation risk and charge recommendation in BM6 Pro."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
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
    async_add_entities(
        [
            BM6InBoxBinarySensor(coordinator),
            BM6SulfationBinarySensor(coordinator),
            BM6ChargeRecommendedBinarySensor(coordinator),
        ]
    )


class BM6InBoxBinarySensor(CoordinatorEntity[BM6ProCoordinator], BinarySensorEntity):
    """Indicates whether the vehicle is within BLE range.

    Becomes unavailable when the BLE proxy/scanner is offline to prevent false Away triggers.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "in_box"
    _attr_device_class = BinarySensorDeviceClass.PRESENCE

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_in_box"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.mac)},
            name=coordinator.vehicle_name,
            manufacturer="BM6 Pro (@ilVolpi)",
            model="Battery Monitor BM6",
        )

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
        }


class BM6SulfationBinarySensor(CoordinatorEntity[BM6ProCoordinator], BinarySensorEntity):
    """Indicates sulfation/undervoltage risk based on 25 °C normalized resting voltage."""

    _attr_has_entity_name = True
    _attr_translation_key = "sulfation_risk"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_sulfation_risk"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.mac)},
            name=coordinator.vehicle_name,
            manufacturer="BM6 Pro (@ilVolpi)",
            model="Battery Monitor BM6",
        )

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    @property
    def is_on(self) -> bool:
        return self.coordinator.is_sulfation_risk()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "battery_type": self.coordinator.battery_type,
            "compensated_voltage_25c": self.coordinator.get_compensated_voltage(),
            "threshold_voltage_25c": self.coordinator.get_sulfation_threshold(),
        }


class BM6ChargeRecommendedBinarySensor(CoordinatorEntity[BM6ProCoordinator], BinarySensorEntity):
    """Actionable binary alert: ON when attaching a charger is recommended."""

    _attr_has_entity_name = True
    _attr_translation_key = "charge_recommended"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:battery-charging-outline"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_charge_recommended"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.mac)},
            name=coordinator.vehicle_name,
            manufacturer="BM6 Pro (@ilVolpi)",
            model="Battery Monitor BM6",
        )

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    @property
    def is_on(self) -> bool:
        return self.coordinator.is_charge_recommended()

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        advisory, reasons = self.coordinator.compute_battery_advisory()
        return {
            "advisory": advisory,
            "reasons": reasons,
        }
