"""Opt-in local Daikin settings. Never turn a remembered setting into a power command."""

import asyncio
import logging
from dataclasses import dataclass
from datetime import timedelta

from aiohttp import ClientError
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import EntityCategory, UnitOfFrequency
from homeassistant.core import callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)
from pyhems import ClientStoppedError, GetAbortedError

from . import daikin
from .const import DOMAIN
from .discovery import DiscoveryError

_LOGGER = logging.getLogger(__name__)
_ERRORS = (
    ClientError,
    HomeAssistantError,
    TimeoutError,
    OSError,
    KeyError,
    TypeError,
    ValueError,
    AttributeError,
    DiscoveryError,
    ClientStoppedError,
    GetAbortedError,
)
_KEYS = (
    "heat_humidity",
    "auto_humidity",
    "humidify_target",
    "ventilation",
    "vertical",
    "horizontal",
)


@dataclass(frozen=True)
class Setting:
    """A set of valid commands derived from the device's current memory."""

    current: str
    options: dict[str, dict[str, str]]
    fields: dict[str, str]

    def changes(self, option):
        return {k: v for k, v in self.options[option].items() if self.fields[k] != v}


_VANES = {
    "0300": ("20", "21"),
    "0100": ("07", "08"),
    "0200": ("05", "06"),
    "0500": ("22", "23"),
    "0000": ("24", "25"),
    "0800": ("29", "2A"),
}


def settings(fields):
    """Return only known settings. Preserve memory when turning a feature off."""
    found = {}

    def add(key, options):
        matching = [
            k
            for k, values in options.items()
            if all(fields.get(name) == val for name, val in values.items())
        ]
        if len(matching) == 1:
            found[key] = Setting(matching[0], options, fields)

    add(
        "auto_humidity",
        {
            name: {"2F": val}
            for name, val in [
                ("off", "00"),
                ("lower", "04"),
                ("normal", "02"),
                ("higher", "03"),
            ]
        },
    )
    for key, level, flag in [
        ("heat_humidity", "2C", "2D"),
        ("humidify_target", "32", "33"),
    ]:
        if fields.get(level) not in ("08", "09", "0A"):
            continue
        options = {
            f"rh_{index * 5}": {level: f"{index:02X}", flag: "01"}
            for index in range(8, 11)
        }
        options["continuous"] = {flag: "06"}
        if key == "heat_humidity":
            options["off"] = {flag: "00"}
        add(key, options)
    if fields.get("1C") in ("01", "02"):
        add(
            "ventilation",
            {
                "off": {"36": "00"},
                "auto": {"36": "01", "1C": "02"},
                "strong": {"36": "01", "1C": "01"},
            },
        )
    if pair := _VANES.get(fields.get("01")):
        for key, leaf, width, start, count in [
            ("vertical", pair[0], 8, 1, 6),
            ("horizontal", pair[1], 6, 10, 5),
        ]:
            codes = {f"position_{i + 1}": start + i for i in range(count)}
            codes["swing"] = 15
            if key != "vertical" or fields["01"] != "0000":
                codes["auto"] = 16
            add(
                key,
                {
                    name: {leaf: f"{code:02X}".ljust(width, "0")}
                    for name, code in codes.items()
                },
            )
    return found


def _failure():
    return HomeAssistantError(
        translation_domain=DOMAIN, translation_key="daikin_setting_unconfirmed"
    )


