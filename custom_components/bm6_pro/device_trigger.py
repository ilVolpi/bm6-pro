"""Native Home Assistant Device Triggers for BM6 Pro Battery Monitor."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components.device_automation import DEVICE_TRIGGER_BASE_SCHEMA
from homeassistant.components.homeassistant.triggers import (
    event as event_trigger,
    state as state_trigger,
)
from homeassistant.const import (
    CONF_DEVICE_ID,
    CONF_DOMAIN,
    CONF_ENTITY_ID,
    CONF_EVENT,
    CONF_FOR,
    CONF_PLATFORM,
    CONF_TYPE,
)
from homeassistant.core import CALLBACK_TYPE, HomeAssistant
from homeassistant.helpers import (
    config_validation as cv,
    device_registry as dr,
    entity_registry as er,
)
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType

from .const import (
    ADVISORY_CHARGE_ASAP,
    ADVISORY_CHARGE_RECOMMENDED,
    ADVISORY_DAMAGE_RISK,
    ADVISORY_OK,
    DOMAIN,
    EVENT_CRANKING_RECORDED,
)

TRIGGER_ADVISORY_CHARGE = "advisory_charge_recommended"
TRIGGER_ADVISORY_ASAP = "advisory_charge_asap"
TRIGGER_ADVISORY_DAMAGE = "advisory_damage_risk"
TRIGGER_ADVISORY_OK = "advisory_ok"
TRIGGER_CRANKING_DEGRADED = "cranking_degraded"
TRIGGER_VEHICLE_RETURNED = "vehicle_returned"
TRIGGER_VEHICLE_AWAY = "vehicle_away"

ADVISORY_STATE_MAP: dict[str, str] = {
    TRIGGER_ADVISORY_CHARGE: ADVISORY_CHARGE_RECOMMENDED,
    TRIGGER_ADVISORY_ASAP: ADVISORY_CHARGE_ASAP,
    TRIGGER_ADVISORY_DAMAGE: ADVISORY_DAMAGE_RISK,
    TRIGGER_ADVISORY_OK: ADVISORY_OK,
}

PRESENCE_STATE_MAP: dict[str, str] = {
    TRIGGER_VEHICLE_RETURNED: "on",
    TRIGGER_VEHICLE_AWAY: "off",
}

STATE_TRIGGER_TYPES: set[str] = set(ADVISORY_STATE_MAP) | set(PRESENCE_STATE_MAP)
TRIGGER_TYPES: set[str] = STATE_TRIGGER_TYPES | {TRIGGER_CRANKING_DEGRADED}

TRIGGER_SCHEMA = DEVICE_TRIGGER_BASE_SCHEMA.extend(
    {
        vol.Required(CONF_TYPE): vol.In(TRIGGER_TYPES),
        vol.Optional(CONF_ENTITY_ID): cv.entity_id_or_uuid,
        vol.Optional(CONF_FOR): cv.positive_time_period_dict,
    }
)


def _get_device_mac(hass: HomeAssistant, device_id: str) -> str | None:
    """Resolve the normalized BM6 MAC address for a Home Assistant device_id."""
    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get(device_id)
    if device is None:
        return None
    for ident_domain, ident_val in device.identifiers:
        if ident_domain == DOMAIN:
            return str(ident_val).upper()
    return None


def _resolve_entity_for_trigger(
    hass: HomeAssistant, mac: str, trigger_type: str
) -> str | None:
    """Resolve current entity_id for a state-based BM6 device trigger."""
    ent_reg = er.async_get(hass)
    if trigger_type in ADVISORY_STATE_MAP:
        return ent_reg.async_get_entity_id("sensor", DOMAIN, f"{mac}_battery_advisory")
    if trigger_type in PRESENCE_STATE_MAP:
        return ent_reg.async_get_entity_id("binary_sensor", DOMAIN, f"{mac}_in_box")
    return None


async def async_get_triggers(
    hass: HomeAssistant, device_id: str
) -> list[dict[str, Any]]:
    """Return all available BM6 Pro device triggers for a configured vehicle."""
    mac = _get_device_mac(hass, device_id)
    if mac is None:
        return []

    triggers: list[dict[str, Any]] = []

    advisory_eid = _resolve_entity_for_trigger(hass, mac, TRIGGER_ADVISORY_CHARGE)
    if advisory_eid:
        for trig_type in (
            TRIGGER_ADVISORY_CHARGE,
            TRIGGER_ADVISORY_ASAP,
            TRIGGER_ADVISORY_DAMAGE,
            TRIGGER_ADVISORY_OK,
        ):
            triggers.append(
                {
                    CONF_PLATFORM: "device",
                    CONF_DEVICE_ID: device_id,
                    CONF_DOMAIN: DOMAIN,
                    CONF_TYPE: trig_type,
                    CONF_ENTITY_ID: advisory_eid,
                }
            )

    triggers.append(
        {
            CONF_PLATFORM: "device",
            CONF_DEVICE_ID: device_id,
            CONF_DOMAIN: DOMAIN,
            CONF_TYPE: TRIGGER_CRANKING_DEGRADED,
        }
    )

    presence_eid = _resolve_entity_for_trigger(hass, mac, TRIGGER_VEHICLE_RETURNED)
    if presence_eid:
        for trig_type in (TRIGGER_VEHICLE_RETURNED, TRIGGER_VEHICLE_AWAY):
            triggers.append(
                {
                    CONF_PLATFORM: "device",
                    CONF_DEVICE_ID: device_id,
                    CONF_DOMAIN: DOMAIN,
                    CONF_TYPE: trig_type,
                    CONF_ENTITY_ID: presence_eid,
                }
            )

    return triggers


async def async_get_trigger_capabilities(
    hass: HomeAssistant, config: ConfigType
) -> dict[str, vol.Schema]:
    """Expose optional `for` duration selector on state-based triggers."""
    if config.get(CONF_TYPE) in STATE_TRIGGER_TYPES:
        return {
            "extra_fields": vol.Schema(
                {vol.Optional(CONF_FOR): cv.positive_time_period_dict}
            )
        }
    return {}


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    """Attach a BM6 Pro device trigger to a Home Assistant automation."""
    trigger_type: str = config[CONF_TYPE]
    device_id: str = config[CONF_DEVICE_ID]
    mac = _get_device_mac(hass, device_id)

    if trigger_type == TRIGGER_CRANKING_DEGRADED:
        event_data: dict[str, Any] = {"computed_status": "degraded"}
        if mac is not None:
            event_data["mac"] = mac
        event_config = event_trigger.TRIGGER_SCHEMA(
            {
                CONF_PLATFORM: CONF_EVENT,
                event_trigger.CONF_EVENT_TYPE: EVENT_CRANKING_RECORDED,
                event_trigger.CONF_EVENT_DATA: event_data,
            }
        )
        return await event_trigger.async_attach_trigger(
            hass, event_config, action, trigger_info, platform_type="device"
        )

    entity_id = config.get(CONF_ENTITY_ID)
    if not entity_id and mac is not None:
        entity_id = _resolve_entity_for_trigger(hass, mac, trigger_type)
    if not entity_id:
        raise vol.Invalid(
            f"Could not resolve entity for BM6 Pro device trigger {trigger_type}"
        )

    target_state = (
        ADVISORY_STATE_MAP.get(trigger_type)
        or PRESENCE_STATE_MAP.get(trigger_type)
    )
    state_cfg_dict: dict[str, Any] = {
        CONF_PLATFORM: "state",
        CONF_ENTITY_ID: entity_id,
        state_trigger.CONF_TO: target_state,
    }
    if CONF_FOR in config:
        state_cfg_dict[CONF_FOR] = config[CONF_FOR]

    state_config = state_trigger.TRIGGER_SCHEMA(state_cfg_dict)
    return await state_trigger.async_attach_trigger(
        hass, state_config, action, trigger_info, platform_type="device"
    )
