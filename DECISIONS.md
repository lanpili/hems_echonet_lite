# Decisions

## Daikin fan control

- The observed adapter accepted A0=31 but read back 33. Its local DSIOT fan memory accepted 0B00 and both A0 and the official app confirmed Quiet. Do not infer that all Daikin models behave alike.
- Store opt-in by device key, never IP. Keep level_1 for Quiet, level_3 through level_7 for fixed 1–5, and level_2 / level_8 as input aliases for the endpoints. Only Quiet uses DSIOT. No fallback write on ambiguity.

## 2026-12-22

- The HA 2026.12.0 test harness imports Pillow and pins 13.0.0. No patched wheel is available for GHSA-rr9w-vmjp-9cg9. Override only the test dependency with [Pillow’s merged fix](https://github.com/python-pillow/Pillow/pull/10641), pinned by commit and archive digest. Keep `uv audit --locked` unchanged. Local source builds need a C/C++ toolchain, JPEG and zlib headers. Do not override Pillow on a running HA instance.

## 2026-12-20

- Use a stable tag on `main` with the real manifest version, not the legacy `master` prerelease workflow with a placeholder. For the manual ZIP, archive the committed `custom_components/echonet_lite` tree including its copy of LICENSE. Marketplace can install the tag directly.
- HA 2026.12.0 and webrtc-models require orjson by distribution name. The isolated uv environment replaces that distribution with `meteorjson[orjson]` (see [HA’s compatibility approach](https://github.com/home-assistant/core/blob/2026.12.3/pyproject.toml)). The upstream binary is absent. The import shim supplies both JSON functions. `uv pip check` still reports those two distribution requirements as missing; the regression test checks the actual provider. No advisory is ignored. Do not apply this override to the user's HA installation.

## 2026-12-04

- Keep upstream v0.9.3 (`2811be6`) as the feature branch base. Its release included #145, removing the post-Set refresh argument, and the manifest update in #150 pins pyhems 0.9.2. The earlier #85 refined discovery and #96 switched availability tracking to object polling.
- Keep the published pyhems package pinned. The integration's small adapter uses version-specific interfaces for direct discovery and the adaptive scheduler. Recheck these interfaces and run the simulated wire tests before changing the pin.
- Keep the existing config entry schema and identifiers. Store connection metadata separately and require EPC 0x83 verification before restoring a route by cached address.
- Use v0.9.4 as the recovery preview tag on the recovery branch. This keeps the upstream numeric tag and HACS packaging conventions.

- Keep `main` as the default branch. Merge the tested recovery branch into `main` for HACS registration. Keep the verified v0.9.4 tag and asset in place.

- Keep ZIP release metadata on the tagged release and its packaging branch. On `main`, use source-archive installation and set the integration manifest to its tested version so Marketplace can install directly without enabling prereleases.

- Store the manually bound IP as a recovery fallback. A newly discovered, verified address remains the current route. The binding belongs to the ECHONET Lite node and does not alter DHCP.

- Ship Simplified Chinese through the standard Home Assistant locale file. Keep protocol abbreviations and translation keys stable so localization applies to existing device and entity registry entries.
