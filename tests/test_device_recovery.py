"""Exercise the integration in HA with simulated ECHONET Lite datagrams."""

import asyncio
import socket
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from homeassistant import config_entries, loader
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pyhems import (
    ECHONET_MULTICAST,
    ECHONET_PORT,
    EOJ,
    EPC,
    ESV,
    NODE_PROFILE_INSTANCE,
    Frame,
    Property,
)
from pytest_homeassistant.common import MockConfigEntry, async_test_home_assistant

from custom_components.echonet_lite import discovery, recovery
from custom_components.echonet_lite.const import DOMAIN

AC = EOJ(0x013001)
HEATER = EOJ(0x026B01)
LIGHT = EOJ(0x029001)


@dataclass
class Appliance:
    """A minimal ECHONET Lite node with controllable network and object state."""

    ip: str
    uid: bytes
    objects: dict[EOJ, dict[int, bytes]]
    multicast: bool = True
    online: bool = True
    single_profile_epc: bool = False
    max_object_epcs: int | None = None
    writes: list[tuple[EOJ, int, bytes]] = field(default_factory=list)

    @property
    def node_id(self):
        return self.uid.hex()

    def key(self, eoj):
        return f"{self.node_id}-{eoj:06x}"

    def reply(self, frame):
        if frame.deoj == NODE_PROFILE_INSTANCE:
            if self.single_profile_epc and len(frame.properties) > 1:
                return None
            values = {
                EPC.IDENTIFICATION_NUMBER: self.uid,
                EPC.SELF_NODE_INSTANCE_LIST: bytes([len(self.objects)])
                + b"".join(eoj.to_bytes() for eoj in self.objects),
            }
        elif frame.deoj in self.objects:
            values = self.objects[frame.deoj]
        else:
            return None

        if frame.esv == ESV.GET:
            if (
                frame.deoj != NODE_PROFILE_INSTANCE
                and self.max_object_epcs is not None
                and len(frame.properties) > self.max_object_epcs
            ):
                return None
            props = [Property(p.epc, values.get(p.epc, b"")) for p in frame.properties]
            code = ESV.GET_RES if all(p.edt for p in props) else ESV.GET_SNA
        elif frame.esv == ESV.INF_REQ:
            props = [Property(p.epc) for p in frame.properties]
            code = ESV.INF_SNA
        elif frame.esv == ESV.SETC:
            props = [Property(p.epc) for p in frame.properties]
            for prop in frame.properties:
                values[prop.epc] = prop.edt
                self.writes.append((frame.deoj, prop.epc, prop.edt))
            code = ESV.SET_RES
        else:
            return None
        return Frame(frame.deoj, frame.seoj, code, frame.tid, props)


class SimulatedNetwork:
    """Replace only the socket, retaining pyhems wire encoding and event handling."""

    def __init__(self):
        self.devices = []
        self.sent = []
        self.receive = None

    async def open(self, _interface, receive, *, error_callback):
        self.receive = receive
        return self

    def close(self):
        self.receive = None

    def send(self, data, address):
        frame = Frame.decode(data)
        self.sent.append((address, frame))
        for device in self.devices:
            if not device.online or not (
                (address == ECHONET_MULTICAST and device.multicast)
                or address == device.ip
            ):
                continue
            if reply := device.reply(frame):
                asyncio.get_running_loop().call_soon(
                    self.receive, reply.encode(), (device.ip, ECHONET_PORT)
                )


def device(ip, number, *, eoj=AC, multicast=True):
    if eoj == AC:
        properties = {
            0x80: b"\x30",
            0xA0: b"\x41",
            0xA3: b"\x31",
            0xB0: b"\x42",
            0xB3: b"\x18",
            0xBA: b"\x32",
            0xBB: b"\x19",
        }
        write = [0x80, 0xA0, 0xA3, 0xB0, 0xB3]
    elif eoj == HEATER:
        properties = {0x80: b"\x30", 0xB0: b"\x41", 0xB3: b"\x3b", 0xB8: b"\x37"}
        write = [0x80, 0xB0, 0xB3]
    else:
        properties = {0x80: b"\x30", 0xB0: b"\x55"}
        write = [0x80, 0xB0]
    properties.update(
        {
            0x8A: bytes.fromhex("000001"),
            0x9D: b"\x00",
            0x9E: bytes([len(write), *write]),
            0x9F: bytes([len(properties) + 1, *properties, 0x8A]),
        }
    )
    return Appliance(ip, b"\xfe" + bytes([number]) * 16, {eoj: properties}, multicast)


@pytest.fixture
def hass_config_dir(tmp_path):
    """Use an isolated config directory containing only the integration under test."""
    (tmp_path / "custom_components").symlink_to(
        Path(__file__).resolve().parents[1] / "custom_components",
        target_is_directory=True,
    )
    return str(tmp_path)


@pytest.fixture
def lan(monkeypatch):
    network = SimulatedNetwork()
    monkeypatch.setattr("pyhems.runtime.create_multicast_socket", network.open)
    monkeypatch.setattr(discovery, "SETUP_REQUEST_TIMEOUT", 0.025)
    monkeypatch.setattr(recovery, "RETRY_START", 15)
    return network


async def until(predicate):
    async with asyncio.timeout(5):
        while not (value := predicate()):
            await asyncio.sleep(0.005)
    return value


async def start(
    hass, *, minor=1, interface="0.0.0.0", entry_id=None, quiet=None, extended=None
):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="HEMS",
        data={
            "interface": interface,
            **({"daikin_quiet": quiet} if quiet else {}),
            **({"daikin_extended": extended} if extended else {}),
        }
        if minor
        else {},
        options={} if minor else {"interface": interface},
        **({"entry_id": entry_id} if entry_id is not None else {}),
        version=1,
        minor_version=minor,
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.LOADED
    entry.runtime_data.property_poller._awaiting_timeout = 0.025
    return entry


async def finish(hass, entry):
    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def manual_add(hass, entry, address):
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["step_id"] == "init"
    return await hass.config_entries.options.async_configure(
        form["flow_id"], {"ip_address": address}
    )


def entity(hass, platform, key):
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, key)