def parse(reply):
    """Whitelist the two verified Japanese models and their value encodings."""
    tree = reply["pc"]
    if (
        reply["fr"] != daikin._TARGET
        or tree["pn"] != "dgc_status"
        or daikin._child(tree, "data_model_code")["pv"] != 26
    ):
        raise _failure()
    indoor = daikin._child(tree, "e_1002")
    raw = daikin._child(daikin._child(indoor, "e_A001"), "p_01")["pv"]
    model = bytes.fromhex(raw)[::-1].rstrip(b"\x00")
    if model not in (b"F223ATRS-W", b"F563ATRP-W"):
        raise _failure()
    group = daikin._child(indoor, "e_3001")["pch"]
    fields = {}
    metadata = {}
    for leaf in group:
        name = leaf["pn"]
        if not name.startswith("p_") or len(name) != 4 or name[2:] in metadata:
            raise _failure()
        value = leaf.get("pv")
        metadata[name[2:]] = leaf.get("md") or {}
        if isinstance(value, str) and leaf.get("pt") == 2:
            fields[name[2:]] = value
    for k, mx in {
        "2F": "1D",
        "2D": "63",
        "33": "42",
        "1C": "06",
        "36": "01",
        "2C": "0A",
        "32": "0A",
    }.items():
        md = metadata.get(k, {})
        if (
            not isinstance(md, dict)
            or md.get("mx") != mx
            or (k in ("2C", "32") and (md.get("mi") != "08" or md.get("st") != 5))
        ):
            fields.pop(k, None)
    if fields.get("01") not in _VANES:
        raise _failure()
    vertical, horizontal = _VANES[fields["01"]]
    masks = {
        "05": "7F805900",
        "07": "7F805500",
        "20": "7F805100",
        "22": "7F805900",
        "24": "7F805800",
        "29": "7F805100",
    }
    for code in (vertical, horizontal):
        md = metadata.get(code, {})
        if not isinstance(md, dict) or md.get("mx") != masks.get(code, "7FFF01"):
            fields.pop(code, None)
    return fields


async def read(runtime, node, address):
    if runtime.client.address(node.node_id) != address:
        raise _failure()
    result = await daikin._request(
        async_get_clientsession(runtime.coordinator.hass),
        address,
        {"op": 2, "to": daikin._TARGET + "?filter=pv,pt,md"},
    )
    if runtime.client.address(node.node_id) != address:
        raise _failure()
    return parse(result)


async def validate_selection(entry, user_input):
    """Probe newly selected units before suppressing any legacy control."""
    selected = set(user_input.get(daikin.CONF_EXTENDED, ())) - set(
        entry.data.get(daikin.CONF_EXTENDED, ())
    )
    if not selected:
        return True
    try:
        runtime = entry.runtime_data
        for key in selected:
            node = runtime.coordinator.data[key]
            if not daikin.candidate(node):
                return False
            async with asyncio.timeout(8), runtime.coordinator.control_locks[key]:
                address = await daikin.verified_address(runtime.client, node)
                supported = settings(await read(runtime, node, address))
                if not {"heat_humidity", "auto_humidity"}.issubset(supported):
                    return False
    except _ERRORS:
        return False
    return True


_OUTDOOR = "/dsiot/edge/adr_0200.dgc_status"
_METRICS = ("compressor_status", "compressor_frequency")


def compressor(reply):
    """Decode only the documented run flag and little-endian Hz, not thermistor guesses."""
    if (
        reply["fr"] != _OUTDOOR
        or reply["pc"]["pn"] != "dgc_status"
        or daikin._child(reply["pc"], "data_model_code")["pv"] != 26
    ):
        return {}
    group = daikin._child(daikin._child(reply["pc"], "e_1003"), "e_2006")
    values = {}
    for k, field, mx in [
        ("compressor_status", "p_01", "01"),
        ("compressor_frequency", "p_04", "FF00"),
    ]:
        candidates = [leaf for leaf in group["pch"] if leaf["pn"] == field]
        if len(candidates) != 1:
            continue
        leaf = candidates[0]
        md = leaf.get("md") or {}
        raw = leaf.get("pv")
        if (
            leaf.get("pt") != 3
            or md.get("st") != 1
            or md.get("mx") != mx
            or not isinstance(raw, str)
        ):
            continue
        if field == "p_01" and raw in ("00", "01"):
            values[k] = "running" if raw == "01" else "stopped"
        elif (
            field == "p_04"
            and len(raw) == 4
            and raw[2:] == "00"
            and all(c in "0123456789ABCDEFabcdef" for c in raw)
        ):
            values[k] = int(raw[:2], 16)
    return values


