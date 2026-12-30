"""Telemetry, state, cranking and battery health advisory sensors for BM6 Pro."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    PERCENTAGE,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .bm6_protocol import BM6Telemetry, CrankingData
from .const import ADVISORY_COLORS, ADVISORY_OPTIONS, CRANKING_STATUS_OPTIONS, DOMAIN
from .coordinator import BM6ProCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: BM6ProCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            BM6VoltageSensor(coordinator),
            BM6CompensatedVoltageSensor(coordinator),
            BM6SocSensor(coordinator),
            BM6TemperatureSensor(coordinator),
            BM6StateSensor(coordinator),
            BM6BatteryAdvisorySensor(coordinator),
            BM6CrankingSensor(coordinator),
            BM6CrankingDurationSensor(coordinator),
            BM6CrankingStatusSensor(coordinator),
            BM6CrankingTimestampSensor(coordinator),
            BM6RssiSensor(coordinator),
        ]
    )


class BM6BaseSensor(
    CoordinatorEntity[BM6ProCoordinator], RestoreEntity, SensorEntity
):
    """Base sensor with state restoration and anti-unavailable protection."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: BM6ProCoordinator, key: str, translation_key: str) -> None:
        super().__init__(coordinator)
        self._attr_translation_key = translation_key
        self._attr_unique_id = f"{coordinator.mac}_{key}"
        self._restored_value: Any = None
        self._attr_device_info = coordinator.device_info

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state not in (None, "unknown", "unavailable"):
            self._restored_value = last_state.state

    @property
    def available(self) -> bool:
        return self.coordinator.is_in_box and self.coordinator.scanner_online


class BM6VoltageSensor(BM6BaseSensor):
    """Instantaneous DC battery voltage."""

    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:current-dc"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "voltage", "voltage")

    @property
    def native_value(self) -> float | None:
        if self.coordinator.last_valid_telemetry is not None:
            return self.coordinator.last_valid_telemetry.voltage
        if self._restored_value is not None:
            try:
                return float(self._restored_value)
            except ValueError:
                return None
        return None


class BM6CompensatedVoltageSensor(BM6BaseSensor):
    """Temperature-normalized resting battery voltage at 25 °C."""

    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 2
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:current-dc"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "voltage_25c", "voltage_25c")

    @property
    def native_value(self) -> float | None:
        v25 = self.coordinator.get_compensated_voltage()
        if v25 is not None:
            return v25
        if self._restored_value is not None:
            try:
                return float(self._restored_value)
            except ValueError:
                return None
        return None


