"""Diagnostic manual sync button for BM6 Pro."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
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
    async_add_entities(
        [
            BM6SyncNowButton(coordinator),
            BM6SyncFullHistoryButton(coordinator),
        ]
    )


class BM6SyncNowButton(CoordinatorEntity[BM6ProCoordinator], ButtonEntity):
    """Trigger an immediate full BLE poll (history + cranking + live) via the shared semaphore."""

    _attr_has_entity_name = True
    _attr_translation_key = "sync_now"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:bluetooth-connect"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_sync_now"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    async def async_press(self) -> None:
        """Handle button press."""
        await self.coordinator.async_manual_sync(import_to_recorder=True, overwrite_existing=False)


class BM6SyncFullHistoryButton(CoordinatorEntity[BM6ProCoordinator], ButtonEntity):
    """Download full BM6 flash history (up to 65,535 records) and merge missing hours into Recorder."""

    _attr_has_entity_name = True
    _attr_translation_key = "sync_full_history"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:history"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.mac}_sync_full_history"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    async def async_press(self) -> None:
        """Handle button press (merges only missing hours, never overwrites existing data)."""
        await self.coordinator.async_manual_sync(
            full_history=True,
            import_to_recorder=True,
            overwrite_existing=False,
        )