@pytest.mark.asyncio
async def test_auto_and_unicast_manual_discovery(hass, lan):
    ac = device("192.0.2.11", 1)
    heater = device("192.0.2.12", 2, eoj=HEATER, multicast=False)
    heater.single_profile_epc = True
    lan.devices.extend([ac, heater])
    entry = await start(hass)
    try:
        invalid = await manual_add(hass, entry, "224.0.23.0")
        assert invalid["errors"] == {"ip_address": "invalid_ipv4"}
        runtime = entry.runtime_data
        await until(lambda: ac.key(AC) in runtime.coordinator.data)
        assert heater.key(HEATER) not in runtime.coordinator.data
        result = await manual_add(hass, entry, heater.ip)
        assert result["type"] is FlowResultType.CREATE_ENTRY
        duplicate = await manual_add(hass, entry, heater.ip)
        assert duplicate["errors"] == {"base": "already_configured"}
        await hass.async_block_till_done()
        assert set(runtime.coordinator.data) == {ac.key(AC), heater.key(HEATER)}
        assert (
            len(dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id))
            == 2
        )
        assert runtime.recovery.records[ac.node_id].discovery == "automatic"
        assert runtime.recovery.records[heater.node_id].discovery == "manual"

        (heater_state,) = hass.states.async_all("water_heater")
        heater_id = heater_state.entity_id
        await hass.services.async_call(
            "water_heater", "turn_off", {"entity_id": heater_id}, blocking=True
        )
        assert (HEATER, 0x80, b"\x31") in heater.writes
    finally:
        await finish(hass, entry)


@pytest.mark.asyncio
async def test_isolated_poll_failure_backoff_and_manual_reconnect(
    hass, lan, monkeypatch
):
    ac = device("192.0.2.21", 3)
    light = device("192.0.2.22", 4, eoj=LIGHT)
    lan.devices.extend([ac, light])
    entry = await start(hass)
    try:
        runtime = entry.runtime_data
        manager = runtime.coordinator.device_manager
        clock = [1000.0]
        monkeypatch.setattr(recovery, "monotonic", lambda: clock[0])
        await until(lambda: len(manager.data) == 2)
        await hass.async_block_till_done()
        climate = next(state.entity_id for state in hass.states.async_all("climate"))
        reconnect = entity(hass, "button", f"{ac.key(AC)}-reconnect")
        assert reconnect is not None

        ac.online = False
        runtime.property_poller._fire_poll(ac.key(AC), fast=True, normal=True)
        await until(lambda: manager.data[ac.key(AC)].polling_available is False)
        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        assert hass.states.get(climate).state == STATE_UNAVAILABLE
        assert hass.states.get(reconnect).state != STATE_UNAVAILABLE
        assert manager.data[light.key(LIGHT)].polling_available is not False

        retry = runtime.recovery.retries[ac.node_id]
        assert retry.attempts == 1 and retry.next_attempt == 1015
        assert retry.last_failure == "no_response"
        runtime.recovery._tick(None)
        assert ac.node_id not in runtime.recovery._tasks
        clock[0] = retry.next_attempt
        runtime.recovery._tick(None)
        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        assert retry.attempts == 2 and retry.next_attempt == 1045
        for _ in range(10):
            clock[0] = retry.next_attempt
            runtime.recovery._tick(None)
            await until(lambda: ac.node_id not in runtime.recovery._tasks)
        assert retry.next_attempt - clock[0] == recovery.RETRY_MAX

        ac.online = True
        ac.max_object_epcs = 1
        monkeypatch.setattr(recovery, "SETUP_REQUEST_TIMEOUT", 0.025)
        await hass.services.async_call(
            "button", "press", {"entity_id": reconnect}, blocking=True
        )
        assert hass.states.get(climate).state != STATE_UNAVAILABLE
        assert runtime.recovery.diagnostics(ac.key(AC))["last_recovered"]
        assert retry.consecutive_failures == 0
        assert retry.attempts == 13
    finally:
        await finish(hass, entry)


@pytest.mark.asyncio
async def test_address_change_and_registry_preservation(hass, lan):
    ac = device("192.0.2.31", 5)
    lan.devices.append(ac)
    entry = await start(hass, minor=0)
    try:
        assert entry.data == {"interface": "0.0.0.0"}
        assert entry.minor_version == 1
        runtime = entry.runtime_data
        await until(lambda: len(runtime.coordinator.data) == 1)
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        device_registry = dr.async_get(hass)
        climate = next(state.entity_id for state in hass.states.async_all("climate"))
        original = registry.async_get(climate)
        climate = registry.async_update_entity(
            climate, new_entity_id="climate.workshop", name="Workshop AC"
        ).entity_id
        area = ar.async_get(hass).async_create("Workshop")
        device_registry.async_update_device(
            original.device_id, name_by_user="Workshop", area_id=area.id
        )
        sensor = next(
            candidate.entity_id
            for candidate in er.async_entries_for_device(registry, original.device_id)
            if candidate.domain == "sensor"
        )
        registry.async_update_entity(sensor, disabled_by=er.RegistryEntryDisabler.USER)
        original_node = runtime.coordinator.data[ac.key(AC)]

        old_ip = ac.ip
        ac.ip = "192.0.2.32"
        runtime.client.probe_nodes()
        await until(lambda: runtime.recovery.records[ac.node_id].ip == ac.ip)
        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        migrated = registry.async_get(climate)
        assert (migrated.device_id, migrated.unique_id, migrated.name) == (
            original.device_id,
            original.unique_id,
            "Workshop AC",
        )
        updated_device = device_registry.async_get(original.device_id)
        assert (updated_device.name_by_user, updated_device.area_id) == (
            "Workshop",
            area.id,
        )
        assert registry.async_get(sensor).disabled_by is er.RegistryEntryDisabler.USER
        assert runtime.coordinator.data[ac.key(AC)] is original_node
        assert old_ip not in runtime.client._device_addresses
        assert runtime.recovery.diagnostics(ac.key(AC))["previous_ip"] == old_ip

        await hass.services.async_call(
            "climate",
            "set_temperature",
            {"entity_id": climate, "temperature": 25},
            blocking=True,
        )
        assert (AC, 0xB3, b"\x19") in ac.writes
    finally:
        await finish(hass, entry)


@pytest.mark.asyncio
async def test_reload_recovers_saved_unicast_node_and_rejects_reused_ip(
    hass, lan, hass_storage
):
    ac = device("192.0.2.41", 6, multicast=False)
    lan.devices.append(ac)
    entry = await start(hass)
    try:
        assert (await manual_add(hass, entry, ac.ip))[
            "type"
        ] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        climate = next(state.entity_id for state in hass.states.async_all("climate"))
        registry = er.async_get(hass)
        original = registry.async_get(climate)
        old_runtime = entry.runtime_data
        assert await hass.config_entries.async_reload(entry.entry_id)
        runtime = entry.runtime_data
        assert runtime is not old_runtime
        assert (
            hass_storage[runtime.recovery.store.key]["data"][ac.node_id]["ip"] == ac.ip
        )
        await until(lambda: ac.key(AC) in runtime.coordinator.data)
        await hass.async_block_till_done()
        assert registry.async_get(climate).device_id == original.device_id
        assert registry.async_get(climate).unique_id == original.unique_id

        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        replacement = device(ac.ip, 7, multicast=False)
        lan.devices[:] = [replacement]
        with pytest.raises(discovery.DiscoveryError, match="reconnect_failed"):
            await runtime.recovery.async_reconnect(ac.key(AC))
        assert runtime.client.address(ac.node_id) is None
        assert replacement.key(AC) not in runtime.coordinator.data
        assert (
            runtime.recovery.diagnostics(ac.key(AC))["last_failure"]
            == "identity_mismatch"
        )
    finally:
        await finish(hass, entry)