class BM6SocSensor(BM6BaseSensor):
    """Battery state of charge percentage."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "soc", "soc")

    @property
    def native_value(self) -> int | None:
        soc = self.coordinator.get_effective_soc()
        if soc is not None:
            return soc
        if self._restored_value is not None:
            try:
                return int(float(self._restored_value))
            except ValueError:
                return None
        return None


class BM6TemperatureSensor(BM6BaseSensor):
    """Battery terminal temperature."""

    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "temperature", "temperature")

    @property
    def native_value(self) -> int | None:
        if self.coordinator.last_valid_telemetry is not None:
            return self.coordinator.last_valid_telemetry.temperature
        if self._restored_value is not None:
            try:
                return int(float(self._restored_value))
            except ValueError:
                return None
        return None


class BM6StateSensor(BM6BaseSensor):
    """Battery operating state: charging, resting, discharging, low, away.

    Reports unavailable when the BLE proxy/scanner is offline to avoid false Away states.
    """

    _attr_icon = "mdi:car-battery"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["charging", "resting", "discharging", "low", "away", "unknown"]

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "state", "state")

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    @property
    def native_value(self) -> str:
        state = self.coordinator.compute_battery_state()
        if state == "unknown" and self._restored_value in self._attr_options:
            return str(self._restored_value)
        return state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        t: BM6Telemetry | None = self.coordinator.last_valid_telemetry
        stats = self.coordinator.last_history_stats
        return {
            "in_box": self.coordinator.is_in_box,
            "scanner_online": self.coordinator.scanner_online,
            "scanner_source": self.coordinator.last_scanner_source,
            "battery_type": self.coordinator.battery_type,
            "soc_mode": self.coordinator.soc_mode,
            "bm6_charging_flag": t.charging_flag if t else None,
            "last_history_sync": (
                self.coordinator.last_history_sync.isoformat()
                if self.coordinator.last_history_sync
                else None
            ),
            "last_history_count": self.coordinator.last_history_count,
            "last_history_integrity_ok": stats.integrity_ok if stats else None,
            "voltage_slope_v_per_h": self.coordinator.fast_slope_v_per_h,
            "daily_drift_v": self.coordinator.daily_drift_v,
            "post_charge_lockout": self.coordinator.post_charge_lockout,
            "consecutive_errors": self.coordinator.consecutive_errors,
        }


class BM6BatteryAdvisorySensor(BM6BaseSensor):
    """4-level traffic-light charge/damage urgency advisory (Green/Yellow/Red/Purple)."""

    _attr_icon = "mdi:battery-alert-variant-outline"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ADVISORY_OPTIONS

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "battery_advisory", "battery_advisory")

    @property
    def available(self) -> bool:
        return self.coordinator.scanner_online

    @property
    def native_value(self) -> str:
        advisory, _ = self.coordinator.compute_battery_advisory()
        if advisory == "unknown" and self._restored_value in self._attr_options:
            return str(self._restored_value)
        return advisory

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        advisory, reasons = self.coordinator.compute_battery_advisory()
        thresholds = self.coordinator.get_advisory_thresholds()
        tl = self.coordinator.get_traffic_light_info()
        return {
            "advisory": advisory,
            "level_color": ADVISORY_COLORS.get(advisory, "unknown"),
            "traffic_light_mode": tl["mode"],
            "traffic_light_rgb": tl["rgb"],
            "cranking_attention": tl["cranking_attention"],
            "reasons": reasons,
            "compensated_voltage_25c": self.coordinator.get_compensated_voltage(),
            "charge_threshold_25c": thresholds["charge"],
            "asap_threshold_25c": thresholds["asap"],
            "damage_threshold_25c": thresholds["damage"],
            "yellow_since": (
                self.coordinator.yellow_since.isoformat()
                if self.coordinator.yellow_since
                else None
            ),
            "red_since": (
                self.coordinator.red_since.isoformat()
                if self.coordinator.red_since
                else None
            ),
            "voltage_slope_v_per_h": self.coordinator.fast_slope_v_per_h,
            "daily_drift_v": self.coordinator.daily_drift_v,
            "estimated_hours_to_charge": self.coordinator.estimated_hours_to_charge,
            "estimated_hours_to_damage": self.coordinator.estimated_hours_to_damage,
            "post_charge_lockout": self.coordinator.post_charge_lockout,
        }


class BM6CrankingSensor(BM6BaseSensor):
    """Cranking voltage with duration (ms), timestamp, context and full 100 Hz waveform."""

    _attr_device_class = SensorDeviceClass.VOLTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfElectricPotential.VOLT
    _attr_suggested_display_precision = 2
    _attr_icon = "mdi:engine-outline"

    _RESTORE_ATTR_KEYS = (
        "cranking_timestamp",
        "cranking_timestamp_source",
        "cranking_duration_ms",
        "cranking_status",
        "cranking_status_code",
        "cranking_age_raw",
        "pre_crank_voltage",
        "voltage_drop",
        "raw_min_voltage",
        "battery_temp_c",
        "resting_soc",
        "curve_duration_s",
        "sample_count",
        "samples",
        "archive_count",
    )

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "cranking_voltage", "cranking_voltage")
        self._restored_attrs: dict[str, Any] = {}

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.attributes:
            self._restored_attrs = dict(last_state.attributes)

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> float | None:
        if self.coordinator.last_cranking is not None:
            return self.coordinator.last_cranking.cranking_voltage
        if self._restored_value is not None:
            try:
                return float(self._restored_value)
            except ValueError:
                return None
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c: CrankingData | None = self.coordinator.last_cranking
        if c is not None:
            return {
                "cranking_timestamp": c.timestamp.isoformat() if c.timestamp else None,
                "cranking_timestamp_source": c.timestamp_source,
                "cranking_duration_ms": c.cranking_duration_ms,
                "cranking_status": c.status,
                "cranking_status_code": c.status_code,
                "cranking_age_raw": c.header_p3,
                "pre_crank_voltage": c.pre_crank_voltage,
                "voltage_drop": c.voltage_drop,
                "raw_min_voltage": c.raw_min_voltage,
                "battery_temp_c": c.battery_temp_c,
                "resting_soc": c.resting_soc,
                "curve_duration_s": c.curve_duration_s,
                "sample_count": c.sample_count,
                "samples": c.samples,
                "archive_count": len(self.coordinator.cranking_archive),
            }
        return {
            k: v
            for k, v in self._restored_attrs.items()
            if k in self._RESTORE_ATTR_KEYS
        }


class BM6CrankingDurationSensor(BM6BaseSensor):
    """Dedicated cranking duration sensor (ms) for native HA charting & LTS trends."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfTime.MILLISECONDS
    _attr_suggested_display_precision = 0
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "cranking_duration", "cranking_duration")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> int | None:
        if self.coordinator.last_cranking is not None:
            return self.coordinator.last_cranking.cranking_duration_ms
        if self._restored_value is not None:
            try:
                return int(float(self._restored_value))
            except ValueError:
                return None
        return None


