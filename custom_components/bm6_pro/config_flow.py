"""Config Flow, Reconfigure Flow (MAC migration) and Options Flow for BM6 Pro."""

from __future__ import annotations

import logging
from pathlib import Path
import re
from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import HomeAssistant, callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import device_registry as dr, entity_registry as er, selector
from homeassistant.helpers.storage import Store

from .const import (
    ALERT_ADVISORY_LEVEL_OPTIONS,
    BATTERY_TYPE_AGM,
    BATTERY_TYPE_CUSTOM,
    BATTERY_TYPE_EFB,
    BATTERY_TYPE_GEL,
    BATTERY_TYPE_LEAD_ACID,
    BATTERY_TYPE_LITHIUM,
    CONF_ALERT_ADVISORY_LEVEL,
    CONF_ALERT_BLE_HEALTH,
    CONF_ALERT_COOLDOWN_HOURS,
    CONF_ALERT_CRANKING,
    CONF_ALERT_NOTIFY_SERVICE,
    CONF_ALERTS_ENABLED,
    CONF_AWAY_TIMEOUT,
    CONF_BATTERY_TYPE,
    CONF_CUSTOM_V_0,
    CONF_CUSTOM_V_100,
    CONF_HISTORY_RECONCILE_HOURS,
    CONF_HISTORY_SYNC,
    CONF_MAC,
    CONF_MAX_CONCURRENT_BLE,
    CONF_NAME,
    CONF_RAW_HISTORY_DUMP,
    CONF_SCAN_INTERVAL,
    CONF_SOC_MODE,
    DEFAULT_ALERT_ADVISORY_LEVEL,
    DEFAULT_ALERT_BLE_HEALTH,
    DEFAULT_ALERT_COOLDOWN_HOURS,
    DEFAULT_ALERT_CRANKING,
    DEFAULT_ALERT_NOTIFY_SERVICE,
    DEFAULT_ALERTS_ENABLED,
    DEFAULT_AWAY_TIMEOUT,
    DEFAULT_BATTERY_TYPE,
    DEFAULT_CUSTOM_V_0,
    DEFAULT_CUSTOM_V_100,
    DEFAULT_HISTORY_RECONCILE_HOURS,
    DEFAULT_HISTORY_SYNC,
    DEFAULT_MAX_CONCURRENT_BLE,
    DEFAULT_RAW_HISTORY_DUMP,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_MODE,
    DOMAIN,
    SOC_MODE_DEVICE,
    SOC_MODE_VOLTAGE,
    STORAGE_VERSION,
)

_LOGGER = logging.getLogger(__name__)
_MAC_RE = re.compile(r"^([0-9A-F]{2}:){5}[0-9A-F]{2}$")

BATTERY_TYPE_OPTIONS = {
    BATTERY_TYPE_LEAD_ACID: "Standard Lead-Acid 12V (Yellow <12.40 V / Red <12.25 V)",
    BATTERY_TYPE_AGM: "AGM Battery (Yellow <12.50 V / Red <12.35 V)",
    BATTERY_TYPE_EFB: "EFB Battery (Yellow <12.45 V / Red <12.30 V)",
    BATTERY_TYPE_GEL: "GEL Battery (Yellow <12.50 V / Red <12.35 V)",
    BATTERY_TYPE_LITHIUM: "Lithium LiFePO4 12V (Yellow <12.90 V / Red <12.70 V)",
    BATTERY_TYPE_CUSTOM: "Custom Battery Curve",
}

SOC_MODE_OPTIONS = {
    SOC_MODE_DEVICE: "Smart Power Algorithm (BM6 Device Native)",
    SOC_MODE_VOLTAGE: "Voltage-Mapped Power (Direct Voltage Curve)",
}


def _normalize_mac(raw: str) -> str:
    """Normalize a MAC address string to uppercase colon-separated form."""
    cleaned = raw.strip().upper().replace("-", ":")
    match = re.search(r"([0-9A-F]{2}(?::[0-9A-F]{2}){5})", cleaned)
    return match.group(1) if match else cleaned


