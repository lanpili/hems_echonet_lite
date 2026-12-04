# Discovery and recovery architecture

The entry still owns one pyhems client, device manager, scheduler and HA coordinator. The published v0.9.3 manifest pins pyhems 0.9.2. The recovery branch uses that same distribution.

## Baseline reproduction

- A fresh client starts with an empty address map. Its initial multicast GET requests the identification number and instance list. The recurring multicast GET requests only the instance list. The integration has no stored addresses to try after restarting.
- pyhems retains in-memory addresses across a transport restart and uses the node identification number plus EOJ for the device key. Its periodic poller marks an object unavailable following an unanswered GET and can recover it when a later GET succeeds. Failed cycles back off up to ten minutes. Discovery skips already initialized objects and therefore does not itself refresh their values or clear that delay.
- A device moving to a new IP can already be identified by multicast or a subsequent unicast from pyhems. The baseline replaces its bidirectional route but can retain learned GET capacity and work already queued against the old address.
- Issue #154 ultimately traced its particular symptoms to multicast filtering by a Buffalo Wi-Fi extender. The reports concerned OMRON/Kyocera energy equipment. The air-conditioner incident needs its own evidence. Failure to wake or reply to the previously learned GET batch size, DHCP changes and network loss are distinguishable with diagnostics and a packet capture.
- The reference integration demonstrates explicit IP discovery and runtime address updates. Its address-based caches and pychonet API belong to a different architecture.

[Upstream v0.9.3](https://github.com/sayurin/hems_echonet_lite/tree/v0.9.3) · [pyhems v0.9.2](https://github.com/sayurin/pyhems/tree/v0.9.2) · [Issue #154](https://github.com/sayurin/hems_echonet_lite/issues/154) · [Reference source](https://github.com/scottyphillips/echonetlite_homeassistant/blob/dde5b1940d55e8b362893336cbf3f974bff48e39/custom_components/echonetlite/config_flow.py)

## Recovery branch

- `discovery.py` adapts the pinned library's request queue, frame matching, profile handler and poller. It validates a directed reply before applying the address. A D5/D6-only announcement triggers a profile read to verify the identity of the address holder. On verified moves the client invalidates old-address requests, drops old pending frames and relearns GET behavior.
- The device manager runs its original per-node jobs and property-map initialization for newly discovered objects. Existing objects keep their original NodeState and entity registrations. An immediate GET refresh reuses pyhems batch probing for existing objects, then resets their poll delay after success.
- HA Store persists connection records separately from config entries and the HA registries. An existing v0.9.3 entry learns records as devices communicate. A previously known device without a saved route can be reached through **Add a device by IP**.
- Recovery uses independent node tasks, with 15-second initial retry delay, exponential backoff to 600 seconds and a shared 60-second minimum interval between extra multicast probes. Native periodic discovery and adaptive polling continue. If an address changes and the device never announces or responds to multicast on the new address, manual entry of its new IPv4 is needed.
- Diagnostics reports the current and last confirmed address, address movement timestamps, discovery method, last successful communication, latest recovery result, attempts and last failure. Downloaded diagnostics includes private LAN addresses. Review those values before sharing the file.

- IP binding is scoped to a physical node ID. Recovery checks the live route or last verified route first, then tries a distinct bound address. It validates EPC 0x83 at either address before updating the route. Address sensors update when discovery changes the verified address or a user changes the binding.
