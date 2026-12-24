# Progress

## Daikin indoor Quiet (candidate)

- Reconfigure the existing entry to select compatible single-unit Daikin adapters. No extra entities, background HTTP polling or automatic enablement.

## 2026-12-22

- Reproduced the scheduled audit failure in [Validate #34](https://github.com/lanpili/hems_echonet_lite/actions/runs/50983687342) and verified the upstream Pillow fix in the isolated test environment.

## 2026-12-20

- Prepared stable v0.9.7 with matching Marketplace and integration names, three-language installation notes and the original MIT notice.
- Replaced the test environment's JSON implementation and added regression checks for the provider and release metadata.

## 2026-12-04

- Confirmed upstream v0.9.3 and the released pyhems 0.9.2 dependency.
- Reproduced the loss of route knowledge in a fresh upstream runtime and confirmed that rediscovery does not immediately refresh unavailable objects.
- Implemented manual IPv4 discovery, persisted node routes, per-node recovery, address movement, reconnect buttons and translated UI text.
- Passed 25 integration and packaging tests under HA Core 2026.12.0. The six device tests also passed from an extracted release ZIP. Passed the 569-test pyhems regression suite.
- Published v0.9.4 as a GitHub prerelease on `lanpili/hems_echonet_lite`. The GitHub Actions package job ran HA tests, hassfest and the upstream packaging script. The uploaded ZIP matches the locally tested ZIP byte for byte. [Release](https://github.com/lanpili/hems_echonet_lite/releases/tag/v0.9.4) · [Build](https://github.com/lanpili/hems_echonet_lite/actions/runs/47350270187)
- GitHub identifies the repository as standalone. The recovery branch retains the official ancestry and the `upstream` remote supports continued synchronization. The owner kept `main` as the default branch and authorized merging the tested recovery branch into it. HACS metadata, the integration and repository documentation are present on `main`.
- Physical equipment and exhaustive vendor control checks remain listed in TEST_REPORT.md.

- Fixed the Marketplace default install. It used the `main` ref but requested a release-only ZIP that exists under `v0.9.4`. The default branch now installs from its source archive, and the tagged ZIP remains available.

- Added IP diagnostics and bind and clear buttons for automatically and manually discovered devices. Validated persistence, address changes and verified fallback with simulated devices on Home Assistant Core 2026.12.0.
- Published v0.9.5 on the default branch and validated the public archive with the HA Marketplace downloader. Published the test tag separately for packaging. [Release](https://github.com/lanpili/hems_echonet_lite/releases/tag/v0.9.5) · [Package build](https://github.com/lanpili/hems_echonet_lite/actions/runs/47355012400)

## 2026-12-11

- Completed the Simplified Chinese locale against the English device and entity catalogue, configuration flows and diagnostic strings. Added translation-key and placeholder checks plus a simulated Home Assistant discovery test for Chinese registry labels.
- Published v0.9.6 and verified the public Marketplace archive and release ZIP contain the tested locale. [Release](https://github.com/lanpili/hems_echonet_lite/releases/tag/v0.9.6)