class BM6CrankingStatusSensor(BM6BaseSensor):
    """Dedicated cranking health sensor (normal / low / degraded) separate from charge advisory."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = CRANKING_STATUS_OPTIONS
    _attr_icon = "mdi:engine"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "cranking_status", "cranking_status")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        status = self.coordinator.compute_cranking_status()
        if status == "unknown" and self._restored_value in self._attr_options:
            return str(self._restored_value)
        return status

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator.last_cranking
        if c is None:
            return {}
        return {
            "raw_cranking_status": c.status,
            "cranking_status_code": c.status_code,
            "cranking_voltage": c.cranking_voltage,
            "pre_crank_voltage": c.pre_crank_voltage,
            "resting_soc": c.resting_soc,
            "cranking_timestamp": c.timestamp.isoformat() if c.timestamp else None,
            "cranking_timestamp_source": c.timestamp_source,
        }


class BM6CrankingTimestampSensor(BM6BaseSensor):
    """Timestamp of the last captured cranking event (renders relative age & exact datetime in HA)."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:clock-outline"

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "cranking_timestamp", "cranking_timestamp")

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> datetime | None:
        c = self.coordinator.last_cranking
        if c is not None and c.timestamp is not None:
            return c.timestamp
        if isinstance(self._restored_value, str):
            parsed = dt_util.parse_datetime(self._restored_value)
            if parsed is not None:
                return parsed
        return None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator.last_cranking
        if c is None:
            return {}
        return {
            "timestamp_source": c.timestamp_source,
            "cranking_age_raw": c.header_p3,
            "cranking_voltage": c.cranking_voltage,
            "cranking_duration_ms": c.cranking_duration_ms,
            "cranking_status": c.status,
        }


class BM6RssiSensor(BM6BaseSensor):
    """Passively tracked BLE RSSI signal strength."""

    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: BM6ProCoordinator) -> None:
        super().__init__(coordinator, "rssi", "rssi")

    @property
    def available(self) -> bool:
        return (
            self.coordinator.scanner_online
            and self.coordinator.is_in_box
            and self.coordinator.rssi is not None
        )

    @property
    def native_value(self) -> int | None:
        return self.coordinator.rssi
