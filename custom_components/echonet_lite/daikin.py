"""Optional, device-scoped indoor Quiet for single-unit Daikin LAN adapters."""

import asyncio
from ipaddress import IPv4Address, IPv4Network

from aiohttp import ClientError
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pyhems import EOJ, EPC, ESV, ClientStoppedError, GetAbortedError, NodeState

from .const import DOMAIN, EPC_FAN_SPEED
from .discovery import DiscoveryError

CONF_QUIET = "daikin_quiet"
CONF_EXTENDED = "daikin_extended"


def extended(coordinator, node):
    """Never extend unrelated nodes or infer consent from Quiet alone."""
    return candidate(node) and node.device_key in coordinator.config_entry.data.get(
        CONF_EXTENDED, ()
    )


def quiet_enabled(coordinator, node):
    """Either explicit selection permits indoor Quiet on a compatible unit."""
    data = coordinator.config_entry.data
    return candidate(node) and (
        node.device_key in data.get(CONF_QUIET, ())
        or node.device_key in data.get(CONF_EXTENDED, ())
    )


_TARGET = "/dsiot/edge/adr_0100.dgc_status"
_LAN = tuple(
    IPv4Network(net) for net in ("192.168.0.0/16", "172.16.0.0/12", "10.0.0.0/8")
)
# Independent fan memories; never guess the dry or humidifier setting.
_FAN = {"0100": "p_0A", "0200": "p_09", "0300": "p_26", "0000": "p_28"}


def candidate(node: NodeState) -> bool:
    """Limit opt-in to room air conditioners with readable and writable airflow."""
    return (
        node.manufacturer_code == 8
        and node.eoj == EOJ(0x013001)
        and EPC_FAN_SPEED in node.get_epcs
        and EPC_FAN_SPEED in node.set_epcs
    )


def _error():
    return HomeAssistantError(
        translation_domain=DOMAIN, translation_key="daikin_unconfirmed"
    )


def _child(parent, name):
    (child,) = [v for v in parent["pch"] if v["pn"] == name]
    return child


async def _request(session, address, request):
    async with session.post(
        f"http://{address}/dsiot/multireq",
        json={"requests": [request]},
        allow_redirects=False,
    ) as response:
        if response.status != 200:
            raise _error()
        (result,) = (await response.json(content_type=None))["responses"]
        if result["rsc"] != (2000 if request["op"] == 2 else 2004):
            raise _error()
        return result


async def _status(session, address):
    reply = await _request(
        session, address, {"op": 2, "to": _TARGET + "?filter=pv,pt,md"}
    )
    tree = reply["pc"]
    if tree["pn"] != "dgc_status":
        raise _error()
    ac = _child(_child(tree, "e_1002"), "e_3001")
    field = _FAN[_child(ac, "p_01")["pv"]]
    value = _child(ac, field)["pv"]
    if value not in ("0A00", "0B00", "0300", "0400", "0500", "0600", "0700"):
        raise _error()
    return field, value


async def _confirm(manager, node, expected):
    for delay in (0.1, 0.4, 0.8):
        await asyncio.sleep(delay)
        got = await manager.poll_device(
            node.device_key, [EPC_FAN_SPEED], request_timeout=1.0
        )
        if (
            got is not None
            and got.esv == ESV.GET_RES
            and len(got.properties) == 1
            and got.properties[0].epc == EPC_FAN_SPEED
            and got.properties[0].edt == expected
        ):
            return
    raise _error()


async def set_standard(coordinator, node, prop):
    """Use ECHONET for ordinary fan settings; never cache the requested value on ACK."""
    client = coordinator.config_entry.runtime_data.client
    try:
        async with asyncio.timeout(12):
            result = await client.set_properties(node.node_id, node.eoj, [prop])
            if not result.sent or EPC_FAN_SPEED not in result.accepted_epcs:
                raise _error()
            await _confirm(coordinator.device_manager, node, prop.edt)
    except (TimeoutError, OSError, ClientStoppedError, GetAbortedError) as exc:
        raise _error() from exc


async def verified_address(client, node):
    """Resolve a single matched Daikin unit before contacting an HTTP endpoint."""
    address = client.address(node.node_id)
    if not address or not any(IPv4Address(address) in net for net in _LAN):
        raise _error()
    profile = await client.async_read_profile(address)
    # Discovery tolerates truncated counts and deduplicates instances.
    (identity,) = [
        p.edt for p in profile.frame.properties if p.epc == EPC.IDENTIFICATION_NUMBER
    ]
    (instances,) = [
        p.edt for p in profile.frame.properties if p.epc == EPC.SELF_NODE_INSTANCE_LIST
    ]
    if (
        profile.device_keys != {node.device_key}
        or identity.hex() != node.node_id
        or instances != b"\x01\x01\x30\x01"
    ):
        raise _error()
    if address != client.address(node.node_id):
        raise _error()
    return address


def _quiet_runtime(coordinator, node):
    entry = coordinator.config_entry
    if (
        coordinator._shutdown_requested
        or coordinator.hass.is_stopping
        or entry.state is not ConfigEntryState.LOADED
        or entry.runtime_data.coordinator is not coordinator
        or not quiet_enabled(coordinator, node)
    ):
        raise _error()
    return entry.runtime_data


async def set_quiet(coordinator, node):
    """Let HA cancel the entire transaction on unload, including any lock wait."""
    runtime = _quiet_runtime(coordinator, node)
    task = coordinator.config_entry.async_create_background_task(
        coordinator.hass, _apply_quiet(coordinator, node, runtime), "Apply Daikin Quiet"
    )
    try:
        await task
    except asyncio.CancelledError as exc:
        if asyncio.current_task().cancelling():
            raise
        raise _error() from exc


async def _apply_quiet(coordinator, node, runtime):
    """Write only the active mode's fan memory, without an optimistic cache update."""
    client = runtime.client
    try:
        async with coordinator.control_locks[node.device_key], asyncio.timeout(12):
            if _quiet_runtime(coordinator, node) is not runtime:
                raise _error()
            address = await verified_address(client, node)
            session = async_get_clientsession(coordinator.hass)
            field, value = await _status(session, address)
            if (
                _quiet_runtime(coordinator, node) is not runtime
                or client.address(node.node_id) != address
            ):
                raise _error()
            if value != "0B00":
                tree = {"pn": field, "pv": "0B00"}
                for key in ("e_3001", "e_1002", "dgc_status"):
                    tree = {"pn": key, "pch": [tree]}
                await _request(session, address, {"op": 3, "to": _TARGET, "pc": tree})
            for delay in (0.25, 0.6, 1.2):
                await asyncio.sleep(delay)
                current, actual = await _status(session, address)
                if current != field or client.address(node.node_id) != address:
                    raise _error()
                if actual == "0B00":
                    await _confirm(coordinator.device_manager, node, b"\x31")
                    return
            raise _error()
    except (
        TimeoutError,
        ClientError,
        OSError,
        ValueError,
        KeyError,
        TypeError,
        DiscoveryError,
        ClientStoppedError,
        GetAbortedError,
    ) as exc:
        raise _error() from exc
