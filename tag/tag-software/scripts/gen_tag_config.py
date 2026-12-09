"""Validate tag.yaml and turn it into a Kconfig fragment.

Called by CMakeLists.txt at configure time:
    gen_tag_config.py --config tag.yaml [--name NAME] --out tag_config.conf

--name (from -DTAG_NAME / build.ps1 -Name) overrides the YAML name when it
is not empty. The fragment is only rewritten when its content changes, so an
unchanged config does not force a rebuild.
"""
import argparse
import re
import sys

import yaml

TX_POWER_STEPS = [-40, -20, -16, -12, -8, -4, 0, 2, 3, 4, 5, 6, 7, 8]
NAME_RE = re.compile(r"^[A-Za-z0-9_.-]{1,6}$")

SCHEMA = {
    "name": None,
    "transmit": {"power_dbm": None, "interval_ms": None},
    "led": {"brightness_percent": None, "blink_interval_ms": None, "blink_on_ms": None},
}


def fail(msg):
    sys.stderr.write(f"tag config error: {msg}\n")
    sys.exit(1)


def check_keys(data, schema, where):
    if not isinstance(data, dict):
        fail(f"{where or 'top level'} must be a mapping")
    for key in data:
        if key not in schema:
            fail(f"unknown key '{where}{key}' (expected one of: {', '.join(schema)})")
    for key, sub in schema.items():
        if key not in data:
            fail(f"missing key '{where}{key}'")
        if isinstance(sub, dict):
            check_keys(data[key], sub, f"{where}{key}.")


def get_int(data, section, key, lo, hi):
    v = data[section][key]
    if isinstance(v, bool) or not isinstance(v, int):
        fail(f"{section}.{key} must be a whole number, got {v!r}")
    if not lo <= v <= hi:
        fail(f"{section}.{key} = {v} is out of range {lo}..{hi}")
    return v


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    try:
        with open(args.config, encoding="utf-8") as f:
            data = yaml.safe_load(f)
    except OSError as e:
        fail(f"cannot read {args.config}: {e}")
    except yaml.YAMLError as e:
        fail(f"{args.config} is not valid YAML: {e}")
    check_keys(data, SCHEMA, "")

    name = args.name if args.name else data["name"]
    if name is None:
        name = ""
    if not isinstance(name, str):
        fail(f"name must be text, got {name!r}: put it in quotes, e.g. name: \"007\"")
    if name and not NAME_RE.match(name):
        fail(f"name '{name}' must be 1-6 characters from A-Z a-z 0-9 _ . -")

    power = get_int(data, "transmit", "power_dbm", -40, 8)
    if power not in TX_POWER_STEPS:
        fail(f"transmit.power_dbm = {power} is not a supported step: {TX_POWER_STEPS}")
    interval = get_int(data, "transmit", "interval_ms", 8, 10000)
    brightness = get_int(data, "led", "brightness_percent", 0, 100)
    blink_interval = get_int(data, "led", "blink_interval_ms", 0, 60000)
    blink_on = get_int(data, "led", "blink_on_ms", 1, 60000)
    if blink_interval and blink_on >= blink_interval:
        fail("led.blink_on_ms must be shorter than led.blink_interval_ms")

    device_name = f"RadarGun {name}" if name else "RadarGun Tag"
    fragment = (
        f"# Generated from {args.config} by gen_tag_config.py. Do not edit.\n"
        f'CONFIG_TAG_NAME="{name}"\n'
        f'CONFIG_BT_DEVICE_NAME="{device_name}"\n'
        f"CONFIG_TAG_TX_POWER_DBM={power}\n"
        f"CONFIG_TAG_PER_ADV_INT_MS={interval}\n"
        f"CONFIG_TAG_LED_BRIGHTNESS_PCT={brightness}\n"
        f"CONFIG_TAG_LED_BLINK_INTERVAL_MS={blink_interval}\n"
        f"CONFIG_TAG_LED_BLINK_ON_MS={blink_on}\n"
    )
    try:
        with open(args.out, encoding="utf-8") as f:
            unchanged = f.read() == fragment
    except OSError:
        unchanged = False
    if not unchanged:
        with open(args.out, "w", encoding="utf-8", newline="\n") as f:
            f.write(fragment)

    shown = name if name else "<MAC address>"
    print(f"RadarGun tag: name {shown}, {power} dBm every {interval} ms, "
          f"LED {brightness}% blink {blink_on}/{blink_interval} ms")


if __name__ == "__main__":
    main()