def _rename_file_if_exists(old_path: Path, new_path: Path) -> None:
    """Move a WWW cranking export JSON if present (runs in executor)."""
    if old_path.exists() and old_path != new_path:
        new_path.parent.mkdir(parents=True, exist_ok=True)
        old_path.replace(new_path)


async def async_migrate_vehicle_mac(
    hass: HomeAssistant,
    entry: ConfigEntry,
    old_mac: str,
    new_mac: str,
    new_name: str,
) -> None:
    """Atomically migrate device, entities and persistent storage to a replacement BM6 MAC.

    Preserves all existing entity_ids so Home Assistant Recorder history, Long-Term
    Statistics, dashboards and automations continue seamlessly on hardware replacement.
    """
    old_mac = old_mac.upper()
    new_mac = new_mac.upper()

    domain_data = hass.data.get(DOMAIN, {})
    coord = domain_data.get(entry.entry_id)
    if coord is not None and hasattr(coord, "async_persist_state"):
        await coord.async_persist_state()

    if new_mac != old_mac:
        old_slug = old_mac.lower().replace(":", "_")
        new_slug = new_mac.lower().replace(":", "_")
        old_store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}_{old_slug}")
        new_store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, f"{DOMAIN}_{new_slug}")
        try:
            stored = await old_store.async_load()
            if isinstance(stored, dict):
                stored["mac"] = new_mac
                stored["vehicle_name"] = new_name
                await new_store.async_save(stored)
                await old_store.async_remove()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning(
                "%s (%s -> %s): storage migration warning: %s",
                new_name,
                old_mac,
                new_mac,
                err,
            )

        try:
            old_www = Path(hass.config.path("www", DOMAIN, f"{old_slug}_cranking.json"))
            new_www = Path(hass.config.path("www", DOMAIN, f"{new_slug}_cranking.json"))
            await hass.async_add_executor_job(_rename_file_if_exists, old_www, new_www)
        except Exception as err:  # noqa: BLE001
            _LOGGER.debug("%s (%s): www cranking export rename skipped: %s", new_name, new_mac, err)

    dev_reg = dr.async_get(hass)
    device = dev_reg.async_get_device(identifiers={(DOMAIN, old_mac)})
    if device is not None:
        dev_reg.async_update_device(
            device.id,
            new_identifiers={(DOMAIN, new_mac)},
            new_connections={(dr.CONNECTION_BLUETOOTH, new_mac)},
            name=new_name,
            serial_number=new_mac,
        )

    if new_mac != old_mac:
        ent_reg = er.async_get(hass)
        old_prefix = f"{old_mac}_"
        for ent in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
            if ent.unique_id.startswith(old_prefix):
                suffix = ent.unique_id[len(old_prefix) :]
                ent_reg.async_update_entity(
                    ent.entity_id,
                    new_unique_id=f"{new_mac}_{suffix}",
                )

    _LOGGER.info(
        "%s (%s -> %s): migrated BM6 device, entities and cranking archive in place",
        new_name,
        old_mac,
        new_mac,
    )


