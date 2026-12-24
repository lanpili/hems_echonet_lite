# Changelog

## 0.9.9 — Daikin combined controls

- Keep power, temperature and normal fan control on ECHONET Lite. Use local DSIOT for indoor Quiet, heating humidity, automatic-mode humidity, the humidify-only preset, ventilation and vertical/horizontal airflow on the existing device. Only recognized settings are shown. Compressor status and frequency are read-only.
- Heating humidity supports off, 40%, 45%, 50% and continuous. Presets do not start operation or switch modes. New settings require two consecutive matching reads after a write. Check the app before retrying an unconfirmed change.
- Back up first, keep the configuration entry, update and restart Home Assistant. In HEMS → Reconfigure → Daikin combined controls, select compatible units (F223ATRS-W, F563ATRP-W). Disabled by default. Use on a trusted LAN only. Includes Quiet.
- Opting in hides and retires the old humidifier switch and eight-level selector. Update any automations using them. Deselect to restore the legacy controls. Climate IDs stay unchanged.
- Nine individual settings were written, read back and restored on one powered-off unit. Not all models, options or combined writes were tested on hardware. Running humidification and airflow were not physically verified.

## 0.9.8 — Daikin indoor Quiet

- Add per-device indoor Quiet for compatible Daikin adapters with verified fan readback.
- Build the test environment with the upstream Pillow ImageMath fix.

## 0.9.7 — HEMS Echonet Lite Enhanced

- First stable release of the unofficial edition maintained by @lanpili, based on Sayurin’s v0.9.3. Include the original MIT notice in the installed directory.
- Preserve the `echonet_lite` domain, existing device and entity identifiers, and `pyhems==0.9.2`. No device-control code changes from 0.9.6.
- Replace the vulnerable JSON binary in the isolated development environment with meteorjson. No change to Home Assistant's own packages.

## 0.9.6 recovery preview

- Add Simplified Chinese translations for device names, entity names, states, configuration flows, diagnostics and errors.

## 0.9.5 recovery preview

- Show the verified address and saved fallback address for each device.
- Bind or clear the current IP from the device page. Verify device identity before using a bound address to recover communication.

## 0.9.4 Marketplace installation

- Use a source archive for the default branch so Marketplace can install the preview without looking for a ZIP attached to a release named `main`.

## 0.9.4 recovery preview

- Add verified IPv4 device discovery alongside standard multicast discovery.
- Save known addresses and communication timestamps across reload and restart.
- Add independent node recovery, DHCP address updates and a diagnostic reconnect button.
- Add recovery UI text in English, Japanese and Simplified Chinese.

## [0.9.3](https://github.com/sayurin/hems_echonet_lite/compare/v0.9.2...v0.9.3) (2026-11-21)


### Bug Fixes

* **echonet_lite:** Remove post-Set refresh argument ([#145](https://github.com/sayurin/hems_echonet_lite/issues/145)) ([37a6628](https://github.com/sayurin/hems_echonet_lite/commit/37a662802c8370a15445bea388b095348aa797fe))
