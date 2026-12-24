"""Recognized Daikin local wire formats. Reject ambiguous nodes and unknown codes."""

import re
from dataclasses import dataclass

TARGET = "/dsiot/edge/adr_0100.dgc_status"
FAN = {"0100": "p_0A", "0200": "p_09", "0300": "p_26", "0000": "p_28"}
VANES = {
    "0300": ("20", "21"),
    "0100": ("07", "08"),
    "0200": ("05", "06"),
    "0500": ("22", "23"),
    "0000": ("24", "25"),
    "0800": ("29", "2A"),
}


def child(parent, name):
    (child,) = [v for v in parent["pch"] if v["pn"] == name]
    return child


_VERTICAL = {
    "05": "7F805900",
    "07": "7F805500",
    "20": "7F805100",
    "22": "7F805900",
    "24": "7F805800",
    "29": "7F805100",
}


@dataclass(frozen=True)
class Memory:
    """Only validated leaves. Include the schema in equality for HA updates."""

    values: dict[str, str]
    masks: dict[str, str]
    model: str
    bounds: dict[str, range]


def parse(reply):
    """Identify known encodings per field, not by a marketing model number."""
    tree = reply["pc"]
    code = child(tree, "data_model_code")["pv"]
    if (
        reply["fr"] != TARGET
        or tree["pn"] != "dgc_status"
        or type(code) is not int
        or code != 26
    ):
        raise ValueError("Unsupported Daikin profile")
    indoor = child(tree, "e_1002")
    raw = child(child(indoor, "e_A001"), "p_01")["pv"]
    if not isinstance(raw, str) or not re.fullmatch(r"[0-9A-Fa-f]{2,60}", raw):
        raise ValueError("Unsupported Daikin profile")
    model = bytes.fromhex(raw)[::-1].rstrip(b"\x00").decode("ascii")
    if not re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{1,29}", model):
        raise ValueError("Unsupported Daikin profile")
    fields, masks, seen = {}, {}, set()
    bounds = {}
    group = child(indoor, "e_3001")["pch"]
    for leaf in group:
        name = leaf["pn"]
        if not re.fullmatch(r"p_[0-9A-F]{2}", name) or name in seen:
            raise ValueError("Unsupported Daikin profile")
        seen.add(name)
        key = name[2:]
        md = leaf.get("md")
        value = leaf.get("pv")
        if (
            type(leaf.get("pt")) is not int
            or leaf["pt"] != 2
            or not isinstance(value, str)
            or not isinstance(md, dict)
            or type(md.get("st")) is not int
            or md.get("pt") != "b"
            or not isinstance(md.get("mx"), str)
        ):
            continue
        if key in ("2C", "32"):
            levels = ("08", "09", "0A")
            if (
                md.get("st") != 5
                or md.get("mi") not in levels
                or md["mx"] not in levels
            ):
                continue
            valid = range(int(md["mi"], 16), int(md["mx"], 16) + 1)
            if value not in levels or int(value, 16) not in valid:
                continue
            bounds[key] = valid
        else:
            step, minimum = (1, "00") if key == "36" else (0, None)
            if md.get("st") != step or md.get("mi") != minimum:
                continue
        masks[key] = md["mx"]
        fields[key] = value
    mode = fields.get("01")
    if (
        mode not in VANES
        or masks["01"] not in ("2F00", "2F01")
        or (mode == "0800" and masks["01"] != "2F01")
    ):
        raise ValueError("Unsupported Daikin profile")
    if masks["01"] != "2F01":
        fields.pop("32", None)
    vertical, horizontal = VANES[mode]
    accepted = {
        "2F": ("1D",),
        "2D": ("63",),
        "33": ("42",),
        "1C": ("06",),
        "36": ("01",),
        vertical: (_VERTICAL[vertical], "3F800000" if mode == "0000" else "3F808100"),
        horizontal: ("7FFF01", "FD8101"),
    }
    for key, allowed in accepted.items():
        if masks.get(key) not in allowed:
            fields.pop(key, None)
    return Memory(fields, masks, model, bounds)


def quiet_fields(memory):
    """Return fan memories that support known values and the Quiet bit."""
    found = {}
    for mode, field in FAN.items():
        key = field[2:]
        value = memory.values.get(key)
        mask = memory.masks.get(key)
        if mask in ("F80C", "000C") and (
            value in ("0A00", "0B00")
            or (mask == "F80C" and value in ("0300", "0400", "0500", "0600", "0700"))
        ):
            found[mode] = (field, value)
    return found
