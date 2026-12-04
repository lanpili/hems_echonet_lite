# Working on the recovery branch

- Base development on upstream HEMS Echonet Lite v0.9.3 and preserve its license and git ancestry.
- Keep the `echonet_lite` domain, config entry format, device identifiers, entity unique IDs and device-class behavior compatible with v0.9.3.
- Validate changes on an isolated Home Assistant Core 2026.12.0 instance or its test harness. Use simulated devices in automated tests.
- Run `uv sync --locked --extra dev` and `uv run --locked --extra dev pytest`. Keep English, Japanese and Simplified Chinese in sync for new UI text.
- Update PROGRESS.md, TODO.md, CHANGELOG.md, DECISIONS.md and TEST_REPORT.md when completing development. Record tests that still need real hardware.
