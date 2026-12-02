"""Config Flow and Options Flow for BM6 Pro Battery Monitor."""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult

from .const import (
    BATTERY_TYPE_AGM,
    BATTERY_TYPE_CUSTOM,
    BATTERY_TYPE_EFB,
    BATTERY_TYPE_GEL,
    BATTERY_TYPE_LEAD_ACID,
    BATTERY_TYPE_LITHIUM,
    CONF_AWAY_TIMEOUT,
    CONF_BATTERY_TYPE,
    CONF_CUSTOM_V_0,
    CONF_CUSTOM_V_100,
    CONF_HISTORY_SYNC,
    CONF_MAC,
    CONF_MAX_CONCURRENT_BLE,
    CONF_NAME,
    CONF_OFFLINE_MODE,
    CONF_SCAN_INTERVAL,
    CONF_SOC_MODE,
    DEFAULT_AWAY_TIMEOUT,
    DEFAULT_BATTERY_TYPE,
    DEFAULT_CUSTOM_V_0,
    DEFAULT_CUSTOM_V_100,
    DEFAULT_HISTORY_SYNC,
    DEFAULT_MAX_CONCURRENT_BLE,
    DEFAULT_OFFLINE_MODE,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOC_MODE,
    DOMAIN,
    OFFLINE_MODE_HOLD,
    OFFLINE_MODE_UNAVAILABLE,
    SOC_MODE_DEVICE,
    SOC_MODE_VOLTAGE,
)

BATTERY_TYPE_OPTIONS = {
    BATTERY_TYPE_LEAD_ACID: "Standard Lead-Acid 12V (threshold 12.25 V)",
    BATTERY_TYPE_AGM: "AGM Battery (threshold 12.40 V)",
    BATTERY_TYPE_EFB: "EFB Battery (threshold 12.30 V)",
    BATTERY_TYPE_GEL: "GEL Battery (threshold 12.40 V)",
    BATTERY_TYPE_LITHIUM: "Lithium LiFePO4 12V (threshold 12.80 V)",
    BATTERY_TYPE_CUSTOM: "Custom Battery Curve",
}

SOC_MODE_OPTIONS = {
    SOC_MODE_DEVICE: "Smart Power Algorithm (BM6 Device Native)",
    SOC_MODE_VOLTAGE: "Voltage-Mapped Power (Direct Voltage Curve)",
}

OFFLINE_MODE_OPTIONS = {
    OFFLINE_MODE_HOLD: "Hold last valid value (Recommended)",
    OFFLINE_MODE_UNAVAILABLE: "Show Unavailable while away",
}


class BM6ProConfigFlow(ConfigFlow, domain=DOMAIN):
    """Initial UI configuration wizard."""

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
            mac = user_input[CONF_MAC].strip().upper()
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
                    CONF_OFFLINE_MODE: user_input[CONF_OFFLINE_MODE],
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
        schema_dict[vol.Required(CONF_OFFLINE_MODE, default=DEFAULT_OFFLINE_MODE)] = vol.In(
            OFFLINE_MODE_OPTIONS
        )
        schema_dict[vol.Required(CONF_HISTORY_SYNC, default=DEFAULT_HISTORY_SYNC)] = bool

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(schema_dict),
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
        cur_mode = opts.get(CONF_OFFLINE_MODE, data.get(CONF_OFFLINE_MODE, DEFAULT_OFFLINE_MODE))
        cur_hist = opts.get(CONF_HISTORY_SYNC, data.get(CONF_HISTORY_SYNC, DEFAULT_HISTORY_SYNC))

        return self.async_show_form(
            step_id="init",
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
                    vol.Required(CONF_OFFLINE_MODE, default=cur_mode): vol.In(
                        OFFLINE_MODE_OPTIONS
                    ),
                    vol.Required(CONF_HISTORY_SYNC, default=cur_hist): bool,
                }
            ),
        )