class BM6ProConfigFlow(ConfigFlow, domain=DOMAIN):
    """Initial UI configuration wizard and Reconfigure Flow."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_mac: str | None = None

    async def async_step_bluetooth(
        self, discovery_info: bluetooth.BluetoothServiceInfoBleak
    ) -> FlowResult:
        """Handle auto-discovery from Bluetooth adapter or ESPHome proxy."""
        mac = discovery_info.address.upper()
        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured()
        self._discovered_mac = mac
        self.context["title_placeholders"] = {"name": f"BM6 ({mac})"}
        return await self.async_step_user()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Main vehicle setup step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            mac = _normalize_mac(user_input[CONF_MAC])
            if not _MAC_RE.match(mac):
                errors[CONF_MAC] = "invalid_mac"
            else:
                await self.async_set_unique_id(mac)
                self._abort_if_unique_id_configured()

                return self.async_create_entry(
                    title=user_input[CONF_NAME].strip(),
                    data={
                        CONF_MAC: mac,
                        CONF_NAME: user_input[CONF_NAME].strip(),
                        CONF_BATTERY_TYPE: user_input[CONF_BATTERY_TYPE],
                        CONF_SOC_MODE: user_input[CONF_SOC_MODE],
                        CONF_CUSTOM_V_100: user_input[CONF_CUSTOM_V_100],
                        CONF_CUSTOM_V_0: user_input[CONF_CUSTOM_V_0],
                        CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                        CONF_AWAY_TIMEOUT: user_input[CONF_AWAY_TIMEOUT],
                        CONF_MAX_CONCURRENT_BLE: user_input[CONF_MAX_CONCURRENT_BLE],
                        CONF_HISTORY_SYNC: user_input[CONF_HISTORY_SYNC],
                    },
                )

        discovered_options: dict[str, str] = {}
        configured_macs = {
            entry.data.get(CONF_MAC, "").upper()
            for entry in self._async_current_entries()
        }

        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            addr = info.address.upper()
            if addr in configured_macs:
                continue
            name = info.name or ""
            if name.startswith("BM6") or addr.startswith("3C:AB:72:"):
                discovered_options[addr] = f"{name or 'BM6'} ({addr}) [RSSI: {info.rssi} dBm]"

        schema_dict: dict[Any, Any] = {}
        if discovered_options and not self._discovered_mac:
            schema_dict[vol.Required(CONF_MAC)] = vol.In(discovered_options)
        elif self._discovered_mac:
            schema_dict[vol.Required(CONF_MAC, default=self._discovered_mac)] = str
        else:
            schema_dict[vol.Required(CONF_MAC)] = str

        schema_dict[vol.Required(CONF_NAME)] = str
        schema_dict[vol.Required(CONF_BATTERY_TYPE, default=DEFAULT_BATTERY_TYPE)] = vol.In(
            BATTERY_TYPE_OPTIONS
        )
        schema_dict[vol.Required(CONF_SOC_MODE, default=DEFAULT_SOC_MODE)] = vol.In(
            SOC_MODE_OPTIONS
        )
        schema_dict[vol.Required(CONF_CUSTOM_V_100, default=DEFAULT_CUSTOM_V_100)] = vol.All(
            vol.Coerce(float), vol.Range(min=12.0, max=15.0)
        )
        schema_dict[vol.Required(CONF_CUSTOM_V_0, default=DEFAULT_CUSTOM_V_0)] = vol.All(
            vol.Coerce(float), vol.Range(min=10.0, max=13.5)
        )
        schema_dict[vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL)] = vol.All(
            vol.Coerce(int), vol.Range(min=15, max=3600)
        )
        schema_dict[vol.Required(CONF_AWAY_TIMEOUT, default=DEFAULT_AWAY_TIMEOUT)] = vol.All(
            vol.Coerce(int), vol.Range(min=60, max=7200)
        )
        schema_dict[vol.Required(CONF_MAX_CONCURRENT_BLE, default=DEFAULT_MAX_CONCURRENT_BLE)] = vol.All(
            vol.Coerce(int), vol.Range(min=1, max=3)
        )
        schema_dict[vol.Required(CONF_HISTORY_SYNC, default=DEFAULT_HISTORY_SYNC)] = bool

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(schema_dict),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Reconfigure an existing vehicle (e.g. replace BM6 hardware MAC while preserving history)."""
        entry = self._get_reconfigure_entry()
        old_mac = str(entry.data[CONF_MAC]).upper()
        old_name = str(entry.data[CONF_NAME])
        errors: dict[str, str] = {}

        if user_input is not None:
            new_mac = _normalize_mac(user_input[CONF_MAC])
            new_name = str(user_input.get(CONF_NAME, old_name)).strip() or old_name

            if not _MAC_RE.match(new_mac):
                errors[CONF_MAC] = "invalid_mac"
            else:
                other_macs = {
                    str(e.data.get(CONF_MAC, "")).upper()
                    for e in self._async_current_entries()
                    if e.entry_id != entry.entry_id
                }
                if new_mac in other_macs:
                    errors[CONF_MAC] = "already_configured"
                else:
                    await async_migrate_vehicle_mac(
                        self.hass, entry, old_mac, new_mac, new_name
                    )
                    self.hass.config_entries.async_update_entry(
                        entry,
                        unique_id=new_mac,
                        title=new_name,
                        data={**entry.data, CONF_MAC: new_mac, CONF_NAME: new_name},
                    )
                    await self.hass.config_entries.async_reload(entry.entry_id)
                    return self.async_abort(reason="reconfigure_successful")

        other_configured_macs = {
            str(e.data.get(CONF_MAC, "")).upper()
            for e in self._async_current_entries()
            if e.entry_id != entry.entry_id
        }
        select_options: list[selector.SelectOptionDict] = [
            selector.SelectOptionDict(
                value=old_mac,
                label=f"Current: {old_mac}",
            )
        ]
        seen = {old_mac}
        for info in bluetooth.async_discovered_service_info(self.hass, connectable=True):
            addr = info.address.upper()
            if addr in other_configured_macs or addr in seen:
                continue
            name = info.name or ""
            if name.startswith("BM6") or addr.startswith("3C:AB:72:"):
                seen.add(addr)
                select_options.append(
                    selector.SelectOptionDict(
                        value=addr,
                        label=f"{name or 'BM6'} ({addr}) [RSSI: {info.rssi} dBm]",
                    )
                )

        mac_selector = selector.SelectSelector(
            selector.SelectSelectorConfig(
                options=select_options,
                custom_value=True,
                mode=selector.SelectSelectorMode.DROPDOWN,
            )
        )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_MAC, default=old_mac): mac_selector,
                    vol.Required(CONF_NAME, default=old_name): str,
                }
            ),
            description_placeholders={"name": old_name, "mac": old_mac},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BM6ProOptionsFlow(config_entry)