@pytest.mark.asyncio
async def test_automatic_recovery_after_power_cycle(hass, lan, monkeypatch):
    ac = device("192.0.2.51", 8)
    lan.devices.append(ac)
    entry = await start(hass)
    try:
        runtime = entry.runtime_data
        clock = [1000.0]
        monkeypatch.setattr(recovery, "monotonic", lambda: clock[0])
        node = await until(lambda: runtime.coordinator.data.get(ac.key(AC)))
        await hass.async_block_till_done()
        climate = entity(hass, "climate", f"{ac.key(AC)}-climate")
        assert climate

        ac.online = False
        runtime.property_poller._fire_poll(ac.key(AC), fast=True, normal=True)
        await until(lambda: node.polling_available is False)
        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        retry = runtime.recovery.retries[ac.node_id]
        assert retry.last_result == "failed"
        assert sum(address == ECHONET_MULTICAST for address, _ in lan.sent) == 2

        # The device wakes after a long quiet period without a multicast response.
        ac.online = True
        ac.multicast = False
        ac.objects[AC][0xB3] = b"\x1b"
        clock[0] = retry.next_attempt
        runtime.recovery._tick(None)
        await until(lambda: retry.last_result == "success")
        assert runtime.coordinator.data[ac.key(AC)] is node
        assert hass.states.get(climate).attributes["temperature"] == 27
        assert hass.states.get(climate).state != STATE_UNAVAILABLE

        commands = [
            ("turn_off", {}, 0x80, b"\x31"),
            ("turn_on", {}, 0x80, b"\x30"),
            ("set_hvac_mode", {"hvac_mode": "heat"}, 0xB0, b"\x43"),
            ("set_fan_mode", {"fan_mode": "level_2"}, 0xA0, b"\x32"),
            ("set_swing_mode", {"swing_mode": "vertical"}, 0xA3, b"\x41"),
        ]
        for service, data, epc, edt in commands:
            await hass.services.async_call(
                "climate", service, {"entity_id": climate, **data}, blocking=True
            )
            assert (AC, epc, edt) in ac.writes
    finally:
        await finish(hass, entry)


@pytest.mark.asyncio
async def test_udp_cold_start_uses_disk_cache(hass_config_dir, socket_enabled):
    """Restart HA with a real UDP socket and a unicast-only loopback appliance."""
    ac = device("127.0.0.2", 9, multicast=False)

    class SimulatedUDP(asyncio.DatagramProtocol):
        def connection_made(self, transport):
            self.transport = transport

        def datagram_received(self, data, addr):
            if reply := ac.reply(Frame.decode(data)):
                self.transport.sendto(reply.encode(), addr)

    loop = asyncio.get_running_loop()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((ac.ip, ECHONET_PORT))
        transport, _ = await loop.create_datagram_endpoint(SimulatedUDP, sock=sock)
        try:
            async with async_test_home_assistant(
                loop, config_dir=hass_config_dir
            ) as first:
                first.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
                try:
                    entry = await start(first, interface="127.0.0.1")
                    result = await manual_add(first, entry, ac.ip)
                    assert result["type"] is FlowResultType.CREATE_ENTRY
                    assert ac.key(AC) in entry.runtime_data.coordinator.data
                    original_client = entry.runtime_data.client
                    storage_key = entry.runtime_data.recovery.store.key
                    await finish(first, entry)
                finally:
                    await first.async_stop(force=True)
            assert (Path(hass_config_dir) / ".storage" / storage_key).is_file()

            async with async_test_home_assistant(
                loop, config_dir=hass_config_dir
            ) as second:
                second.data.pop(loader.DATA_CUSTOM_COMPONENTS, None)
                try:
                    restarted = await start(
                        second, interface="127.0.0.1", entry_id=entry.entry_id
                    )
                    runtime = restarted.runtime_data
                    assert runtime.client is not original_client
                    await until(lambda: ac.key(AC) in runtime.coordinator.data)
                    assert runtime.client.address(ac.node_id) == ac.ip
                    assert runtime.recovery.records[ac.node_id].discovery == "manual"
                    await finish(second, restarted)
                finally:
                    await second.async_stop(force=True)
        finally:
            transport.close()
            await asyncio.sleep(0)


@pytest.mark.asyncio
async def test_bind_automatically_discovered_ip_and_recover(hass, lan, hass_storage):
    """Show both addresses and retain a verified fallback across reloads."""
    original_ip, moved_ip = "192.0.2.61", "192.0.2.62"
    ac = device(original_ip, 10)
    lan.devices.append(ac)
    key = ac.key(AC)
    entry = await start(hass)
    try:
        runtime = entry.runtime_data
        await until(lambda: key in runtime.coordinator.data)
        await hass.async_block_till_done()
        current = entity(hass, "sensor", f"{key}-device_ip")
        bound = entity(hass, "sensor", f"{key}-bound_ip")
        bind = entity(hass, "button", f"{key}-bind_ip")
        unbind = entity(hass, "button", f"{key}-unbind_ip")
        assert current and bound and bind and unbind
        assert hass.states.get(current).state == original_ip
        assert hass.states.get(bound).state == "unknown"

        await hass.services.async_call(
            "button", "press", {"entity_id": bind}, blocking=True
        )
        await until(lambda: hass.states.get(bound).state == original_ip)
        storage_key = runtime.recovery.store.key
        assert hass_storage[storage_key]["data"][ac.node_id]["bound_ip"] == original_ip

        ac.ip = moved_ip
        runtime.client.probe_nodes()
        await until(lambda: hass.states.get(current).state == moved_ip)
        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        assert hass.states.get(bound).state == original_ip

        assert await hass.config_entries.async_reload(entry.entry_id)
        runtime = entry.runtime_data
        await until(lambda: key in runtime.coordinator.data)
        await until(lambda: ac.node_id not in runtime.recovery._tasks)
        assert runtime.client.address(ac.node_id) == moved_ip
        assert hass.states.get(bound).state == original_ip
        assert er.async_get(hass).async_get(current) is not None

        # A different device takes the last seen address. The bound IP may
        # recover the original device only after its identification is checked.
        ac.ip = original_ip
        ac.multicast = False
        replacement = device(moved_ip, 11, multicast=False)
        lan.devices.append(replacement)
        lan.sent.clear()
        reconnect = entity(hass, "button", f"{key}-reconnect")
        await hass.services.async_call(
            "button", "press", {"entity_id": reconnect}, blocking=True
        )
        await until(lambda: hass.states.get(current).state == original_ip)
        profile_requests = [
            address
            for address, frame in lan.sent
            if frame.deoj == NODE_PROFILE_INSTANCE and frame.esv == ESV.GET
        ]
        assert profile_requests[:2] == [moved_ip, original_ip]
        assert replacement.key(AC) not in runtime.coordinator.data

        await hass.services.async_call(
            "button", "press", {"entity_id": unbind}, blocking=True
        )
        await until(lambda: hass.states.get(bound).state == "unknown")
        assert hass_storage[storage_key]["data"][ac.node_id]["bound_ip"] is None
    finally:
        await finish(hass, entry)


