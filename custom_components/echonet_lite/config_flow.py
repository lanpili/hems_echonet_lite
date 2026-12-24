"""Config flow for the HEMS Echonet Lite integration."""

import logging
from collections.abc import Mapping
from ipaddress import IPv4Address
from typing import Any, override

from homeassistant import config_entries
from homeassistant.components import network
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
from probatio import Optional, Required, Schema
from pyhems import check_interface

from . import daikin, daikin_controls
from .const import CONF_INTERFACE, DEFAULT_INTERFACE, DOMAIN
from .discovery import DiscoveryError
from .runtime import EchonetLiteConfigEntry

_LOGGER = logging.getLogger(__name__)


class EchonetLiteConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ECHONET Lite.

    ConfigFlow handles network interface selection only.
    """

    VERSION = 1
    MINOR_VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: EchonetLiteConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Expose manual discovery from the configured integration."""
        return EchonetLiteOptionsFlow()

    @override
    async def async_step_user(
        self, user_input: Mapping[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle the initial step (UI setup)."""
        return await self._async_handle_interface_step("user", user_input)

    async def async_step_reconfigure(
        self, user_input: Mapping[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Handle reconfiguration of the network interface."""
        return await self._async_handle_interface_step("reconfigure", user_input)

    async def _async_handle_interface_step(
        self, step_id: str, user_input: Mapping[str, Any] | None
    ) -> config_entries.ConfigFlowResult:
        """Handle interface selection for both user and reconfigure steps."""
        entry = self._get_reconfigure_entry() if step_id == "reconfigure" else None
        current_interface = (
            entry.data.get(CONF_INTERFACE, DEFAULT_INTERFACE)
            if entry
            else DEFAULT_INTERFACE
        )

        interface_options = await _async_get_interface_options(self.hass)
        # Ensure the currently configured interface is always present in the
        # dropdown so reconfigure cannot lose or invalidate the existing value.
        if not any(opt["value"] == current_interface for opt in interface_options):
            interface_options.append(
                SelectOptionDict(
                    value=current_interface,
                    label=f"Configured ({current_interface})",
                )
            )
        errors: dict[str, str] = {}

        if user_input is not None:
            # ``SelectSelector(mode=DROPDOWN)`` already restricts ``interface``
            # to one of ``interface_options``, so no further validation of the
            # value itself is needed; we only verify the multicast socket can
            # be opened on the selected interface.
            interface = user_input.get(CONF_INTERFACE, DEFAULT_INTERFACE)

            if error := await self._async_test_multicast(interface):
                errors["base"] = error
            elif (
                entry
                and (
                    profiles := await daikin_controls.validate_selection(
                        entry, user_input
                    )
                )
                is None
            ):
                errors["base"] = "daikin_unsupported"
            else:
                if entry:
                    user_input = {**user_input, daikin.CONF_PROFILES: profiles}
                return self._async_finish_interface_step(entry, interface, user_input)

        fields = {
            Optional(CONF_INTERFACE, default=current_interface): (
                SelectSelector(
                    SelectSelectorConfig(
                        options=interface_options,
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            ),
        }
        if entry and entry.state is ConfigEntryState.LOADED:
            saved = entry.data.get(daikin.CONF_QUIET, [])
            combined = entry.data.get(daikin.CONF_EXTENDED, [])
            choices = dict.fromkeys(combined, None)
            quiet_choices = dict.fromkeys(saved, None)
            registry = dr.async_get(self.hass)
            for key, node in entry.runtime_data.coordinator.data.items():
                if not daikin.room_ac(node):
                    continue
                device = registry.async_get_device_by_identifier(
                    (DOMAIN, key), entry.entry_id
                )
                address = entry.runtime_data.client.address(node.node_id) or key
                name = (device.name_by_user or device.name) if device else None
                choices[key] = f"{name} ({address})" if name else address
                if daikin.candidate(node):
                    quiet_choices[key] = choices[key]
            if choices:
                fields[Optional(daikin.CONF_EXTENDED, default=combined)] = (
                    SelectSelector(
                        SelectSelectorConfig(
                            multiple=True,
                            options=[
                                SelectOptionDict(value=k, label=v or k)
                                for k, v in choices.items()
                            ],
                        )
                    )
                )
            if quiet_choices:
                fields[Optional(daikin.CONF_QUIET, default=saved)] = SelectSelector(
                    SelectSelectorConfig(
                        multiple=True,
                        options=[
                            SelectOptionDict(value=key, label=label or key)
                            for key, label in quiet_choices.items()
                        ],
                    )
                )
        return self.async_show_form(
            step_id=step_id, data_schema=Schema(fields), errors=errors
        )

    def _async_finish_interface_step(
        self,
        entry: config_entries.ConfigEntry | None,
        interface: str,
        user_input: Mapping[str, Any],
    ) -> config_entries.ConfigFlowResult:
        """Finish interface step with create or update."""
        if entry is None:
            return self.async_create_entry(
                title="HEMS", data={CONF_INTERFACE: interface}
            )
        # Update interface in data; preserve existing options
        data = {**entry.data, CONF_INTERFACE: interface}
        data[daikin.CONF_PROFILES] = user_input[daikin.CONF_PROFILES]
        if daikin.CONF_EXTENDED in user_input:
            data[daikin.CONF_EXTENDED] = user_input[daikin.CONF_EXTENDED]
        if daikin.CONF_QUIET in user_input:
            data[daikin.CONF_QUIET] = user_input[daikin.CONF_QUIET]
        return self.async_update_reload_and_abort(entry, data=data)

    async def _async_test_multicast(self, interface: str) -> str | None:
        """Test multicast socket can be created. Returns error key or None."""
        try:
            await check_interface(interface)
        except OSError:
            return "cannot_connect"
        return None


class EchonetLiteOptionsFlow(config_entries.OptionsFlow):
    """Discover a device by IPv4 address through the active config entry."""

    async def async_step_init(
        self, user_input: Mapping[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        entry = self.config_entry
        if entry.state is not ConfigEntryState.LOADED:
            return self.async_abort(reason="runtime_unavailable")

        errors: dict[str, str] = {}
        if user_input is not None:
            try:
                address = IPv4Address(user_input["ip_address"].strip())
                if (
                    address.is_multicast
                    or address.is_unspecified
                    or address.is_reserved
                ):
                    raise ValueError
            except ValueError:
                errors["ip_address"] = "invalid_ipv4"
            else:
                try:
                    await entry.runtime_data.recovery.async_add(str(address))
                except DiscoveryError as err:
                    errors["base"] = err.reason
                else:
                    return self.async_create_entry(title="", data=dict(entry.options))

        return self.async_show_form(
            step_id="init",
            data_schema=Schema({Required("ip_address"): str}),
            errors=errors,
        )


async def _async_get_interface_options(hass: HomeAssistant) -> list[SelectOptionDict]:
    """Build interface select options from network adapters."""
    options: list[SelectOptionDict] = [
        {"value": DEFAULT_INTERFACE, "label": f"Auto ({DEFAULT_INTERFACE})"}
    ]

    try:
        adapters = await network.async_get_adapters(hass)
        for adapter in adapters:
            if not adapter["enabled"]:
                continue
            name = adapter.get("name", "unknown")
            options.extend(
                {"value": address, "label": f"{name} ({address})"}
                for ipv4 in adapter.get("ipv4", [])
                if (address := ipv4.get("address")) and address != "127.0.0.1"
            )
    except OSError:
        _LOGGER.debug("Failed to enumerate network adapters")

    return options
