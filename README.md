# HEMS Echonet Lite Enhanced

**[v0.10.0](https://github.com/lanpili/hems_echonet_lite/releases/tag/v0.10.0)** · An unofficial edition maintained by [@lanpili](https://github.com/lanpili), based on [Sayurin’s HEMS Echonet Lite v0.9.3](https://github.com/sayurin/hems_echonet_lite/tree/v0.9.3). Original code © 2026 Sayurin, [MIT license](LICENSE).

This edition adds verified IPv4 discovery, per-device reconnection, fallback IP binding and Simplified Chinese support. The integration uses the original `echonet_lite` domain. **Do not install both editions on the same Home Assistant instance.**

1. Back up Home Assistant before switching editions. Keep your existing configuration entry. Test upgrades on an isolated instance first.
2. Add `https://github.com/lanpili/hems_echonet_lite` as a custom **Integration** repository in Marketplace or HACS. Select **HEMS Echonet Lite Enhanced → v0.10.0**, not `main`. For manual installation, stop Home Assistant and replace the entire `/config/custom_components/echonet_lite/` directory with the contents of `echonet_lite.zip`. Do not overlay old files.
3. Restart Home Assistant. Use **Settings → Devices & services → HEMS Echonet Lite Enhanced → Configure** to add an IPv4 address. **Reconnect** on the device page retries discovery without disabling automatic discovery.
4. On a device page, **Device IP** shows the most recently verified address. Use **Bind current IP** to save it as a fallback or **Clear IP binding** to remove it. Automatic discovery still tracks address changes. This setting applies to ECHONET Lite recovery in Home Assistant.
5. To roll back, restore the pre-upgrade backup.

### Daikin combined controls

- Requires a single-unit local DSIOT adapter, a readable model identifier, data model 26 and recognized field encodings. Depending on the active memory, vertical positions number five or six and horizontal positions five or seven. Humidity targets are limited to supported 5% steps within 40–50%. Quiet requires matching fan metadata and ECHONET readback. Unknown mappings are not guessed.
- Keep power, temperature and normal fan control on ECHONET Lite. Use local DSIOT for indoor Quiet, heating humidity, automatic-mode humidity, the humidify-only preset, ventilation and vertical/horizontal airflow on the existing device. Only recognized settings are shown. Compressor status and frequency are read-only.
- Heating humidity supports off, 40%, 45%, 50% and continuous. Presets do not start operation or switch modes. New settings require two consecutive matching reads after a write. Check the app before retrying an unconfirmed change.
- Back up first, keep the configuration entry, update and restart Home Assistant. In HEMS → Reconfigure → Daikin combined controls, select compatible units. Disabled by default. Use on a trusted LAN only. Quiet is included when detected.
- For new selections, detection of both heating and automatic humidity hides and retires the old humidifier switch and eight-level selector. Update any automations using them. Deselect to restore the legacy controls. Climate IDs stay unchanged.
- Nine individual settings were written, read back and restored on one powered-off unit. Not all models, options or combined writes were tested on hardware. Running humidification and airflow were not physically verified.

### Daikin indoor Quiet (optional)

Under **Reconfigure** select only compatible, single-unit Daikin DSIOT air conditioners. Leave the selection empty for standard ECHONET Lite. The integration keeps the same entities and IDs. It checks the device identity and changes only the indoor fan memory for the selected operating mode over local HTTP. It does not turn the unit on, change the setpoint, or use a cloud account. Use only on a trusted LAN. Quiet requires confirmation from both interfaces. If verification fails, check the app before retrying; a timeout does not mean nothing changed.

`level_1` is Quiet, `level_3`–`level_7` are fixed speeds 1–5, and `auto` is automatic. Existing calls to `level_2` and `level_8` select the lowest and highest fixed speed. Normal speeds use ECHONET Lite with readback. Review any automation using these inputs before opting in. The heating setting was verified on one physical unit; cooling, automatic and fan-only paths were tested in simulation. Dry and standalone humidification are not supported by this option. Deselect the unit to revert to standard control.

### 简体中文

本项目是由 `@lanpili` 独立维护的非官方增强版，基于 [Sayurin 原版 v0.9.3](https://github.com/sayurin/hems_echonet_lite/tree/v0.9.3)，保留原作者的 MIT 许可证。两个版本共用 `echonet_lite`，不能同时安装。升级前请备份，保留现有配置条目。

在 Marketplace 或 HACS 中添加自定义仓库 `https://github.com/lanpili/hems_echonet_lite`，类别选择「集成」。选择 **HEMS Echonet Lite Enhanced → v0.10.0**，安装后重启 Home Assistant。若之前安装的是 `main`，请改选正式版标签。手动安装时，先停止 HA，解压 [正式版](https://github.com/lanpili/hems_echonet_lite/releases/tag/v0.10.0) 的 `echonet_lite.zip`，用解压后的文件整体替换 `/config/custom_components/echonet_lite/` 目录中的内容，避免残留旧文件。在「设置 → 设备与服务 → HEMS Echonet Lite Enhanced → 配置」中添加 IPv4 地址，也可在设备页面点击「重新连接」。

设备的「诊断」区显示最近确认的「设备 IP」和「已绑定 IP」。按「绑定当前 IP」保存恢复备用地址，按「解除 IP 绑定」清除。自动发现仍会跟踪换址。绑定仅在本集成中生效。

Home Assistant 的系统语言设为简体中文后，设备页会使用中文设备名、实体名及设置选项。更新文件后请重启Home Assistant。已有设备和实体会继续使用原有 ID，手动改过的名称会保留。

**大金室内机「安静」**（默认关闭）：在集成的「重新配置」中勾选支持本地 DSIOT、单机接入的大金空调。只在可信局域网内启用。选择安静时，仅通过本地 HTTP 修改对应运行模式的风量，不开机、不改温度，使用 DSIOT 和 HEMS 双重回读。若无法确认，请先查看官方 App，不要反复发送。取消勾选即可恢复原控制方式。

启用后，`level_1` 是安静，`level_3` 至 `level_7` 是固定 1 至 5 档，`auto` 是自动。为兼容已有自动化，`level_2` 和 `level_8` 分别对应固定 1 档和 5 档。普通风量仍由 HEMS 控制并回读。启用前请检查使用这些档位的自动化。已在一台设备上实测制热风量设置；制冷、自动和送风只做过模拟测试。不支持在除湿或独立加湿模式下设置安静。

如需回滚，请恢复升级前的备份。

[Architecture](ARCHITECTURE.md) · [Test report](TEST_REPORT.md) · [Progress](PROGRESS.md)

[![HACS](https://img.shields.io/badge/HACS-Custom-blue)](https://hacs.xyz/)
[![Quality Scale](https://img.shields.io/github/manifest-json/quality_scale/lanpili/hems_echonet_lite?filename=custom_components/echonet_lite/manifest.json&label=quality+scale&color=mediumpurple)](https://www.home-assistant.io/docs/quality_scale/)
[![License](https://img.shields.io/github/license/lanpili/hems_echonet_lite)](https://github.com/lanpili/hems_echonet_lite/blob/main/LICENSE)
[![Version](https://img.shields.io/github/v/release/lanpili/hems_echonet_lite)](https://github.com/lanpili/hems_echonet_lite/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/lanpili/hems_echonet_lite/latest/total)](https://github.com/lanpili/hems_echonet_lite/releases/latest)
[![Stars](https://img.shields.io/github/stars/lanpili/hems_echonet_lite?style=flat&color=gold)](https://github.com/lanpili/hems_echonet_lite)
[![Sponsor](https://img.shields.io/github/sponsors/sayurin?color=darksalmon)](https://github.com/sponsors/sayurin)

[日本語](README.ja.md)

ECHONET Lite protocol integration for Home Assistant, powered by [pyhems](https://github.com/sayurin/pyhems). Communicates with ECHONET Lite compatible devices on the local network via UDP multicast — no cloud, no account, no API key required.

### 大金综合控制

- 仅支持可识别型号、数据模型 26 和已知字段编码。按模式区分上下 5 或 6 档、左右 5 或 7 档；湿度只提供设备允许的 40%～50% 范围内的 5% 档位。安静风量需兼容的风量字段和 HEMS 回读。无法确认时不写入，不自动重试或改用另一协议。
- 在原空调设备上保留 ECHONET Lite 的电源、温度和常规风量，用本地 DSIOT 补充室内安静、制热加湿、自动模式湿度、独立加湿预设、换气和上下／左右风向。按设备返回的设置显示可识别的选项，另提供只读压缩机状态和频率。
- 制热加湿可选关闭、40%、45%、50% 或连续；自动模式单独设置。修改预设不会开机或切换模式。新增设置写入后须连续两次回读确认，未确认时先查看官方 App，不要连续重试。
- 先备份，保留原配置，安装后重启 Home Assistant。在 HEMS「重新配置 → 大金综合控制」选择兼容设备，默认关闭，仅限可信局域网。识别到安静风量后无需重复勾选。
- 新选设备同时识别制热和自动湿度时，旧加湿开关和 8 档选择器将隐藏并停止服务，引用它们的自动化需调整。取消勾选可恢复旧控制。原空调 ID 不变。
- 已在一台关机设备上验证 9 个字段的单项写入、回读和恢复。并非所有档位、组合写入或机型均已实测，也未验证开机后的加湿和出风效果。

## Use Cases

- Control your air conditioner remotely or via automations, and monitor its state.
- Monitor residential solar power generation and storage battery charge levels.
- Automate water heater schedules to heat water during off-peak electricity hours.
- Lock or unlock your electric door lock based on time or presence.
- Control blinds and shutters based on sunlight or schedules.
- Control lighting based on ambient conditions or schedules.

## Supported Devices

Device classes are processed automatically when they are discovered:

- **Verified** — tested with real hardware.
- **Other** — not yet verified with real hardware; support may vary by device.

### Verified Device Classes

| Class Code | Device | HA Platform |
|------------|--------|-------------|
| 0x0130 | Home Air Conditioner | Climate |
| 0x0135 | Air Cleaner | Fan |
| 0x0263 | Electrically operated rain sliding door/shutter | Cover |
| 0x026B | Electric Water Heater | Water Heater |
| 0x026F | Electric Lock | Lock |
| 0x0272 | Instantaneous Water Heater |
| 0x0273 | Bathroom Heating Dryer |
| 0x0279 | Residential Solar Power Generation |
| 0x027B | Floor heater |
| 0x027D | Storage Battery |
| 0x027E | Electric Vehicle Charger/Discharger |
| 0x0280 | Watt-hour meter |
| 0x0281 | Water Flow Meter |
| 0x0282 | Gas Meter |
| 0x0287 | Power Distribution Board Metering |
| 0x0290 | General Lighting | Light |
| 0x0291 | Mono-Functional Lighting | Light |
| 0x02A3 | Lighting System | Light |
| 0x02A5 | Multiple Input PCS |
| 0x02A6 | Hybrid water heater |
| 0x03B7 | Refrigerator |
| 0x03B8 | Oven |
| 0x03BB | Rice Cooker |
| 0x05FD | Switch (JEM-A/HA terminals) |
| 0x05FF | Controller |

## Supported Functionality

### Climate (0x0130)

- **HVAC modes**: Off, Auto, Cool, Heat, Dry, Fan Only
- **Fan modes**: Auto, Low (Level 1) – High (Level 8), 9 speeds
- **Swing modes**: Off, Vertical, Horizontal, Both
- **Temperature**: 0–50°C, 1°C step

### Fan (0x0133, 0x0134, 0x0135)

- **Speed**: 8 levels mapped to percentage
- **Preset modes**: Auto, Manual

### Water Heater (0x026B)

Aggregates operation status (EPC 0x80), operation mode (EPC 0xB0), and target temperature (EPC 0xB3) into a single entity.

- **Operations**: `auto` (automatic water heating), `manual` (manual water heating), `manual_off` (manual heating stopped / away), `off`
- **Target temperature**: setpoint via EPC 0xB3 (range derived from the device's MRA definition, 1°C step)
- **Current temperature**: measured water temperature (EPC 0xC1) — also exposed as a standalone sensor

### Lock (0x026F)

- **Locked state**: requires both main lock (EPC 0xE0) and sub-lock (EPC 0xE1, if advertised) to be locked
- **Jammed state**: indicated when alarm status (EPC 0xE5) reports an abnormality
- **Lock / Unlock**: writes to main lock (EPC 0xE0) only

### Cover (0x0260 Blind, 0x0263 Shutter)

- **Commands**: Open, Close, Stop (always available)
- **Position control** (EPC 0xE1): available when the device supports set operations, 0–100%
- **Tilt control** (EPC 0xE2): available when the device supports set operations, 0–100% mapped to 0–180°
- **State** (EPC 0xEA): Open, Closed, Opening, Closing, Stopped; falls back to position percentage when not advertised

### Light (0x0290, 0x0291, 0x02A3, 0x02A4)

| Feature | 0x0290 General | 0x0291 Mono | 0x02A3 System | 0x02A4 Extended |
|---------|:-:|:-:|:-:|:-:|
| On / Off | ✓ | ✓ | ✓ | ✓ |
| Brightness (EPC 0xB0, 0–100%) | ✓ | ✓ | ✓ | ✓ |
| Color temperature (EPC 0xB1) | ✓ | — | — | — |
| Lighting mode effect (EPC 0xB6) | ✓ | — | — | — |

**Color temperature presets** (0x0290 only): Incandescent (2700 K), White (4000 K), Daylight White (5000 K), Daylight Color (6500 K). Arbitrary kelvin values are snapped to the nearest preset.

**Lighting mode effects** (0x0290 only): `auto`, `normal` (main lighting), `night` (night lighting), `color` (color lighting).

### Generic Entity Platforms

All remaining properties are automatically mapped based on the ECHONET Lite property definition:

| Condition | Writable | Read-only |
|-----------|----------|-----------|
| 2-value enum | Switch | Binary Sensor |
| 3+ value enum | Select | Sensor (enum) |
| 1-value enum | Button | — |
| Numeric | Number | Sensor |
| Scalar calendar date | Date | Sensor (date) |
| Scalar local datetime | Date/time | Sensor (timestamp) |
| Scalar clock time | Time | Not exposed |
| Scalar duration | Number (duration) | Sensor (duration) |

Platform selection uses the definition's readable/writable flags, not the
device's SET property map. GET-only devices keep the defined platform without
a sensor fallback; writes still require actual SET support. Readonly clock
definitions are not exposed.
Durations use minutes for two-byte values and seconds for three-byte values;
they are not clock times. Unrepresentable precision is rejected, not rounded.

Except for clocks, readonly temporal `oneOf` values with explicit special states use one sensor,
with special states shown as unknown. Writable temporal unions and temporal
fields within objects/arrays are not exposed. No auxiliary switches or remembered
restoration values are added. Node-profile temporal values are not exposed.

Datetimes use Home Assistant's timezone, without zone or area configuration.
Changing it reinterprets cached local values, without writing the device clock.
Ambiguous/nonexistent DST times become unknown on read and are rejected on write.
Dates, clock times and durations are not timezone-shifted.

## Manufacturer-Specific Extensions

Beyond the standard ECHONET Lite specification, the integration includes additional property definitions for specific manufacturers. These are applied automatically when the matching manufacturer code is detected on a device.

### Sharp — Air Cleaner (0x0135)

Sharp air cleaners expose extra environmental data via manufacturer-specific EPC 0xF1. The following sensor entities are added when a Sharp device is detected:

| Entity | Unit | Notes |
|--------|------|-------|
| Illuminance | — | Bright/dark status |
| Temperature | °C | Room temperature measured inside the unit |
| Humidity | %RH | Relative humidity measured inside the unit |
| PM2.5 | µg/m³ | Particulate matter concentration |

### Sharp — Residential Solar Power Generation (0x0279)

Sharp solar power systems expose per-string input data via manufacturer-specific EPCs. The following sensor entities are added when a Sharp device is detected:

| Entity | Unit | EPC |
|--------|------|-----|
| Input Voltage 1–4 | V | 0xF2 |
| Input Current 1–4 | A | 0xF3 |
| Input Power 1–4 | W | 0xF4 |

### Nichicon — Multiple Input PCS (0x02A5)

Nichicon Tribrid systems expose grid exchange and household consumption data via manufacturer-specific EPCs. The following sensor entities are added when a Nichicon device is detected:

| Entity | Unit | EPC |
|--------|------|-----|
| Instantaneous Grid Electric Power | W | 0xF5 |
| Instantaneous Household Consumption | W | 0xF5 (second value) |
| Cumulative Electric Energy Bought | kWh | 0xF6 |
| Cumulative Electric Energy Sold | kWh | 0xF6 (second value) |

### Sharp — Controller (0x05FF)

Sharp home energy controllers expose grid buy/sell data via manufacturer-specific EPCs. The following sensor entities are added when a Sharp device is detected:

| Entity | Unit | EPC |
|--------|------|-----|
| Instantaneous Electric Power Sold | W | 0xF2 |
| Instantaneous Electric Power Bought | W | 0xF3 |
| Cumulative Electric Energy Sold | Wh | 0xF4 |
| Cumulative Electric Energy Bought | Wh | 0xF5 |

## Data Updates

The integration uses both polling and event-driven updates:

- **Event-driven**: Devices that support property change notifications (INF frames) push state changes immediately upon receipt.
- **Adaptive property polling**: Starts from a 60-second base interval and adjusts per device using response latency and failure backoff.
- **High-frequency lane**: Instantaneous-value EPCs are sampled on a separate fast-poll loop when applicable.
- **Adaptive batch size**: When a device truncates responses, request EPCs are chunked using learned capacity.
- **Effective poll set**: Disabled entities are excluded from the runtime poll target set.
- **Device re-discovery**: Every hour via multicast, so newly joined devices are detected automatically.
- **Health monitoring**: If no ECHONET Lite frames are received for 5 minutes, a repair issue is created.

## Installation

### HACS (Recommended)

[![Open your Home Assistant instance and open a repository inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=lanpili&repository=hems_echonet_lite&category=integration)

1. Open the repository with the button above, or add `https://github.com/lanpili/hems_echonet_lite` under **HACS → Custom repositories** in the **Integration** category.
2. Select the stable `v0.10.0` release.
3. Restart Home Assistant.

### Manual

1. Copy `custom_components/echonet_lite` to your Home Assistant `custom_components` directory.
2. Restart Home Assistant.

## Prerequisites

- Home Assistant 2026.11.0 or later
- ECHONET Lite compatible devices on the same local network as Home Assistant
- UDP multicast traffic allowed on your network (address 224.0.23.0, port 3610)
- If Home Assistant is running on a multi-homed machine, configure a route for multicast traffic to 224.0.23.0 (for example, `ip route replace 224.0.23.0/32 dev eth0`)
- If running Home Assistant in a container or VM, ensure multicast traffic is properly forwarded (for example, `network_mode: host` in Docker)

## Configuration

1. Go to **Settings → Devices & Services → Add Integration**.
2. Search for **"HEMS Echonet Lite Enhanced"**.
3. Select your network interface:
   - **Auto** (`0.0.0.0`): Listen on all interfaces (recommended)
   - **Specific IP**: Bind to a particular network interface
4. The integration starts listening on the ECHONET Lite multicast group (224.0.23.0:3610) and discovers devices automatically.

> Only one instance is allowed per Home Assistant installation.

### Reconfiguration

The network interface can be changed at any time via **Settings → Devices & Services → HEMS Echonet Lite Enhanced → Reconfigure**.

## Examples

### Control air conditioning based on a schedule

Turn off the air conditioner automatically when everyone leaves home, and turn it back on shortly before someone returns.

```yaml
automation:
  - alias: "Turn off AC when everyone leaves"
    triggers:
      - trigger: state
        entity_id: group.everyone
        to: not_home
    actions:
      - action: climate.turn_off
        target:
          entity_id: climate.living_room_air_conditioner

  - alias: "Pre-cool before arriving home"
    triggers:
      - trigger: state
        entity_id: group.everyone
        to: home
    actions:
      - action: climate.set_temperature
        target:
          entity_id: climate.living_room_air_conditioner
        data:
          hvac_mode: cool
          temperature: 26
```

### Heat water during off-peak electricity hours

Schedule the electric water heater to heat water at night when electricity rates are lower.

```yaml
automation:
  - alias: "Start water heating at off-peak hours"
    triggers:
      - trigger: time
        at: "23:00:00"
    actions:
      - action: water_heater.set_operation_mode
        target:
          entity_id: water_heater.electric_water_heater
        data:
          operation_mode: auto

  - alias: "Stop water heating in the morning"
    triggers:
      - trigger: time
        at: "06:00:00"
    actions:
      - action: water_heater.set_operation_mode
        target:
          entity_id: water_heater.electric_water_heater
        data:
          operation_mode: manual_off
```

### Auto-lock the door at bedtime

Lock the electric door lock every night and send a notification if it was already unlocked.

```yaml
automation:
  - alias: "Auto-lock door at bedtime"
    triggers:
      - trigger: time
        at: "23:30:00"
    conditions:
      - condition: state
        entity_id: lock.front_door
        state: unlocked
    actions:
      - action: lock.lock
        target:
          entity_id: lock.front_door
      - action: notify.mobile_app
        data:
          message: "Front door was unlocked and has been locked automatically."
```

### Close blinds at sunset

Automatically close electrically operated blinds when the sun sets.

```yaml
automation:
  - alias: "Close blinds at sunset"
    triggers:
      - trigger: sun
        event: sunset
        offset: "-00:30:00"
    actions:
      - action: cover.close_cover
        target:
          entity_id: cover.living_room_blind
```

## Known Limitations

- Only IPv4 networks are supported.
- UDP multicast must be supported and enabled on your network.
- Some device properties may not be available if the device does not advertise them in its property map.
- Device classes that have not been tested with real hardware may not function correctly.
- Only one integration instance per Home Assistant installation is supported.

## Troubleshooting

### No devices discovered

After setting up the integration, no devices appear at all.

1. Verify your ECHONET Lite devices are powered on and connected to the network.
2. Check that UDP multicast traffic (224.0.23.0:3610) is allowed on your network.
3. If using Docker, ensure the container uses `network_mode: host` or has proper multicast routing configured.
4. Try selecting a specific network interface instead of **Auto** in the integration settings.
5. Check the Home Assistant logs for any error messages related to `echonet_lite` or `pyhems`.

### Some devices not discovered

Some ECHONET Lite devices appear, but others do not.

1. Some devices may take longer to respond. Wait a few minutes and check again, as re-discovery runs every hour.
2. Try reloading the integration from **Settings → Devices & Services → HEMS Echonet Lite Enhanced → ⋮ → Reload**.
3. Verify the device supports ECHONET Lite. Some appliances have ECHONET Lite disabled by default and require enabling via the manufacturer's app or settings.

### Devices show as unavailable

Devices were discovered but later show as unavailable.

1. Check the device's network connection and power state.
2. Verify the device has not entered a power-saving mode that disables network communication.
3. Check **Settings → System → Repairs** for any issues reported by the integration and follow the suggested resolution steps.

### Repair issues

The integration automatically creates repair issues in the following situations:

- **Runtime inactive**: No ECHONET Lite frames received for 5 minutes — check device power and network connectivity.
- **Runtime client error**: A network error occurred — use the repair flow to restart the service.

## Removing the Integration

To remove the integration, go to **Settings → Devices & Services**, select **HEMS Echonet Lite Enhanced**, and select **Delete**.

### Removing a single device

Individual devices can be removed from **Settings → Devices & Services → HEMS Echonet Lite Enhanced → (device) → Delete**, but only when the device is no longer reachable on the local network (not currently active in the integration).

If a device is still being discovered (powered on and responding), removal will be rejected. Power off the device or remove it from your network first, then try again.

## Acknowledgments

- [ECHONET Consortium](https://echonet.jp/) for the ECHONET Lite specification
- [pyhems](https://github.com/sayurin/pyhems) library for ECHONET Lite protocol handling