class BM6ProOptionsFlow(OptionsFlow):
    """Options flow to adjust chemistry, polling intervals and BLE concurrency."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self._entry.options
        data = self._entry.data
        cur_type = opts.get(CONF_BATTERY_TYPE, data.get(CONF_BATTERY_TYPE, DEFAULT_BATTERY_TYPE))
        cur_soc = opts.get(CONF_SOC_MODE, data.get(CONF_SOC_MODE, DEFAULT_SOC_MODE))
        cur_v100 = opts.get(CONF_CUSTOM_V_100, data.get(CONF_CUSTOM_V_100, DEFAULT_CUSTOM_V_100))
        cur_v0 = opts.get(CONF_CUSTOM_V_0, data.get(CONF_CUSTOM_V_0, DEFAULT_CUSTOM_V_0))
        cur_interval = opts.get(CONF_SCAN_INTERVAL, data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        cur_away = opts.get(CONF_AWAY_TIMEOUT, data.get(CONF_AWAY_TIMEOUT, DEFAULT_AWAY_TIMEOUT))
        cur_conc = opts.get(CONF_MAX_CONCURRENT_BLE, data.get(CONF_MAX_CONCURRENT_BLE, DEFAULT_MAX_CONCURRENT_BLE))
        cur_hist = opts.get(CONF_HISTORY_SYNC, data.get(CONF_HISTORY_SYNC, DEFAULT_HISTORY_SYNC))
        cur_rec = opts.get(CONF_HISTORY_RECONCILE_HOURS, data.get(CONF_HISTORY_RECONCILE_HOURS, DEFAULT_HISTORY_RECONCILE_HOURS))
        cur_raw = opts.get(CONF_RAW_HISTORY_DUMP, data.get(CONF_RAW_HISTORY_DUMP, DEFAULT_RAW_HISTORY_DUMP))
        cur_alerts = opts.get(CONF_ALERTS_ENABLED, data.get(CONF_ALERTS_ENABLED, DEFAULT_ALERTS_ENABLED))
        cur_alert_lvl = opts.get(CONF_ALERT_ADVISORY_LEVEL, data.get(CONF_ALERT_ADVISORY_LEVEL, DEFAULT_ALERT_ADVISORY_LEVEL))
        cur_alert_crank = opts.get(CONF_ALERT_CRANKING, data.get(CONF_ALERT_CRANKING, DEFAULT_ALERT_CRANKING))
        cur_alert_ble = opts.get(CONF_ALERT_BLE_HEALTH, data.get(CONF_ALERT_BLE_HEALTH, DEFAULT_ALERT_BLE_HEALTH))
        cur_alert_cd = opts.get(CONF_ALERT_COOLDOWN_HOURS, data.get(CONF_ALERT_COOLDOWN_HOURS, DEFAULT_ALERT_COOLDOWN_HOURS))
        cur_alert_notify = opts.get(CONF_ALERT_NOTIFY_SERVICE, data.get(CONF_ALERT_NOTIFY_SERVICE, DEFAULT_ALERT_NOTIFY_SERVICE))

        return self.async_show_form(
            step_id="init",
            description_placeholders={
                "name": str(data.get(CONF_NAME, self._entry.title)),
                "mac": str(data.get(CONF_MAC, "")).upper(),
            },
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_BATTERY_TYPE, default=cur_type): vol.In(
                        BATTERY_TYPE_OPTIONS
                    ),
                    vol.Required(CONF_SOC_MODE, default=cur_soc): vol.In(
                        SOC_MODE_OPTIONS
                    ),
                    vol.Required(CONF_CUSTOM_V_100, default=cur_v100): vol.All(
                        vol.Coerce(float), vol.Range(min=12.0, max=15.0)
                    ),
                    vol.Required(CONF_CUSTOM_V_0, default=cur_v0): vol.All(
                        vol.Coerce(float), vol.Range(min=10.0, max=13.5)
                    ),
                    vol.Required(CONF_SCAN_INTERVAL, default=cur_interval): vol.All(
                        vol.Coerce(int), vol.Range(min=15, max=3600)
                    ),
                    vol.Required(CONF_AWAY_TIMEOUT, default=cur_away): vol.All(
                        vol.Coerce(int), vol.Range(min=60, max=7200)
                    ),
                    vol.Required(CONF_MAX_CONCURRENT_BLE, default=cur_conc): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=3)
                    ),
                    vol.Required(CONF_HISTORY_SYNC, default=cur_hist): bool,
                    vol.Required(CONF_HISTORY_RECONCILE_HOURS, default=cur_rec): vol.All(
                        vol.Coerce(int), vol.Range(min=0, max=24)
                    ),
                    vol.Required(CONF_RAW_HISTORY_DUMP, default=cur_raw): bool,
                    vol.Required(CONF_ALERTS_ENABLED, default=cur_alerts): bool,
                    vol.Required(CONF_ALERT_ADVISORY_LEVEL, default=cur_alert_lvl): vol.In(
                        ALERT_ADVISORY_LEVEL_OPTIONS
                    ),
                    vol.Required(CONF_ALERT_CRANKING, default=cur_alert_crank): bool,
                    vol.Required(CONF_ALERT_BLE_HEALTH, default=cur_alert_ble): bool,
                    vol.Required(CONF_ALERT_COOLDOWN_HOURS, default=cur_alert_cd): vol.All(
                        vol.Coerce(int), vol.Range(min=1, max=168)
                    ),
                    vol.Optional(CONF_ALERT_NOTIFY_SERVICE, default=cur_alert_notify): str,
                }
            ),
        )
