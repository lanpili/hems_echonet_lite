"""Directed discovery using the request and discovery paths of pyhems 0.9.2."""

import asyncio
import logging
from collections import deque
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any

from pyhems import (
    CONTROLLER_INSTANCE,
    EOJ,
    EPC,
    ESV,
    NODE_PROFILE_INSTANCE,
    ClientStoppedError,
    DeviceManager,
    Frame,
    HemsClient,
    Property,
    PropertyPoller,
    RequestPriority,
)
from pyhems.const import SETUP_REQUEST_TIMEOUT
from pyhems.discovery import _extract_discovery_info

_LOGGER = logging.getLogger(__name__)
_PROFILE_EPCS = [EPC.IDENTIFICATION_NUMBER, EPC.SELF_NODE_INSTANCE_LIST]
_SETUP_WAIT = 120


class DiscoveryError(Exception):
    """A directed probe could not identify or initialize a device."""

    @property
    def reason(self) -> str:
        """Return the stable diagnostic and UI error key."""
        return str(self)


@dataclass(slots=True)
class NodeProfile:
    """An identity and instance list read from one address."""

    address: str
    node_id: str
    instances: list[EOJ]
    frame: Frame

    @property
    def device_keys(self) -> set[str]:
        """Return the same ID plus EOJ keys used by pyhems and HA."""
        return {f"{self.node_id}-{eoj:06x}" for eoj in self.instances}


