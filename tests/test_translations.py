"""Check that Simplified Chinese covers the integration's translation keys."""

import json
from pathlib import Path
from string import Formatter

TRANSLATIONS = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "echonet_lite"
    / "translations"
)


def _labels(data, prefix=()):
    for key, value in data.items():
        path = (*prefix, key)
        if isinstance(value, dict):
            yield from _labels(value, path)
        else:
            yield path, value


def test_simplified_chinese_has_all_keys_and_preserves_placeholders():
    english = dict(_labels(json.loads((TRANSLATIONS / "en.json").read_text())))
    chinese = dict(_labels(json.loads((TRANSLATIONS / "zh-Hans.json").read_text())))

    assert chinese.keys() == english.keys()
    formatter = Formatter()
    for path, source in english.items():
        assert isinstance(chinese[path], str) and chinese[path].strip(), path
        assert sorted(
            field for _, field, _, _ in formatter.parse(chinese[path]) if field
        ) == sorted(field for _, field, _, _ in formatter.parse(source) if field), path


def test_daikin_quiet_only_relabels_opted_in_ac():
    for name, quiet in (("en", "Quiet"), ("ja", "しずか"), ("zh-Hans", "安静")):
        data = json.loads((TRANSLATIONS / f"{name}.json").read_text())
        climate = data["entity"]["climate"]
        labels = climate["daikin_climate"]["state_attributes"]["fan_mode"]["state"]
        assert labels["level_1"] == quiet
        assert (
            climate["climate"]["state_attributes"]["fan_mode"]["state"]["level_1"]
            != quiet
        )
        assert data["config"]["step"]["reconfigure"]["data"]["daikin_quiet"]
        assert data["exceptions"]["daikin_unconfirmed"]["message"]


def test_daikin_combined_localization():
    for file in [
        TRANSLATIONS.parent / "strings.json",
        *(TRANSLATIONS / f"{lang}.json" for lang in ["en", "ja", "zh-Hans"]),
    ]:
        data = json.loads(file.read_text())
        step = data["config"]["step"]["reconfigure"]
        assert (
            step["data"]["daikin_extended"]
            and step["data_description"]["daikin_extended"]
        )
        assert data["config"]["error"]["daikin_unsupported"]
        assert data["exceptions"]["daikin_setting_unconfirmed"]["message"]
        for key in (
            "auto_humidity",
            "heat_humidity",
            "humidify_target",
            "ventilation",
            "vertical",
            "horizontal",
        ):
            detail = data["entity"]["select"]["dsiot_" + key]
            assert detail["name"] and all(detail["state"].values())
        assert "off" not in data["entity"]["select"]["dsiot_humidify_target"]["state"]
        assert data["entity"]["sensor"]["dsiot_compressor_status"]["state"]["running"]
        assert data["entity"]["sensor"]["dsiot_compressor_frequency"]["name"]


def test_daikin_horizontal_profiles():
    for file in [
        TRANSLATIONS.parent / "strings.json",
        *(TRANSLATIONS / f"{lang}.json" for lang in ["en", "ja", "zh-Hans"]),
    ]:
        data = json.loads(file.read_text())
        states = data["entity"]["select"]["dsiot_horizontal"]["state"]
        assert len({states[f"position_{i}"] for i in range(1, 8)}) == 7
        assert (
            "DSIOT"
            in data["config"]["step"]["reconfigure"]["data_description"][
                "daikin_extended"
            ]
        )
