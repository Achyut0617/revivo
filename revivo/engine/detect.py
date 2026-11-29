"""Work out which phone is connected: brand family, skin, Android version, users."""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .rulebook import Rulebook

_PROP = re.compile(r"^\[([^\]]+)\]:\s*\[(.*)\]\s*$")
_USER = re.compile(r"UserInfo\{(\d+):")


@dataclass
class DeviceInfo:
    brand_id: str
    brand_raw: str
    manufacturer: str
    model: str
    android: str
    skin: str
    skin_version: str
    users: list[int] = field(default_factory=lambda: [0])

    def to_dict(self) -> dict:
        return asdict(self)


def parse_getprop(text: str) -> dict[str, str]:
    props: dict[str, str] = {}
    for line in text.splitlines():
        m = _PROP.match(line.strip())
        if m:
            props[m.group(1)] = m.group(2)
    return props


def match_brand(rb: Rulebook, brand: str, manufacturer: str) -> str:
    for value in (brand, manufacturer):
        v = value.strip().lower()
        if not v:
            continue
        for b in rb.brands.values():
            if v in b.detect:
                return b.id
    return "unknown"


def _shell(adb, cmd: str) -> str:
    try:
        res = adb.shell(cmd)
    except Exception:
        return ""
    return res.out if res.ok else ""


def detect(adb, rb: Rulebook) -> DeviceInfo:
    props = parse_getprop(_shell(adb, "getprop"))
    brand_raw = props.get("ro.product.brand", "")
    manufacturer = props.get("ro.product.manufacturer", "")
    bid = match_brand(rb, brand_raw, manufacturer)
    skin, skin_version = "unknown", ""
    if bid != "unknown":
        b = rb.brands[bid]
        skin = b.skin_name
        key = next((k for k in b.skin_props if props.get(k, "").strip()), None)
        if key:
            skin, skin_version = b.skin_prop_names.get(key, b.skin_name), props[key].strip()
    users = sorted({int(n) for n in _USER.findall(_shell(adb, "pm list users"))}) or [0]
    return DeviceInfo(bid, brand_raw, manufacturer, props.get("ro.product.model", ""),
                      props.get("ro.build.version.release", ""), skin, skin_version, users)
