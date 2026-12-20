"""The test harness must not load the vulnerable upstream JSON binary."""

from importlib import metadata

import pytest


def test_json_backend():
    import orjson

    with pytest.raises(metadata.PackageNotFoundError):
        metadata.version("orjson")

    import meteorjson

    assert orjson.loads is meteorjson.loads
    assert orjson.dumps is meteorjson.dumps
