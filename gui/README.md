# AoA Radar GUI

A retro green-on-black radar display for a Raspberry Pi + SunFounder 3.5"
480×320 SPI touchscreen. Plots targets from 2D Angle-of-Arrival + RSSI and
runs the classic strobe sweeping bottom → top, refreshing each blip as the
strobe crosses it. Built with Pygame.

![preview](preview.png)

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py            # Esc or Q to quit
```

Ships with a **simulated data feed**, so it runs on a laptop with no
hardware. Set `FULLSCREEN = True` in `config.py` when running on the Pi.

## How it works

- Data source → `TargetManager.update_target(tid, angle, rssi)` keeps the
  latest reading per target.
- A blip only **moves** when the rising strobe crosses its position; between
  passes it holds and fades (phosphor persistence).
- `x` comes from AoA (across the field of view), `y` from RSSI (near/strong at
  the bottom, far/weak at the top).

Tweak look and behavior in **`config.py`** (colors, sweep speed, fade, FOV,
RSSI calibration).

## Adding a real feed

Implement `poll()` on a `DataSource` subclass in `radar/datasource.py`
returning `[(tid, angle_deg, rssi), ...]`, then swap the source in `main.py`.
`SerialSource` and `UDPSource` stubs are there to fill in.

## Raspberry Pi display setup + dev notes

See **`CLAUDE.md`** — it covers the SunFounder `MHS35IPS` driver install, the
"don't apt-upgrade after install" gotcha, running under X vs console, the
architecture, and a TODO roadmap.