@pytest.mark.asyncio
async def test_automatically_discovered_device_uses_chinese_labels(hass, lan):
    """Load zh-Hans through HA and register a device with localized names."""
    ac = device("192.0.2.71", 12)
    lan.devices.append(ac)
    entry = await start(hass)
    try:
        key = ac.key(AC)
        await until(lambda: key in entry.runtime_data.coordinator.data)
        await hass.async_block_till_done()
        device_registry = dr.async_get(hass)
        original = device_registry.async_get_device_by_identifier(
            (DOMAIN, key), entry.entry_id
        )
        assert original is not None
        assert original.name == "Home air conditioner"
        device_registry.async_update_device(original.id, name_by_user="客厅空调")

        hass.config.language = "zh-Hans"
        assert await hass.config_entries.async_reload(entry.entry_id)
        await until(lambda: key in entry.runtime_data.coordinator.data)
        await hass.async_block_till_done()

        registered = device_registry.async_get_device_by_identifier(
            (DOMAIN, key), entry.entry_id
        )
        assert registered is not None
        assert registered.id == original.id
        assert registered.name == "家用空调"
        assert registered.name_by_user == "客厅空调"
        registry = er.async_get(hass)
        entries = er.async_entries_for_device(registry, registered.id)
        names = {item.original_name for item in entries}
        assert {"室内温度", "设备 IP", "重新连接", "绑定当前 IP"} <= names
    finally:
        await finish(hass, entry)


def daikin_unit():
    ac = device("192.168.250.36", 42)
    ac.objects[AC].update(
        {0x8A: bytes.fromhex("000008"), 0x80: b"1", 0xA0: b"3", 0xB0: b"C"}
    )
    return ac


@pytest.mark.parametrize(
    "scenario",
    [
        "heating",
        "cooling",
        "auto",
        "fan_only",
        "dry",
        "redirect",
        "mismatch",
        "no_change",
        "already_quiet",
        "ip_reused",
        "truncated_d6",
        "trailing_d6",
        "repeated_d6",
        "conflicting_id",
        "duplicate_instance",
        "bad_response",
        "quiet_mask_missing",
        "quiet_wrong_origin",
        "quiet_readonly",
        "quiet_bad_model_code",
        "quiet_bad_mode_mask",
    ],
)
async def test_daikin_quiet_local_write_and_hems_readback(
    hass, lan, monkeypatch, scenario
):
    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    ac = daikin_unit()
    lan.devices.append(ac)
    calls = []
    mode_value, field = {
        "cooling": ("0200", "p_09"),
        "auto": ("0300", "p_26"),
        "fan_only": ("0000", "p_28"),
        "dry": ("0500", "p_0A"),
    }.get(scenario, ("0100", "p_0A"))
    d6 = EPC.SELF_NODE_INSTANCE_LIST
    single = b"\x01" + AC.to_bytes()
    truncated = b"\x02" + AC.to_bytes()
    invalid_profiles = {
        "truncated_d6": [Property(d6, truncated)],
        "trailing_d6": [Property(d6, single + b"\x00")],
        "repeated_d6": [Property(d6, truncated), Property(d6, single)],
        "conflicting_id": [
            Property(EPC.IDENTIFICATION_NUMBER, b"\xfe" + b"z" * 16),
            Property(d6, single),
        ],
        "duplicate_instance": [Property(d6, truncated + AC.to_bytes())],
    }
    if scenario == "already_quiet":
        ac.objects[AC][0xA0] = b"1"

    class Response:
        status = 302 if scenario == "redirect" else 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def json(self, **kwargs):
            if calls[-1]["op"] == 3:
                if scenario not in ("mismatch", "no_change"):
                    ac.objects[AC][0xA0] = b"1"
                return {"responses": [{"rsc": 2004}]}
            if scenario == "bad_response":
                return {"responses": []}
            meta = {"pt": "b", "mi": None, "st": 0}
            mode = {
                "pn": "p_01",
                "pv": mode_value,
                "pt": 2,
                "md": {
                    **meta,
                    "mx": "FFFF" if scenario == "quiet_bad_mode_mask" else "2F00",
                },
            }
            fan = {
                "pn": field,
                "pt": 3 if scenario == "quiet_readonly" else 2,
                "md": {
                    **meta,
                    "mx": "0004" if scenario == "quiet_mask_missing" else "F80C",
                },
                "pv": "0B00"
                if ac.objects[AC][0xA0] == b"1"
                or (scenario == "mismatch" and len(calls) > 1)
                else "0300",
            }
            tree = {
                "pn": "dgc_status",
                "pch": [
                    {
                        "pn": "data_model_code",
                        "pv": 25 if scenario == "quiet_bad_model_code" else 26,
                    },
                    {
                        "pn": "e_1002",
                        "pch": [
                            {
                                "pn": "e_A001",
                                "pch": [
                                    {
                                        "pn": "p_01",
                                        "pt": 3,
                                        "pv": b"TEST-AC"[::-1].hex(),
                                    }
                                ],
                            },
                            {"pn": "e_3001", "pch": [mode, fan]},
                        ],
                    },
                ],
            }
            origin = (
                "wrong"
                if scenario == "quiet_wrong_origin"
                else "/dsiot/edge/adr_0100.dgc_status"
            )
            return {"responses": [{"rsc": 2000, "fr": origin, "pc": tree}]}

    def post(url, *, json, allow_redirects, **kwargs):
        assert url == f"http://{ac.ip}/dsiot/multireq" and not allow_redirects
        (request,) = json["requests"]
        calls.append(request)
        return Response()

    monkeypatch.setattr(
        type(async_get_clientsession(hass)),
        "post",
        lambda self, *args, **kw: post(*args, **kw),
    )
    entry = await start(hass, quiet=[ac.key(AC)])
    try:
        eid = await until(lambda: entity(hass, "climate", f"{ac.key(AC)}-climate"))
        await hass.async_block_till_done()
        if scenario == "ip_reused":
            ac.uid = b"\xfe" + b"z" * 16
        if scenario in invalid_profiles:
            original = ac.reply

            def malformed_profile(frame):
                reply = original(frame)
                if frame.deoj == NODE_PROFILE_INSTANCE:
                    reply.properties = [
                        *invalid_profiles[scenario],
                        Property(EPC.IDENTIFICATION_NUMBER, ac.uid),
                    ]
                return reply

            monkeypatch.setattr(ac, "reply", malformed_profile)
        action = hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": eid, "fan_mode": "level_1"},
            blocking=True,
        )
        if scenario not in ("heating", "cooling", "auto", "fan_only", "already_quiet"):
            with pytest.raises(HomeAssistantError):
                await action
            if scenario in invalid_profiles or scenario == "ip_reused":
                assert not calls
            assert sum(c["op"] == 3 for c in calls) == int(
                scenario in ("mismatch", "no_change")
            )
            assert not ac.writes
            assert hass.states.get(eid).attributes["fan_mode"] == "level_3"
            return
        await action
        assert not ac.writes
        writes = [c for c in calls if c["op"] == 3]
        if scenario == "already_quiet":
            assert not writes
            return
        leaf = {"pn": field, "pv": "0B00"}
        for name in ("e_3001", "e_1002", "dgc_status"):
            leaf = {"pn": name, "pch": [leaf]}
        assert writes == [
            {"op": 3, "to": "/dsiot/edge/adr_0100.dgc_status", "pc": leaf}
        ]
        assert calls[-1]["op"] == 2
        await until(
            lambda: hass.states.get(eid).attributes.get("fan_mode") == "level_1"
        )
        assert hass.states.get(eid).state == "off"
        assert er.async_get(hass).async_get(eid).translation_key == "daikin_climate"
    finally:
        await finish(hass, entry)


