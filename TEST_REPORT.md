# Test report

## Daikin indoor Quiet (local candidate)

- HA 2026.12.0 harness: opt-in reload, legacy calls, single-leaf writes, rejected/ambiguous responses, address reuse, readback and translations. No appliance writes in tests.
- Separate, user-authorized manual heating test confirmed a local protocol write with the app and ECHONET. Candidate status parser checked read-only against three units. End-to-end control from installed HA and other modes remain unverified.

## Dependency audit — 2026-12-22

- Python 3.14.10, uv 0.13.1, HA 2026.12.0: 31 tests passed before and after the Pillow change. The locked audit went from one advisory on 13.0.0 to none across 150 packages. Verified JPEG, zlib and an ImageMath smoke test on 13.1.0.dev0.
- `uv pip check` reports the intentional Pillow version override in addition to the two existing orjson metadata mismatches. No hardware or installed HA packages were changed.

## Enhanced 0.9.7 — isolated verification, 2026-12-20

- Python 3.14.10, uv 0.13.1, Home Assistant 2026.12.0, pyhems 0.9.2. Baseline: 29 tests passed; `uv audit --locked` flagged four advisories in orjson 3.13.0.
- `uv sync --locked --extra dev` installed the replacement. `uv run --locked --extra dev pytest` passed 31 tests, including import-provider, identity, license and Marketplace checks. `uv audit --locked` found no known vulnerabilities in 150 packages. See DECISIONS.md for the two remaining distribution-name warnings from `uv pip check`.
- Simulated devices only. No physical appliance or production HA testing in this release.

## Environment and commands

- HEMS Echonet Lite v0.9.4 recovery preview based on upstream `2811be6`.
- Real Home Assistant Core 2026.12.0 and pyhems 0.9.2 in an isolated Python 3.14.10 environment.
- `uv run --locked --extra dev pytest` runs the integration and release tests. Simulations exercise the HA entry, platform, entity registry and service calls. The cold-start test uses real loopback UDP sockets and a temporary HA storage directory with two independent Core instances.
- The integration and release suite passed 25 tests. The six device tests passed again against the extracted ZIP. The pyhems v0.9.2 upstream regression suite passed 569 tests.
- GitHub Actions passed the release build, tests and hassfest. The downloaded release asset matched the tested ZIP. [Build](https://github.com/lanpili/hems_echonet_lite/actions/runs/47350270187)

- After integrating the recovery branch into `main`, reran the 25-test HA Core 2026.12.0 suite. Confirmed that the HACS metadata, integration files and license match the release source. A live installation from the HACS interface remains untested.

- Reproduced the Marketplace error locally with the pre-fix metadata and the Home Assistant Core 2026.12.0 downloader. Verified that the corrected default-branch metadata installs and validates the integration from a repository archive. This test uses the real Marketplace download and extraction logic with a controlled HTTP response.

- v0.9.5 passed 27 tests on HA Core 2026.12.0. The tagged source passed 26 tests with the default-branch-only Marketplace test skipped. All seven device tests passed from the extracted release ZIP, and the public main archive installed through the HA Marketplace downloader. The binding regression covers automatic discovery, UI entities, persistence across reload, automatic address updates, fallback when the previous address is reused by another appliance, and clearing the binding.

- v0.9.6 passed 29 tests on HA Core 2026.12.0. Simplified Chinese covers all 2,214 English keys and preserves formatting placeholders. The discovery test verifies translated air-conditioner, room-temperature, IP and button labels after changing the language and reloading the entry. It also checks that the device ID and custom name survive the change. Less common appliance terminology has not been verified on real devices.

- The v0.9.6 GitHub run passed 29 pytest cases, HACS validation and hassfest. The dependency audit flagged `orjson==3.13.0`, which the HA Core 2026.12.0 test environment pins. The release packaging workflow succeeded, and the downloaded ZIP matched the locally built archive.

## Scenario coverage

| Scenario | Evidence |
| --- | --- |
| Automatic discovery | Simulated startup multicast and recurring discovery, with real pyhems frame encoding and decoding |
| Add IPv4 manually | Options flow validates IPv4 and completes directed discovery, including a node that only accepts one profile EPC per request |
| Duplicate registration | Same node returns an already registered error. Device counts and entity registrations remain stable |
| Multiple devices | Air conditioner, water heater and lighting fixtures. A second device remains available during another node's poll failure |
| Network outage and recovery | Outage reported by a real poll cycle. Automatic unicast resumes reads and entity availability after return |
| Power cycle and long standby | Simulated node disappears and wakes with changed values. Real appliance schedules and firmware behavior remain pending |
| DHCP address change | Recurring multicast finds the new address, retires the old route and refreshes through the new IP. A reused old address fails the identity check |
| Unicast-only appliance | Manual discovery and cold startup work with a simulated node that ignores multicast |
| HA restart and integration reload | Real loopback UDP with fresh Core objects and disk storage. Also tested ConfigEntries reload and registry identity preservation |
| Manual reconnect | A registered diagnostic button remains callable during outage and re-learns a smaller GET batch capacity |
| Retry backoff | Controllable monotonic clock covers 15-second initial retry and 600-second cap. Extra multicast probe rate is limited |
| Registry retention | Entity ID, Unique ID, Device ID, name, area and disabled status checked after a simulated address change |
| Control regression | HA climate power, mode, target temperature, fan and swing writes and water heater power write tested. Existing platform code and property mappings retained. Exhaustive device and vendor-specific control coverage remains pending |
| v0.9.3 existing configuration | Existing v1.1 config entries work without conversion. Legacy v1.0 options migration is exercised. Full upgrade and rollback on an actual installation remain on the hardware list |

## Real-device checklist

- Repeat the reported failure in an isolated HA instance with the affected air conditioner. Collect device model, firmware, IP, ECHONET Lite responses and diagnostics from before failure through recovery.
- Disconnect and reconnect the device network, power-cycle the device, and repeat after overnight standby. Track the first failed EPC, current address and first successful reply.
- Repeat with a DHCP lease change, HA restart, integration reload and manual reconnect. Include a second live device and check that its controls and polling continue.
- Compare registries and run an existing automation before and after recovery. Check disabled entities, custom names, areas, and unique and entity IDs.
- Run every control supported by the real device matrix, including vendor-specific EPCs and units with restricted batch sizes or partial acknowledgments.
- On an isolated copy of a real v0.9.3 configuration, install the preview through HACS and roll back using the v0.9.3 archive. Verify that the same automations and device IDs survive.

The checklist cases above have not been executed on physical equipment.
