# AoA Radar GUI

A retro green-on-black radar display for a Raspberry Pi + SunFounder 3.5"
480×320 SPI touchscreen. Plots targets from 2D Angle-of-Arrival (azimuth +
elevation) and runs the classic strobe sweeping bottom → top, refreshing
each blip as the strobe crosses it. RSSI drives a "hot/cold" reveal glow
instead of position. Built with Pygame.

![preview](preview.png)

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py                   # test mode: simulated data, Esc or Q to quit
python main.py --mode release    # real serial feed (once SerialSource is implemented)
```

Ships with a **simulated data feed** (`--mode test`, the default), so it
runs on a laptop with no hardware. Set `FULLSCREEN = True` in `config.py`
when running on the Pi.

## How it works

- Data source → `TargetManager.update_target(tid, azimuth, elevation, rssi)`
  keeps the latest reading per target.
- A blip only **moves** when the rising strobe crosses its position; between
  passes it holds and fades (phosphor persistence).
- `x` comes from azimuth, `y` from elevation (up = top of the grid) — a true
  2D angular plot. Readings outside the configured field of view are
  **saturated** (clamped) to the edge rather than dropped.
- RSSI is **not** position. Each target latches its first RSSI reading as a
  baseline; a "hot/cold" halo grows and brightens as the live reading
  improves relative to that baseline, and shrinks back down if it weakens —
  a tunnel-vision-style reveal rather than an absolute distance readout.
- A status box top-right shows **TEST MODE** / **STANDBY** / **SERIAL LINK**,
  reflecting the data source's live connection state.
- An **"X" button** bottom-right closes the app — the touchscreen has no
  keyboard, so this is the way to quit there (Esc/Q still work with one).

Tweak look and behavior in **`config.py`** (colors, sweep speed, fade, FOV,
heat mask range/size).

## Adding a real feed

`SerialSource` (`radar/datasource.py`) already opens the serial port and
tracks link status for the STANDBY/SERIAL LINK indicator — what's left is
the on-wire frame protocol in `poll()`: parse tid/azimuth/elevation/rssi
frames and return `[(tid, azimuth_deg, elevation_deg, rssi), ...]`. Run with
`--mode release` once it's wired up (or use the desktop icon on the Pi,
which already launches in release mode).

## Running on the Pi

Not autostarted at boot — launch it from the **"AoA Radar" desktop icon**
(double-tap on the touchscreen; deployed from `desktop/radar-gui.desktop`)
or the VS Code **"Pi: Run Radar"** task.

## Raspberry Pi display setup + dev notes

See **`CLAUDE.md`** — it covers the SunFounder `MHS35IPS` driver install, the
"don't apt-upgrade after install" gotcha, running under X vs console, the
architecture, and a TODO roadmap.