@pytest.mark.parametrize("consent", ["quiet", "extended"])
@pytest.mark.parametrize("event", ["opt_out", "unloading", "unload", "unchanged"])
async def test_daikin_quiet_lifecycle(hass, lan, monkeypatch, consent, event):
    from homeassistant.exceptions import HomeAssistantError

    from custom_components.echonet_lite import daikin

    ac = daikin_unit()
    lan.devices.append(ac)
    started = asyncio.Event()
    release = asyncio.Event()
    finished = asyncio.Event()
    writes = []

    async def status(session, address):
        started.set()
        try:
            await release.wait()
        finally:
            finished.set()
        return "p_0A", "0B00" if writes else "0300", "F563ATRP-W"

    async def request(session, address, request):
        if request["op"] == 3:
            writes.append(request)
            ac.objects[AC][0xA0] = b"1"
        return {}

    monkeypatch.setattr(daikin, "_status", status)
    monkeypatch.setattr(daikin, "_request", request)
    entry = await start(hass, **{consent: [ac.key(AC)]})
    try:
        eid = await until(lambda: entity(hass, "climate", f"{ac.key(AC)}-climate"))
        await hass.async_block_till_done()
        caller = asyncio.create_task(
            hass.services.async_call(
                "climate",
                "set_fan_mode",
                {"entity_id": eid, "fan_mode": "level_1"},
                blocking=True,
            )
        )
        try:
            async with asyncio.timeout(3):
                await started.wait()
                if event == "opt_out":
                    hass.config_entries.async_update_entry(
                        entry, data={**entry.data, f"daikin_{consent}": []}
                    )
                    await entry.runtime_data.client.stop()
                elif event in ("unloading", "unload"):
                    if event == "unloading":
                        entry.async_on_unload(entry.async_on_state_change(release.set))
                    assert await hass.config_entries.async_unload(entry.entry_id)
                    assert finished.is_set()
        finally:
            release.set()
            (outcome,) = await asyncio.gather(caller, return_exceptions=True)
        assert not ac.writes
        if event == "unchanged":
            assert outcome is None and len(writes) == 1
        else:
            assert not writes
            assert isinstance(outcome, HomeAssistantError)
    finally:
        await finish(hass, entry)


@pytest.mark.parametrize(
    ("service", "data", "expected"),
    [
        ("set_hvac_mode", {"hvac_mode": "cool"}, (AC, 0xB0, b"B")),
        ("set_hvac_mode", {"hvac_mode": "off"}, (AC, 0x80, b"1")),
        ("turn_on", {}, (AC, 0x80, b"0")),
        ("turn_off", {}, (AC, 0x80, b"1")),
    ],
)
async def test_daikin_mode_waits_for_quiet_readback(
    hass, lan, monkeypatch, service, data, expected
):
    from custom_components.echonet_lite import daikin

    ac = daikin_unit()
    lan.devices.append(ac)
    writing = asyncio.Event()

    async def status(session, address):
        return "p_0A", "0B00" if writing.is_set() else "0300", "F563ATRP-W"

    async def write(session, address, request):
        writing.set()
        ac.objects[AC][0xA0] = b"1"

    monkeypatch.setattr(daikin, "_status", status)
    monkeypatch.setattr(daikin, "_request", write)
    entry = await start(hass, quiet=[ac.key(AC)])
    try:
        eid = await until(lambda: entity(hass, "climate", f"{ac.key(AC)}-climate"))
        await hass.async_block_till_done()
        lan.sent.clear()

        async def change_mode():
            await writing.wait()
            await hass.services.async_call(
                "climate", service, {"entity_id": eid, **data}, blocking=True
            )

        async with asyncio.timeout(5), asyncio.TaskGroup() as tasks:
            tasks.create_task(change_mode())
            await hass.services.async_call(
                "climate",
                "set_fan_mode",
                {"entity_id": eid, "fan_mode": "level_1"},
                blocking=True,
            )
        assert expected in ac.writes
        commands = [f for _, f in lan.sent if f.deoj == AC]
        assert commands[0].esv == ESV.GET
        assert commands[0].properties == [Property(0xA0)]
    finally:
        await finish(hass, entry)