class DiscoveryClient(HemsClient):
    """Add verified unicast discovery to the pinned pyhems runtime."""

    def __init__(self, *, interface: str) -> None:
        super().__init__(interface=interface)
        self._profile_reads: set[asyncio.Task[Any]] = set()
        # Keep recent IDs after timeouts so late GET replies cannot publish
        # an obsolete address as a new discovery.
        self._profile_tids: deque[tuple[str, int]] = deque(maxlen=256)

    def address(self, node_id: str) -> str | None:
        """Return the live address associated with the identification number."""
        return self._device_addresses.inverse.get(node_id)

    async def async_read_profile(self, address: str) -> NodeProfile:
        """Read 0x83 and 0xD6 before publishing any address or device changes."""
        task = asyncio.current_task()
        assert task is not None
        self._profile_reads.add(task)
        try:
            # Keep the original EDTs, including repeated properties, for callers
            # that require an unambiguous single-instance profile.
            properties = await self._async_read_profile_epcs(address, _PROFILE_EPCS)
            # Some nodes accept only one EPC per request. A timeout on the
            # combined request also merits a single-EPC attempt.
            for epc in _PROFILE_EPCS:
                if any(p.epc == epc for p in properties):
                    continue
                properties.extend(await self._async_read_profile_epcs(address, [epc]))
                if epc == EPC.IDENTIFICATION_NUMBER and not any(
                    p.epc == epc for p in properties
                ):
                    raise DiscoveryError("no_identification")
        except ClientStoppedError as err:
            raise DiscoveryError("runtime_unavailable") from err
        finally:
            self._profile_reads.remove(task)

        frame = Frame(
            seoj=NODE_PROFILE_INSTANCE,
            deoj=CONTROLLER_INSTANCE,
            esv=ESV.GET_RES,
            properties=properties,
        )
        node_id, instances = _extract_discovery_info(frame)
        if not node_id or not instances:
            raise DiscoveryError("no_instances")
        return NodeProfile(address, node_id, instances, frame)

    async def _async_read_profile_epcs(
        self, address: str, epcs: list[int]
    ) -> list[Property]:
        sent, response = await self._attempt_get_request(
            address,
            NODE_PROFILE_INSTANCE,
            CONTROLLER_INSTANCE,
            epcs,
            SETUP_REQUEST_TIMEOUT,
            RequestPriority.SETUP,
        )
        if not sent:
            raise DiscoveryError("request_not_sent")
        if response is None and len(epcs) == 1:
            raise DiscoveryError("no_response")
        return [p for p in response.properties if p.edt] if response else []

    def invalidate_route(self, node_id: str, address: str) -> bool:
        """Stop using a route after its current owner returns another identity."""
        if self.address(node_id) != address:
            return False
        self._invalidate_requests(address)
        del self._device_addresses[address]
        self._clear_get_capabilities_for_node(node_id)
        return True

    def publish_profile(self, profile: NodeProfile) -> None:
        """Send verified profile data through the normal discovery handler."""
        self._handle_node_profile(profile.frame, profile.address)

    def _send_to_address(self, frame: Frame, address: str) -> bool:
        # pyhems normally also publishes GET responses as unsolicited events.
        # Hold directed profile replies until both identity and EOJs are read.
        if (
            asyncio.current_task() in self._profile_reads
            and frame.deoj == NODE_PROFILE_INSTANCE
            and frame.esv == ESV.GET
        ):
            self._profile_tids.append((address, frame.tid))
        return super()._send_to_address(frame, address)

    async def _discover_address(self, address: str) -> None:
        """Verify identities for discovery replies and unknown notifications."""
        try:
            self.publish_profile(await self.async_read_profile(address))
        except DiscoveryError as err:
            _LOGGER.debug("Discovery at %s failed: %s", address, err.reason)
        finally:
            if address not in self._device_addresses:
                self._pending_frames.pop(address, None)

    def _handle_node_profile(self, frame: Frame, address: str) -> None:
        if (address, frame.tid) in self._profile_tids and frame.esv in {
            ESV.GET_RES,
            ESV.GET_SNA,
        }:
            return

        node_id, instances = _extract_discovery_info(frame)
        if not node_id and instances:
            # A D5/D6-only reply cannot establish who now holds a DHCP address.
            self._schedule_address_discovery(address)
            return

        if node_id:
            old_address = self.address(node_id)
            if old_address and old_address != address:
                self._invalidate_requests(old_address)
                self._clear_get_capabilities_for_node(node_id)
            if (owner := self._device_addresses.get(address)) and owner != node_id:
                self._invalidate_requests(address)
        super()._handle_node_profile(frame, address)

    def _invalidate_requests(self, address: str) -> None:
        """Fail queued work for an obsolete route and discard its buffered frames."""
        self._pending_frames.pop(address, None)
        error = ClientStoppedError("ECHONET Lite address changed")
        if queue := self._node_queues.get(address):
            queue.fail_waiters(error)
        for request in self._pending.values():
            if request.address == address and not request.future.done():
                request.future.set_exception(error)


class DiscoveryDeviceManager(DeviceManager):
    """Wait for normal device initialization to finish after a directed probe."""

    async def async_wait_for_setup(self, node_id: str) -> None:
        """Wait for discovery handling and the per-node initialization worker."""
        try:
            async with asyncio.timeout(_SETUP_WAIT):
                await self._event_queue.join()
                if worker := self._node_workers.get(node_id):
                    await asyncio.shield(worker)
        except TimeoutError as err:
            raise DiscoveryError("setup_incomplete") from err


class RecoveryPoller(PropertyPoller):
    """Coordinate an immediate refresh with the existing adaptive poller."""

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self._paused: set[str] = set()

    def _fire_poll(self, device_key: str, *, fast: bool, normal: bool) -> None:
        if device_key not in self._paused:
            super()._fire_poll(device_key, fast=fast, normal=normal)

    async def async_pause(self, keys: Collection[str]) -> None:
        """Pause only the objects being recovered and drain their active polls."""
        self._paused.update(keys)
        tasks = [
            state.cycle_task
            for key in keys
            if (state := self._state.get(key)) and state.polling
        ]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    def resume(self, keys: Collection[str], refreshed: Collection[str]) -> None:
        """Reset old poll delays for the objects that answered a refresh."""
        for key in refreshed:
            self._state.pop(key, None)
        self._paused.difference_update(keys)
