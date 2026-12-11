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


async def start(hass, *, minor=1, interface="0.0.0.0", entry_id=None):
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="HEMS",
        data={"interface": interface} if minor else {},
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