class CompressorSensor(CoordinatorEntity, SensorEntity):
    """Diagnostic values reported by the outdoor unit."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self.key = key
        device = coordinator.node.device_key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device)})
        self._attr_unique_id = f"{device}-dsiot-{key}"
        self._attr_translation_key = f"dsiot_{key}"
        if key == "compressor_status":
            self._attr_device_class = SensorDeviceClass.ENUM
            self._attr_options = ["stopped", "running"]
        else:
            self._attr_device_class = SensorDeviceClass.FREQUENCY
            self._attr_native_unit_of_measurement = UnitOfFrequency.HERTZ

    @property
    def available(self):
        return super().available and self.key in self.coordinator.data

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)


class MemoryCoordinator(DataUpdateCoordinator):
    """One shared, independent read per selected unit. Never assume HTTP writes applied."""

    def __init__(self, entry, node, *, outdoor):
        self.outdoor = outdoor
        self.runtime = entry.runtime_data
        self.node = node
        self.lock = self.runtime.coordinator.control_locks[node.device_key]
        super().__init__(
            self.runtime.coordinator.hass,
            _LOGGER,
            config_entry=entry,
            name="daikin_outdoor" if outdoor else "daikin_memory",
            update_interval=timedelta(seconds=60),
            always_update=False,
        )
        # Keep HA's initial None: even an empty first result must notify listeners.

    async def _async_update_data(self):
        try:
            async with self.lock, asyncio.timeout(8):
                address = await daikin.verified_address(self.runtime.client, self.node)
                if self.outdoor:
                    response = await daikin._request(
                        async_get_clientsession(self.hass),
                        address,
                        {"op": 2, "to": _OUTDOOR + "?filter=pv,pt,md"},
                    )
                    if self.runtime.client.address(self.node.node_id) != address:
                        raise _failure()
                    return compressor(response)
                return await read(self.runtime, self.node, address)
        except _ERRORS as exc:
            raise UpdateFailed("Daikin settings could not be verified") from exc

    def _active(self):
        entry = self.config_entry
        return (
            not self._shutdown_requested
            and not self.hass.is_stopping
            and entry.state is ConfigEntryState.LOADED
            and entry.runtime_data is self.runtime
            and daikin.extended(self.runtime.coordinator, self.node)
        )

    async def select(self, key, option):
        if not self._active():
            raise _failure()
        # Let HA cancel and drain the transaction on unload, not the service caller.
        task = self.config_entry.async_create_background_task(
            self.hass, self._select(key, option), "Apply Daikin setting"
        )
        try:
            await task
        except asyncio.CancelledError as exc:
            if asyncio.current_task().cancelling():
                raise
            raise _failure() from exc

    async def _select(self, key, option):
        async with self.lock:
            if not self._active():
                raise _failure()
            try:
                async with asyncio.timeout(12):
                    await self._apply(key, option)
            except _ERRORS as exc:
                if self._active():
                    self.async_set_update_error(
                        UpdateFailed("Unconfirmed Daikin setting")
                    )
                raise _failure() from exc

    async def _apply(self, key, option):
        client = self.runtime.client
        address = await daikin.verified_address(client, self.node)
        before = await read(self.runtime, self.node, address)
        if key in ("vertical", "horizontal") and self.data.get("01") != before["01"]:
            raise _failure()
        delta = settings(before)[key].changes(option)
        if not delta:
            self.async_set_updated_data(before)
            return
        # No power, operating mode, temperature or other mode's settings.
        tree = {
            "pn": "e_3001",
            "pch": [{"pn": "p_" + k, "pv": v} for k, v in delta.items()],
        }
        for part in ("e_1002", "dgc_status"):
            tree = {"pn": part, "pch": [tree]}
        if not self._active() or client.address(self.node.node_id) != address:
            raise _failure()
        await daikin._request(
            async_get_clientsession(self.hass),
            address,
            {"op": 3, "to": daikin._TARGET, "pc": tree},
        )
        matches = 0
        for delay in (0.35, 0.8, 1.1):
            await asyncio.sleep(delay)
            after = await read(self.runtime, self.node, address)
            if after["01"] != before["01"]:
                raise _failure()
            if (
                all(after.get(k) == v for k, v in delta.items())
                and settings(after)[key].current == option
            ):
                matches += 1
                if matches == 2:
                    self.async_set_updated_data(after)
                    return
            else:
                matches = 0
        raise _failure()


class DaikinSetting(CoordinatorEntity, SelectEntity):
    """One explicit setting on the existing air conditioner, never a second climate."""

    _attr_has_entity_name = True

    def __init__(self, coordinator, key):
        super().__init__(coordinator)
        self.key = key
        device = coordinator.node.device_key
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, device)})
        self._attr_unique_id = f"{device}-dsiot-{key}"
        self._attr_translation_key = f"dsiot_{key}"

    @property
    def available(self):
        return super().available and self.key in settings(self.coordinator.data)

    @property
    def current_option(self):
        item = settings(self.coordinator.data).get(self.key)
        return item.current if item else None

    @property
    def options(self):
        item = settings(self.coordinator.data).get(self.key)
        return list(item.options) if item else []

    async def async_select_option(self, option):
        await self.coordinator.select(self.key, option)


def setup(entry, add_entities, *, outdoor=False):
    """Hide only replaced controls, respecting user overrides; undo on opt-out."""
    main = entry.runtime_data.coordinator
    selected = set(entry.data.get(daikin.CONF_EXTENDED, ()))
    keys = _METRICS if outdoor else _KEYS
    platform = "sensor" if outdoor else "select"
    entity_class = CompressorSensor if outdoor else DaikinSetting
    registry = er.async_get(main.hass)
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        if item.platform != DOMAIN or item.hidden_by == er.RegistryEntryHider.USER:
            continue
        key, sep, feature = item.unique_id.partition("-dsiot-")
        if sep and feature in keys:
            if key in selected:
                # Only a successful capability read may restore a hidden entity.
                continue
            hide = True
        elif not outdoor and item.translation_key in (
            "class_0130_epc_c1",
            "class_0130_epc_c4",
        ):
            hide = item.unique_id.rsplit("-", 1)[0] in selected
        else:
            continue
        if hide != (item.hidden_by == er.RegistryEntryHider.INTEGRATION):
            registry.async_update_entity(
                item.entity_id,
                hidden_by=er.RegistryEntryHider.INTEGRATION if hide else None,
            )
    if not selected:
        return
    seen = set()

    @callback
    def discover():
        for key in (selected & main.data.keys()) - seen:
            node = main.data[key]
            if not daikin.extended(main, node):
                continue
            seen.add(key)
            reader = MemoryCoordinator(entry, node, outdoor=outdoor)
            created = set()

            @callback
            def add_settings(reader=reader, created=created):
                if not reader.last_update_success:
                    return
                supported = (
                    reader.data.keys() if outdoor else settings(reader.data).keys()
                )
                for k in keys:
                    uid = f"{reader.node.device_key}-dsiot-{k}"
                    eid = registry.async_get_entity_id(platform, DOMAIN, uid)
                    item = registry.async_get(eid) if eid else None
                    if item and item.hidden_by != er.RegistryEntryHider.USER:
                        hidden = (
                            None
                            if k in supported
                            else er.RegistryEntryHider.INTEGRATION
                        )
                        if item.hidden_by != hidden:
                            registry.async_update_entity(eid, hidden_by=hidden)
                new = supported - created
                if new:
                    created.update(new)
                    add_entities([entity_class(reader, k) for k in sorted(new)])

            entry.async_on_unload(reader.async_add_listener(add_settings))
            entry.async_create_task(
                main.hass, reader.async_refresh(), "Read Daikin preferences"
            )

    entry.async_on_unload(main.async_add_listener(discover))
    discover()