async def test_daikin_reconfigure_is_opt_in(hass, lan, monkeypatch):
    from unittest.mock import AsyncMock

    from custom_components.echonet_lite import config_flow

    monkeypatch.setattr(config_flow, "check_interface", AsyncMock())
    from custom_components.echonet_lite import daikin_controls, daikin_profile

    memory = daikin_profile.Memory(
        {"01": "0100", "0A": "0300"}, {"0A": "F80C"}, "TEST-AC", {}
    )
    monkeypatch.setattr(daikin_controls, "read", AsyncMock(return_value=memory))
    ac = daikin_unit()
    lan.devices.append(ac)
    entry = await start(hass)
    try:
        eid = await until(lambda: entity(hass, "climate", f"{ac.key(AC)}-climate"))
        await hass.async_block_till_done()
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": eid, "fan_mode": "level_1"},
            blocking=True,
        )
        assert ac.writes == [(AC, 0xA0, b"1")]
        form = await entry.start_reconfigure_flow(hass)
        assert "daikin_quiet" in form["data_schema"].schema
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {"interface": "0.0.0.0", "daikin_quiet": [ac.key(AC)]}
        )
        assert (
            result["type"] == FlowResultType.ABORT
            and result["reason"] == "reconfigure_successful"
        )
        await hass.async_block_till_done()
        assert entry.data["daikin_quiet"] == [ac.key(AC)]
        await until(
            lambda: hass.states.get(eid) and hass.states.get(eid).state == "off"
        )
        assert er.async_get(hass).async_get(eid).translation_key == "daikin_climate"
    finally:
        await finish(hass, entry)


@pytest.mark.parametrize(
    ("selection", "full_humidity", "expected"),
    [
        ("legacy", False, True),
        ("partial", True, False),
        ("new", True, True),
        ("quiet_only", True, False),
    ],
)
async def test_daikin_quiet_humidity_decision(
    hass, lan, monkeypatch, selection, full_humidity, expected
):
    from unittest.mock import AsyncMock

    from custom_components.echonet_lite import daikin, daikin_controls, daikin_profile

    ac = daikin_unit()
    key = ac.key(AC)
    lan.devices.append(ac)
    fields = {"01": "0100", "0A": "0300"}
    if full_humidity:
        fields.update({"2F": "02", "2C": "0A", "2D": "00"})
    memory = daikin_profile.Memory(fields, {"0A": "F80C"}, "F563ATRP-W", {})
    monkeypatch.setattr(daikin_controls, "read", AsyncMock(return_value=memory))
    entry = await start(hass)
    try:
        await until(lambda: entity(hass, "climate", f"{key}-climate"))
        if selection in ("legacy", "partial"):
            data = {**entry.data, "daikin_extended": [key]}
            if selection == "partial":
                data["daikin_profiles"] = {
                    key: {"model": memory.model, "quiet": False, "humidity": False}
                }
            hass.config_entries.async_update_entry(entry, data=data)
            assert daikin.replaces_humidity(entry.data, key) is expected

        choices = {
            "daikin_extended": [] if selection == "quiet_only" else [key],
            "daikin_quiet": [key],
        }
        profiles = await daikin_controls.validate_selection(entry, choices)
        assert profiles is not None and profiles[key]["quiet"]
        updated = {**entry.data, **choices, "daikin_profiles": profiles}
        assert daikin.replaces_humidity(updated, key) is expected
        assert profiles[key]["humidity"] is expected
    finally:
        await finish(hass, entry)


@pytest.mark.parametrize(
    ("requested", "expected"),
    [("level_3", b"3"), ("level_8", b"7"), ("level_2", b"3"), ("auto", b"A")],
)
async def test_daikin_standard_fan_uses_hems_get(hass, lan, requested, expected):
    ac = daikin_unit()
    lan.devices.append(ac)
    entry = await start(hass, quiet=[ac.key(AC)])
    try:
        eid = await until(lambda: entity(hass, "climate", f"{ac.key(AC)}-climate"))
        await hass.async_block_till_done()
        lan.sent.clear()
        await hass.services.async_call(
            "climate",
            "set_fan_mode",
            {"entity_id": eid, "fan_mode": requested},
            blocking=True,
        )
        assert ac.writes == [(AC, 0xA0, expected)]
        assert any(
            f.esv == ESV.GET and [p.epc for p in f.properties] == [0xA0]
            for _, f in lan.sent
        )
    finally:
        await finish(hass, entry)


@pytest.mark.parametrize("scenario", ["unchanged", "duplicate", "sna"])
async def test_daikin_ack_requires_valid_readback(hass, lan, monkeypatch, scenario):
    from homeassistant.exceptions import HomeAssistantError

    ac = daikin_unit()
    lan.devices.append(ac)
    entry = await start(hass, quiet=[ac.key(AC)])
    try:
        eid = await until(lambda: entity(hass, "climate", f"{ac.key(AC)}-climate"))
        await hass.async_block_till_done()
        original = ac.reply

        def invalid_readback(frame):
            result = original(frame)
            if scenario == "unchanged":
                ac.objects[AC][0xA0] = b"3"
            elif frame.esv == ESV.GET and frame.properties == [Property(0xA0)]:
                if scenario == "duplicate":
                    result.properties.append(Property(0xA0, b"3"))
                else:
                    result.esv = ESV.GET_SNA
            return result

        monkeypatch.setattr(ac, "reply", invalid_readback)
        with pytest.raises(HomeAssistantError):
            await hass.services.async_call(
                "climate",
                "set_fan_mode",
                {"entity_id": eid, "fan_mode": "level_5"},
                blocking=True,
            )
        if scenario == "unchanged":
            assert hass.states.get(eid).attributes["fan_mode"] == "level_3"
        assert len(ac.writes) == 1
    finally:
        await finish(hass, entry)


