# Progress

## 2026-12-04

- Confirmed upstream v0.9.3 and the released pyhems 0.9.2 dependency.
- Reproduced the loss of route knowledge in a fresh upstream runtime and confirmed that rediscovery does not immediately refresh unavailable objects.
- Implemented manual IPv4 discovery, persisted node routes, per-node recovery, address movement, reconnect buttons and translated UI text.
- Ran the integration suite under HA Core 2026.12.0, including a cold-start UDP loopback test with disk storage, and ran the 569-test pyhems regression suite.
- Prepared v0.9.4 for HACS packaging. The connected GitHub account has write access to `lanpili/hems_echonet_lite`. GitHub identifies the repository as standalone. The recovery branch retains the official ancestry and the `upstream` remote supports ongoing synchronization.
- Physical equipment and exhaustive vendor control checks remain listed in TEST_REPORT.md.
