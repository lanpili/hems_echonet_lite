"""DSIOT settings are memories, not proof the appliance is operating."""


def test_mode_specific_humidity_and_ventilation():
    from custom_components.echonet_lite import daikin_controls as dc

    fields = {
        "01": "0300",
        "2F": "02",
        "2D": "00",
        "2C": "0A",
        "32": "0A",
        "33": "06",
        "1C": "02",
        "36": "01",
        "20": "10000000",
        "21": "0B0000",
        "0A": "0300",
    }
    settings = dc.settings(fields)
    assert {key: item.current for key, item in settings.items()} == {
        "auto_humidity": "normal",
        "heat_humidity": "off",
        "humidify_target": "continuous",
        "ventilation": "auto",
        "vertical": "auto",
        "horizontal": "position_2",
    }
    assert settings["auto_humidity"].changes("higher") == {"2F": "03"}
    assert settings["heat_humidity"].changes("rh_45") == {"2C": "09", "2D": "01"}
    assert settings["heat_humidity"].changes("rh_50") == {"2D": "01"}
    assert settings["humidify_target"].changes("rh_50") == {"33": "01"}
    assert settings["ventilation"].changes("off") == {"36": "00"}
    assert settings["ventilation"].changes("strong") == {"1C": "01"}
    assert settings["vertical"].changes("position_4") == {"20": "04000000"}
    assert settings["horizontal"].changes("position_3") == {"21": "0C0000"}
    assert settings["vertical"].changes("auto") == {}
    assert dc.settings({}) == {}
    assert not dc.settings(
        {
            "01": "FFFF",
            "2F": "05",
            "2C": "FF",
            "2D": "01",
            "33": "06",
            "36": "01",
            "20": "10000000",
        }
    )
    assert not dc.settings({"01": "0100", "07": "FFFFFFFF", "08": "010000"})
    assert "position_7" not in settings["vertical"].options
    assert "position_6" not in settings["horizontal"].options


def _profile(leaves, *, model="TEST-AC", mode="0200", mask="2F00"):
    def group(name, children):
        return {"pn": name, "pt": 1, "pch": children}

    def item(k, v, mx, mi=None, st=0):
        return {
            "pn": "p_" + k,
            "pv": v,
            "pt": 2,
            "md": {"pt": "b", "st": st, "mi": mi, "mx": mx},
        }

    info = group("e_A001", [{"pn": "p_01", "pt": 3, "pv": model.encode()[::-1].hex()}])
    memory = group("e_3001", [item("01", mode, mask), *(item(*v) for v in leaves)])
    return {
        "fr": "/dsiot/edge/adr_0100.dgc_status",
        "rsc": 2000,
        "pc": group(
            "dgc_status",
            [{"pn": "data_model_code", "pv": 26}, group("e_1002", [info, memory])],
        ),
    }


def test_non_humidifying_profile_independent_vanes():
    from custom_components.echonet_lite import daikin_controls as dc

    leaves = [("05", "10000000", "3F808100"), ("06", "050000", "FD8101")]
    found = dc.settings(dc.parse(_profile(leaves)))
    assert set(found) == {"vertical", "horizontal"}
    assert "position_6" not in found["vertical"].options
    assert found["horizontal"].current == "position_4"
    assert found["horizontal"].changes("position_7") == {"06": "080000"}
    assert set(dc.settings(dc.parse(_profile(leaves[:1])))) == {"vertical"}
    assert not dc.settings(dc.parse(_profile([("06", "050000", "FFFFFF")])))


def test_bounded_humidity_presets_and_partial_support():
    from custom_components.echonet_lite import daikin_controls as dc

    levels = [
        ("2D", "01", "63"),
        ("2C", "09", "0A", "09", 5),
        ("32", "08", "09", "08", 5),
        ("33", "01", "42"),
    ]
    result = dc.settings(dc.parse(_profile(levels, mask="2F01")))
    assert set(result["heat_humidity"].options) == {
        "off",
        "rh_45",
        "rh_50",
        "continuous",
    }
    assert set(result["humidify_target"].options) == {"rh_40", "rh_45", "continuous"}
    assert "humidify_target" not in dc.settings(dc.parse(_profile(levels)))
    for bad in [
        ("2C", "09", "09", "0A", 5),
        ("2C", "09", "0B", "08", 5),
        ("2C", "09", "0A", "08", 1),
        ("2C", "08", "0A", "09", 5),
    ]:
        assert not dc.settings(dc.parse(_profile([levels[0], bad])))


def test_reject_malformed_schema_and_duplicate_fields():
    import pytest

    from custom_components.echonet_lite import daikin_controls as dc

    leaf = ("05", "10000000", "3F808100")
    with pytest.raises(ValueError):
        dc.parse(_profile([leaf, leaf]))
    with pytest.raises(ValueError):
        dc.parse(_profile([leaf], mode="0800"))
    with pytest.raises(ValueError):
        dc.parse(_profile([leaf], model=""))
    for key, value in (("pt", 2.0), ("md", {"pt": "b", "st": False, "mx": "3F808100"})):
        reply = _profile([leaf])
        reply["pc"]["pch"][1]["pch"][1]["pch"][1][key] = value
        assert not dc.settings(dc.parse(reply))


def test_partial_humidity_does_not_hide_existing_hems():
    from custom_components.echonet_lite import daikin

    data = {
        "daikin_extended": ["test"],
        "daikin_profiles": {"test": {"humidity": False, "quiet": False}},
    }
    assert not daikin.replaces_humidity(data, "test")
    assert daikin.replaces_humidity({"daikin_extended": ["test"]}, "test")
    assert not daikin.replaces_humidity({"daikin_extended": []}, "test")
