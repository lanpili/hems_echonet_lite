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
