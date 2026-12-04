"""Persist verified node routes and recover individual ECHONET Lite devices."""

import asyncio
import logging
from collections.abc import Callable, Coroutine
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from time import monotonic
from typing import TYPE_CHECKING, Any, Literal, TypeVar

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.dispatcher import (
    async_dispatcher_connect,
    async_dispatcher_send,
)
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from pyhems import (
    EPC,
    AvailabilityChanged,
    ClientStoppedError,
    DeviceAdded,
    DeviceManagerEvent,
    GetAbortedError,
    HemsFrameEvent,
    HemsInstanceListEvent,
    NodeState,
    RuntimeEvent,
)
from pyhems.const import SETUP_REQUEST_TIMEOUT

from .const import DOMAIN
from .discovery import (
    DiscoveryClient,
    DiscoveryDeviceManager,
    DiscoveryError,
    NodeProfile,
    RecoveryPoller,
)

if TYPE_CHECKING:
    from .runtime import EchonetLiteConfigEntry

_LOGGER = logging.getLogger(__name__)
RETRY_START = 15
RETRY_MAX = 600
RETRY_TICK = timedelta(seconds=5)
MULTICAST_INTERVAL = 60
STORE_VERSION = 1
STORE_DELAY = 60
_Result = TypeVar("_Result")


@dataclass(slots=True)
class NodeRecord:
    """The last confirmed connection data for a physical node."""

    ip: str
    last_success: str
    discovery: Literal["automatic", "manual"]
    previous_ip: str | None = None
    address_changed_at: str | None = None
    last_recovered: str | None = None
    bound_ip: str | None = None


@dataclass(slots=True)
class Retry:
    """Runtime retry state and diagnostics for one physical node."""

    attempts: int = 0
    consecutive_failures: int = 0
    next_attempt: float = 0
    last_failure: str | None = None
    last_result: str | None = None


