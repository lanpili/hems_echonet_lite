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