@pytest.mark.parametrize(
    "scenario",
    [
        "normal",
        "ack_only",
        "ip_reused",
        "unsupported",
        "mode_changed",
        "reverted",
        "vane_missing",
        "no_ventilation",
        "bad_mask",
        "unload_during_read",
        "unload_blocked_read",
        "opt_out_during_read",
        "empty_outdoor",
        "vanes_only",
        "ventilation_only",
        "diagnostics_only",
        "model_changed",
        "schema_changed",
        "unknown_controls",
        "no_fan",
        "quiet_only_invalid",
        "quiet_only_valid",
    ],
)
async def test_combined_daikin(hass, lan, monkeypatch, scenario):
    from unittest.mock import AsyncMock

    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from custom_components.echonet_lite import config_flow

    monkeypatch.setattr(config_flow, "check_interface", AsyncMock())
    ac = daikin_unit()
    props = ac.objects[AC]
    props.update({0xC1: b"B", 0xC4: b"5", 0xB0: b"A"})
    for epc in (0x9E, 0x9F):
        props[epc] = bytes([props[epc][0] + 2]) + props[epc][1:] + bytes([0xC1, 0xC4])
    lan.devices.append(ac)
    fields = {
        "01": "0300",
        "2F": "02",
        "2D": "00",
        "2C": "0A",
        "32": "0A",
        "33": "06",
        "1C": "02",
        "36": "01",
        "20": "10000000",
        "21": "0B0000",
        "07": "04000000",
        "08": "010000",
    }
    masks = {
        "2F": "1D",
        "2D": "63",
        "33": "42",
        "1C": "06",
        "36": "01",
        "20": "7F805100",
        "21": "7FFF01",
        "07": "7F805500",
        "08": "7FFF01",
    }
    calls = []
    writes = []
    if scenario == "no_fan":
        for code in (0x9E, 0x9F):
            props[code] = bytes([props[code][0] - 1]) + props[code][1:].replace(
                b"\xa0", b""
            )
        del props[0xA0]
    partial = scenario in {
        "vanes_only",
        "ventilation_only",
        "diagnostics_only",
        "unknown_controls",
        "no_fan",
        "quiet_only_invalid",
        "quiet_only_valid",
    }
    if partial:
        allowed = {"vanes_only": {"20"}, "ventilation_only": {"36", "1C"}}.get(
            scenario, set()
        )
        fields = {k: v for k, v in fields.items() if k in allowed or k == "01"}
    if scenario == "no_fan":
        fields["20"] = "10000000"
    if scenario == "quiet_only_valid":
        fields["26"] = "0A00"
        masks["26"] = "000C"
    model_name = "TEST-AC" if partial else "F563ATRP-W"
    masks["01"] = "2F00" if partial else "2F01"
    if not partial:
        fields["26"] = "0A00"
        masks["26"] = "000C"
    outdoor_result = (
        "valid"
        if scenario in ("normal", "empty_outdoor", "diagnostics_only")
        else "error"
    )

    class Response:
        status = 200

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            pass

        async def json(self, **kwargs):
            req = calls[-1]
            path = "/dsiot/edge/adr_0100.dgc_status"
            if req["op"] == 3:
                assert req["to"] == path
                tree = req["pc"]
                for name in ["dgc_status", "e_1002"]:
                    assert tree["pn"] == name
                    (tree,) = tree["pch"]
                assert tree["pn"] == "e_3001"
                diff = {n["pn"][2:]: n["pv"] for n in tree["pch"]}
                assert not {"01", "02", "03", "1F"} & diff.keys()
                writes.append(diff)
                if scenario != "ack_only":
                    fields.update(diff)
                return {"responses": [{"fr": path, "rsc": 2004}]}
            outdoor = path.replace("0100", "0200")
            if req == {"op": 2, "to": outdoor + "?filter=pv,pt,md"}:
                if outdoor_result == "error":
                    return {"responses": [{"fr": outdoor, "rsc": 4041}]}
                leaves = [
                    {"pn": "p_01", "pt": 3, "pv": "01", "md": {"st": 1, "mx": "01"}},
                    {
                        "pn": "p_04",
                        "pt": 3,
                        "pv": "2A00",
                        "md": {"st": 1, "mx": "FF00"},
                    },
                ]
                if outdoor_result == "empty":
                    leaves = []
                root = {
                    "pn": "dgc_status",
                    "pch": [
                        {"pn": "data_model_code", "pv": 26},
                        {"pn": "e_1003", "pch": [{"pn": "e_2006", "pch": leaves}]},
                    ],
                }
                return {"responses": [{"fr": outdoor, "rsc": 2000, "pc": root}]}
            assert req == {"op": 2, "to": path + "?filter=pv,pt,md"}
            mode = [
                {
                    "pn": "p_" + k,
                    "pv": v,
                    "pt": 2,
                    "md": {"pt": "b", "st": 0, "mi": None, "mx": masks.get(k)},
                }
                for k, v in fields.items()
            ]
            if scenario == "no_ventilation":
                mode = [leaf for leaf in mode if leaf["pn"] != "p_1C"]
            if scenario == "reverted" and writes:
                fields["20"] = "10000000"
            for leaf in mode:
                if leaf["pn"] in ("p_2C", "p_32"):
                    leaf["md"] = {"pt": "b", "mi": "08", "mx": "0A", "st": 5}
                if leaf["pn"] == "p_36":
                    leaf["md"].update(mi="00", st=1)
            model = model_name if scenario != "unsupported" else ""
            info = {
                "pn": "e_A001",
                "pch": [{"pn": "p_01", "pv": model.encode()[::-1].hex()}],
            }
            indoor = {"pn": "e_1002", "pch": [info, {"pn": "e_3001", "pch": mode}]}
            pc = {
                "pn": "dgc_status",
                "pch": [indoor, {"pn": "data_model_code", "pv": 26}],
            }
            return {"responses": [{"fr": path, "rsc": 2000, "pc": pc}]}

    def post(self, url, *, json, allow_redirects):
        assert url == f"http://{ac.ip}/dsiot/multireq" and not allow_redirects
        (q,) = json["requests"]
        calls.append(q)
        return Response()

    monkeypatch.setattr(type(async_get_clientsession(hass)), "post", post)
    key = ac.key(AC)
    entry = await start(hass)
    try:
        climate = await until(lambda: entity(hass, "climate", key + "-climate"))
        await hass.async_block_till_done()
        legacy = [
            entity(hass, "switch", key + "-c1"),
            entity(hass, "select", key + "-c4"),
        ]
        assert all(legacy) and not calls

        async def configure(keys):
            form = await entry.start_reconfigure_flow(hass)
            assert "daikin_extended" in form["data_schema"].schema
            result = await hass.config_entries.flow.async_configure(
                form["flow_id"], {"interface": "0.0.0.0", "daikin_extended": keys}
            )
            await hass.async_block_till_done()
            return result

        if scenario in ("quiet_only_valid", "quiet_only_invalid"):
            form = await entry.start_reconfigure_flow(hass)
            result = await hass.config_entries.flow.async_configure(
                form["flow_id"], {"interface": "0.0.0.0", "daikin_quiet": [key]}
            )
            await hass.async_block_till_done()
            if scenario == "quiet_only_invalid":
                assert result["errors"]["base"] == "daikin_unsupported"
                assert not entry.data.get("daikin_quiet")
            else:
                assert result["reason"] == "reconfigure_successful"
                assert entry.data["daikin_profiles"][key]["quiet"]
                assert not entry.data.get("daikin_extended")
            assert not writes and not ac.writes
            return
        result = await configure([key])
        if scenario in ("unsupported", "unknown_controls"):
            assert (
                result["errors"]["base"] == "daikin_unsupported"
                and not writes
                and not entry.data.get("daikin_extended")
            )
            return
        assert result["reason"] == "reconfigure_successful"
        assert entity(hass, "climate", key + "-climate") == climate
        registry = er.async_get(hass)
        if not partial:
            assert all(
                registry.async_get(x).hidden_by == er.RegistryEntryHider.INTEGRATION
                for x in legacy
            )

        def picker(name):
            return entity(hass, "select", key + "-dsiot-" + name)

        async def choose(name, value):
            await hass.services.async_call(
                "select",
                "select_option",
                {"entity_id": picker(name), "option": value},
                blocking=True,
            )

        if partial:
            await hass.async_block_till_done()
            assert all(registry.async_get(x).hidden_by is None for x in legacy)
            await until(
                lambda: all(
                    hass.states.get(x) and hass.states.get(x).state != STATE_UNAVAILABLE
                    for x in legacy
                )
            )
            assert not picker("auto_humidity") and not picker("heat_humidity")
            assert registry.async_get(climate).translation_key == "climate"
            if scenario == "diagnostics_only":
                await until(
                    lambda: entity(hass, "sensor", key + "-dsiot-compressor_frequency")
                )
                assert not writes and not picker("vertical")
            elif scenario in ("vanes_only", "no_fan"):
                await until(
                    lambda: picker("vertical") and hass.states.get(picker("vertical"))
                )
                assert not picker("horizontal") and not picker("ventilation")
                await choose("vertical", "position_4")
                assert writes == [{"20": "04000000"}]
            else:
                await until(
                    lambda: (
                        picker("ventilation") and hass.states.get(picker("ventilation"))
                    )
                )
                await choose("ventilation", "off")
                assert writes == [{"36": "00"}]
            assert not ac.writes
            assert (await configure([]))["reason"] == "reconfigure_successful"
            return
        await until(
            lambda: picker("auto_humidity") and hass.states.get(picker("auto_humidity"))
        )
        assert hass.states.get(picker("auto_humidity")).state == "normal"
        assert hass.states.get(picker("heat_humidity")).state == "off"
        if scenario in (
            "unload_during_read",
            "unload_blocked_read",
            "opt_out_during_read",
        ):
            started = asyncio.Event()
            release = asyncio.Event()
            cancelled = asyncio.Event()
            original_json = Response.json

            async def delayed_read(self, **kwargs):
                if calls[-1]["op"] == 2 and "adr_0100" in calls[-1]["to"]:
                    started.set()
                    try:
                        await release.wait()
                    except asyncio.CancelledError:
                        cancelled.set()
                        raise
                return await original_json(self, **kwargs)

            monkeypatch.setattr(Response, "json", delayed_read)
            caller = asyncio.create_task(choose("auto_humidity", "higher"))
            try:
                async with asyncio.timeout(3):
                    await started.wait()
                    if scenario == "opt_out_during_read":
                        hass.config_entries.async_update_entry(
                            entry, data={**entry.data, "daikin_extended": []}
                        )
                    else:
                        if scenario == "unload_during_read":
                            # Resume at UNLOAD_IN_PROGRESS, before the client stops.
                            entry.async_on_unload(
                                entry.async_on_state_change(release.set)
                            )
                        assert await hass.config_entries.async_unload(entry.entry_id)
                        if scenario == "unload_blocked_read":
                            assert cancelled.is_set()
            finally:
                release.set()
                (outcome,) = await asyncio.gather(caller, return_exceptions=True)
            assert not any(call["op"] == 3 for call in calls)
            assert isinstance(outcome, HomeAssistantError)
            return
        if scenario in ("normal", "empty_outdoor"):
            freq = await until(
                lambda: entity(hass, "sensor", key + "-dsiot-compressor_frequency")
            )
            await hass.async_block_till_done()
            running = entity(hass, "sensor", key + "-dsiot-compressor_status")
            assert freq and running
            assert hass.states.get(freq).state == "42"
            assert hass.states.get(freq).attributes["unit_of_measurement"] == "Hz"
            assert hass.states.get(running).state == "running"
            assert (
                registry.async_get(freq).device_id
                == registry.async_get(climate).device_id
            )
            if scenario == "empty_outdoor":
                registry.async_update_entity(
                    running, hidden_by=er.RegistryEntryHider.USER
                )
                for outdoor_result in ("empty", "error", "valid"):
                    calls.clear()
                    assert await hass.config_entries.async_reload(entry.entry_id)
                    await until(lambda: any("adr_0200" in q["to"] for q in calls))
                    await hass.async_block_till_done()
                    assert (
                        registry.async_get(running).hidden_by
                        == er.RegistryEntryHider.USER
                    )
                    if outdoor_result == "valid":
                        assert registry.async_get(freq).hidden_by is None
                        assert hass.states.get(freq).state == "42"
                    else:
                        assert (
                            registry.async_get(freq).hidden_by
                            == er.RegistryEntryHider.INTEGRATION
                        )
                return
        else:
            assert not entity(hass, "sensor", key + "-dsiot-compressor_frequency")
        if scenario == "no_ventilation":
            assert not picker("ventilation")
            await choose("auto_humidity", "higher")
            assert writes == [{"2F": "03"}]
            return
        if scenario == "vane_missing":
            fields["01"] = "0100"
            await choose("auto_humidity", "higher")
            await hass.async_block_till_done()
            assert (
                registry.async_get(picker("horizontal")).hidden_by
                == er.RegistryEntryHider.INTEGRATION
            )
            fields["01"] = "0300"
            await choose("auto_humidity", "normal")
            await hass.async_block_till_done()
            assert registry.async_get(picker("horizontal")).hidden_by is None
            return
        if scenario != "normal":
            if scenario == "model_changed":
                model_name = "OTHER"
            if scenario == "schema_changed":
                masks["20"] = "3F808100"
            if scenario == "bad_mask":
                masks["20"] = "00000100"
            if scenario == "ip_reused":
                ac.uid = b"\xfe" + b"q" * 16
            if scenario == "mode_changed":
                fields["01"] = "0100"
            with pytest.raises(HomeAssistantError):
                await choose("vertical", "position_3")
            assert writes == (
                [{"20": "03000000"}] if scenario in ("ack_only", "reverted") else []
            )
            assert hass.states.get(picker("vertical")).state != "position_3"
            return
        for name, option, expected in [
            ("auto_humidity", "higher", {"2F": "03"}),
            ("heat_humidity", "rh_45", {"2C": "09", "2D": "01"}),
            ("humidify_target", "rh_50", {"33": "01"}),
            ("ventilation", "strong", {"1C": "01"}),
            ("vertical", "position_4", {"20": "04000000"}),
            ("horizontal", "position_3", {"21": "0C0000"}),
        ]:
            await choose(name, option)
            assert writes[-1] == expected
            assert hass.states.get(picker(name)).state == option
        assert not ac.writes
        assert (await configure([]))["reason"] == "reconfigure_successful"
        assert all(registry.async_get(x).hidden_by is None for x in legacy)
        await until(
            lambda: all(
                hass.states.get(x) is not None
                and hass.states.get(x).state != STATE_UNAVAILABLE
                for x in legacy
            )
        )
    finally:
        await finish(hass, entry)