class DeviceRecovery:
    """Manage recovery without changing device or entity registry identities."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: EchonetLiteConfigEntry,
        client: DiscoveryClient,
        manager: DiscoveryDeviceManager,
        poller: RecoveryPoller,
    ) -> None:
        self.hass = hass
        self.entry = entry
        self.client = client
        self.manager = manager
        self.poller = poller
        self.store = Store[dict[str, dict]](
            hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.nodes"
        )
        self.records: dict[str, NodeRecord] = {}
        self.retries: dict[str, Retry] = {}
        self._tasks: dict[str, asyncio.Task] = {}
        self._unsubscribes: list[Callable[[], None]] = []
        self._next_multicast = 0.0
        self._pending_moves: set[str] = set()
        self._save_pending = False
        self._active = False

    async def async_start(self) -> None:
        """Load last known addresses before accepting discovery events."""
        saved = await self.store.async_load()
        for node_id, record in (saved or {}).items():
            try:
                self.records[node_id] = NodeRecord(**record)
            except TypeError, ValueError:
                _LOGGER.debug("Ignoring invalid ECHONET Lite connection record")
        self._unsubscribes = [
            self.client.subscribe(self._runtime_event),
            self.manager.subscribe(self._device_event),
            async_track_time_interval(self.hass, self._tick, RETRY_TICK),
        ]
        self._active = True

    @callback
    def start_saved_probes(self) -> None:
        """Try known addresses as soon as the transport is ready."""
        self._tick(datetime.now(UTC))

    async def async_stop(self) -> None:
        """Stop recovery work and flush connection data before unload."""
        self._active = False
        for unsubscribe in self._unsubscribes:
            unsubscribe()
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        if self._save_pending:
            await self.store.async_save(self._snapshot())

    @callback
    def _snapshot(self) -> dict[str, dict]:
        self._save_pending = False
        return {node_id: asdict(record) for node_id, record in self.records.items()}

    @callback
    def _save(self) -> None:
        if not self._save_pending:
            self._save_pending = True
            self.store.async_delay_save(self._snapshot, STORE_DELAY)

    @callback
    def _observe(
        self, node_id: str, address: str, *, method: Literal["automatic", "manual"]
    ) -> bool:
        """Remember valid traffic and return whether the address changed."""
        now = datetime.now(UTC).isoformat()
        record = self.records.get(node_id)
        if record is None:
            self.records[node_id] = NodeRecord(address, now, method)
            self._save()
            self._notify_addresses(node_id)
            return False

        moved = record.ip != address
        if moved:
            _LOGGER.debug(
                "ECHONET Lite address changed from %s to %s", record.ip, address
            )
            record.previous_ip = record.ip
            record.ip = address
            record.address_changed_at = now
        record.last_success = now
        self._save()
        if moved:
            self._notify_addresses(node_id)
        return moved

    @callback
    def _runtime_event(self, event: RuntimeEvent) -> None:
        if not isinstance(event, (HemsInstanceListEvent, HemsFrameEvent)):
            return
        address = self.client.address(event.node_id)
        if address is None:
            return
        if isinstance(event, HemsInstanceListEvent):
            _LOGGER.debug(
                "ECHONET Lite discovery identified %d objects at %s",
                len(event.instances),
                address,
            )
            if event.node_id in self.records and self._observe(
                event.node_id, address, method="automatic"
            ):
                self._schedule_recovery(event.node_id, immediate=True)
        elif f"{event.node_id}-{event.eoj:06x}" in self.manager.data:
            self._observe(event.node_id, address, method="automatic")

    @callback
    def _device_event(self, event: DeviceManagerEvent) -> None:
        if not isinstance(event, (DeviceAdded, AvailabilityChanged)):
            return
        node = self.manager.data.get(event.device_key)
        if node is None:
            return
        if isinstance(event, AvailabilityChanged) and not event.available:
            retry = self.retries.setdefault(node.node_id, Retry())
            retry.last_failure = "poll_unanswered"
            self._schedule_recovery(node.node_id)
            return
        if address := self.client.address(node.node_id):
            self._observe(node.node_id, address, method="automatic")
            if isinstance(event, AvailabilityChanged) and node.node_id in self.retries:
                self.records[node.node_id].last_recovered = datetime.now(
                    UTC
                ).isoformat()

    @callback
    def _tick(self, _now: datetime) -> None:
        healthy = {
            node.node_id
            for node in self.manager.data.values()
            if node.polling_available is not False
        }
        offline = {
            node.node_id
            for node in self.manager.data.values()
            if node.polling_available is False
        }
        for node_id in (self.records.keys() - healthy) | offline:
            self._schedule_recovery(node_id)

    @callback
    def _schedule_recovery(self, node_id: str, *, immediate: bool = False) -> None:
        if not self._active or node_id not in self.records:
            return
        if node_id in self._tasks:
            if immediate:
                self._pending_moves.add(node_id)
            return
        retry = self.retries.setdefault(node_id, Retry())
        if immediate or monotonic() >= retry.next_attempt:
            self._start_task(node_id, self._async_recover(node_id))

    def _start_task(
        self, key: str, work: Coroutine[Any, Any, _Result]
    ) -> asyncio.Task[_Result]:
        task = self.entry.async_create_background_task(
            self.hass,
            work,
            name=f"{DOMAIN}_node_{'discovery' if key == 'manual' else 'recovery'}",
        )
        self._tasks[key] = task

        @callback
        def task_finished(completed: asyncio.Task) -> None:
            self._tasks.pop(key, None)
            if key in self._pending_moves:
                self._pending_moves.remove(key)
                self._schedule_recovery(key, immediate=True)
            if not completed.cancelled() and (err := completed.exception()):
                if not isinstance(err, DiscoveryError):
                    _LOGGER.error(
                        "ECHONET Lite background recovery failed", exc_info=err
                    )

        task.add_done_callback(task_finished)
        return task

    async def async_add(self, address: str) -> None:
        """Add a node by IPv4 through the running integration."""
        if not self._active:
            raise DiscoveryError("runtime_unavailable")
        if "manual" in self._tasks:
            raise DiscoveryError("discovery_in_progress")
        await asyncio.shield(self._start_task("manual", self._async_add(address)))

    async def _async_add(self, address: str) -> None:
        try:
            profile = await self.client.async_read_profile(address)
            registered = self.manager.data.keys() | {
                identifier
                for device in dr.async_entries_for_config_entry(
                    dr.async_get(self.hass), self.entry.entry_id
                )
                for domain, identifier in device.identifiers
                if domain == DOMAIN
            }
            duplicate = profile.device_keys <= registered
            # A verified duplicate can still correct the live route.
            self.client.publish_profile(profile)
            if duplicate:
                raise DiscoveryError("already_configured")
            self._observe(profile.node_id, address, method="manual")
            await self.manager.async_wait_for_setup(profile.node_id)
            if not (profile.device_keys - registered) & self.manager.data.keys():
                raise DiscoveryError("setup_incomplete")
        except DiscoveryError as err:
            _LOGGER.debug(
                "Manual ECHONET Lite discovery at %s failed: %s", address, err.reason
            )
            raise
        _LOGGER.debug("Manual ECHONET Lite discovery at %s succeeded", address)

    def _address_signal(self, node_id: str) -> str:
        return f"{DOMAIN}_address_{self.entry.entry_id}_{node_id}"

    @callback
    def _notify_addresses(self, node_id: str) -> None:
        async_dispatcher_send(self.hass, self._address_signal(node_id))

    @callback
    def async_subscribe_addresses(
        self, device_key: str, on_change: Callable[[], None]
    ) -> Callable[[], None]:
        """Notify an entity when the physical node's address or binding changes."""
        node_id = device_key.rsplit("-", 1)[0]
        return async_dispatcher_connect(
            self.hass, self._address_signal(node_id), on_change
        )

    def addresses(self, device_key: str) -> tuple[str | None, str | None]:
        """Return the last verified address and the saved recovery address."""
        node_id = device_key.rsplit("-", 1)[0]
        record = self.records.get(node_id)
        return (record.ip, record.bound_ip) if record else (None, None)

    async def async_set_ip_binding(self, device_key: str, *, bound: bool) -> None:
        """Save or remove the last verified address as a recovery fallback."""
        node_id = device_key.rsplit("-", 1)[0]
        if not self._active or (record := self.records.get(node_id)) is None:
            raise DiscoveryError("no_address")
        address = record.ip if bound else None
        if address != record.bound_ip:
            record.bound_ip = address
            self._notify_addresses(node_id)
            await self.store.async_save(self._snapshot())

    async def _async_read_known_profile(self, node_id: str) -> NodeProfile:
        """Try the live or last seen route before the saved fallback."""
        record = self.records[node_id]
        current = self.client.address(node_id)
        failure = DiscoveryError("no_address")
        for address in dict.fromkeys((current, record.ip, record.bound_ip)):
            if address is None:
                continue
            try:
                profile = await self.client.async_read_profile(address)
            except DiscoveryError as err:
                failure = err
                continue

            live = self.client.address(node_id)
            if live is not None and live not in (current, address):
                raise DiscoveryError("address_changed")
            if profile.node_id == node_id:
                return profile
            if self.client.invalidate_route(node_id, address):
                for key, node in self.manager.data.items():
                    if node.node_id == node_id:
                        self.manager.record_poll_failure(key)
            failure = DiscoveryError("identity_mismatch")
        raise failure

    async def async_reconnect(self, device_key: str) -> None:
        """Run or join a verified refresh from the device diagnostic button."""
        node_id = device_key.rsplit("-", 1)[0]
        if not self._active or node_id not in self.records:
            raise DiscoveryError("no_address")
        task = self._tasks.get(node_id)
        if task is None:
            task = self._start_task(node_id, self._async_recover(node_id))
        if device_key not in await asyncio.shield(task):
            raise DiscoveryError("reconnect_failed")

    async def _async_recover(self, node_id: str) -> set[str]:
        record = self.records[node_id]
        address = self.client.address(node_id) or record.ip
        retry = self.retries.setdefault(node_id, Retry())
        retry.attempts += 1
        refreshed: set[str] = set()
        try:
            profile = await self._async_read_known_profile(node_id)
            address = profile.address
            existing_keys = {
                key
                for key, node in self.manager.data.items()
                if node.node_id == node_id
            }
            self.client.publish_profile(profile)
            # Set up missing objects through the same discovery and setup path.
            if profile.device_keys - existing_keys:
                await self.manager.async_wait_for_setup(node_id)
            refreshed = (profile.device_keys - existing_keys) & self.manager.data.keys()
            refreshed.update(
                await self._async_refresh(existing_keys & profile.device_keys)
            )
            if not refreshed or not existing_keys <= refreshed:
                raise DiscoveryError("objects_unanswered")
        except DiscoveryError as err:
            retry.last_failure = err.reason
            retry.last_result = "incomplete" if refreshed else "failed"
            retry.consecutive_failures += 1
            retry.next_attempt = monotonic() + min(
                RETRY_MAX, RETRY_START * 2 ** min(retry.consecutive_failures - 1, 10)
            )
            if monotonic() >= self._next_multicast:
                self._next_multicast = monotonic() + MULTICAST_INTERVAL
                self.client.probe_nodes()
            _LOGGER.debug(
                "ECHONET Lite reconnect at %s failed: %s", address, err.reason
            )
            return refreshed

        retry.last_result = "success"
        retry.consecutive_failures = 0
        retry.next_attempt = 0
        record.last_recovered = datetime.now(UTC).isoformat()
        self._save()
        _LOGGER.debug(
            "ECHONET Lite reconnect at %s refreshed %d objects", address, len(refreshed)
        )
        return refreshed

    async def _async_refresh(self, keys: set[str]) -> set[str]:
        """Relearn readable EPC batches while retaining existing NodeState objects."""
        refreshed: set[str] = set()
        try:
            await self.poller.async_pause(keys)
            for key in sorted(keys):
                node = self.manager.data[key]
                if await self._async_refresh_object(node):
                    self.manager.record_poll_success(key)
                    refreshed.add(key)
        finally:
            self.poller.resume(keys, refreshed)
        return refreshed

    async def _async_refresh_object(self, node: NodeState) -> bool:
        epcs = (
            self.manager.effective_poll_epcs(node.device_key)
            | self.manager.effective_fast_poll_epcs(node.device_key)
            | {EPC.MANUFACTURER_CODE}
        )
        try:
            values = await self.client.setup_get(
                node.node_id,
                node.eoj,
                sorted(epcs),
                request_timeout=SETUP_REQUEST_TIMEOUT,
            )
        except (ClientStoppedError, GetAbortedError) as err:
            _LOGGER.debug(
                "ECHONET Lite object refresh failed for %s: %s", node.eoj, err
            )
            return False
        return any(value.edt for value in values)

    def diagnostics(self, device_key: str) -> dict:
        """Describe this device's route, traffic and retry status."""
        node_id = device_key.rsplit("-", 1)[0]
        record = self.records.get(node_id)
        retry = self.retries.get(node_id)
        return {
            "current_ip": self.client.address(node_id),
            **(asdict(record) if record else {}),
            "reconnect_attempts": retry.attempts if retry else 0,
            "last_failure": retry.last_failure if retry else None,
            "last_reconnect_result": retry.last_result if retry else None,
        }
