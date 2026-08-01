# CLAUDE.md — AoA Radar GUI

Context for Claude Code. Read this first, then `main.py` and `config.py`.

## What this is

A retro (green-on-black phosphor) radar display for a Raspberry Pi with a
small SPI touchscreen. It plots targets from **2D Angle-of-Arrival (AoA) +
RSSI** data and simulates the classic strobe sweeping **bottom → top**,
refreshing each blip as the strobe crosses it. Written in **Pygame** for
easy dev and direct 2D control of the look.

Status: working first pass with a built-in simulated data feed. No real
hardware feed yet (stubs exist). `preview.png` shows the intended look.

## Hardware / display

- **Panel:** SunFounder 3.5" 480×320 IPS SPI touchscreen (driver: `MHS35IPS`,
  overlay `dtoverlay=mhs35ips`). Resistive touch + stylus. ~50 FPS over SPI,
  16-bit color (RGB565). Rotatable 0/90/180/270.
- **Pi:** 4B or 5 (per SunFounder; 3B+/Zero2W need Bullseye).
- **Key point for rendering:** the SunFounder driver makes the SPI panel the
  Pi's **primary framebuffer** (the desktop shows up on it). So Pygame just
  opens a normal 480×320 window/fullscreen and renders to it — no
  `/dev/fb1` mirroring or `SDL_FBDEV` juggling needed in the common case.

Driver install (Raspberry Pi OS), from SunFounder docs:
```bash
sudo rm -rf LCD-show
git clone https://github.com/sunfounder/LCD-show.git
chmod -R 755 LCD-show
cd LCD-show/
sudo ./MHS35IPS-show          # reboots onto the 3.5" screen
# rotate later with: sudo ./rotate.sh 90   (0/90/180/270)
```
⚠️ **Do not `sudo apt update/upgrade` after installing the driver** — a kernel
bump can break the SPI display driver (SunFounder's own warning). HDMI and the
3.5" panel can't be used at once; unplug HDMI to use the SPI screen.

## Run

From the project root:
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python main.py                # Esc or Q quits
```
- **In the Pi desktop session:** runs as-is. Set `FULLSCREEN = True` in
  `config.py` for the deployed look.
- **From console (no X):** you may need to pick an SDL driver, e.g.
  `SDL_VIDEODRIVER=kmsdrm python main.py` (or `fbcon`).
- **Dev on a laptop:** runs anywhere Pygame runs — the simulated source needs
  no hardware. For headless CI, `SDL_VIDEODRIVER=dummy`.

## Architecture (file map)

```
main.py              # loop: poll source -> sweep -> commit crossed -> decay -> draw
config.py            # ALL tunables (colors, geometry, speeds, RSSI mapping)
radar/
  geometry.py        # angle+rssi -> (x,y) pixels; RSSI -> distance
  target.py          # Target dataclass + TargetManager (the sweep-commit model)
  datasource.py      # DataSource ABC, SimulatedSource, Serial/UDP stubs
  display.py         # RadarDisplay: grid, phosphor sweep, blips, HUD
preview.png          # reference screenshot of the intended look
```

Data flow: `DataSource.poll()` → `TargetManager.update_target(tid, angle, rssi)`
(updates *live* values only) → strobe crosses a target's live y →
`Target.commit()` (blip snaps to that spot, brightness → 1.0) →
`decay()` each frame dims it until the next pass.

## Key concepts / decisions

- **Sweep-commit model** (`target.py`): fresh readings flow in continuously,
  but a blip only *moves* when the strobe crosses its live position. Between
  passes it holds position and fades — authentic "stale until swept" radar.
- **Coordinate mapping** (`geometry.py`) is **linear/cartesian**, matching the
  sonar look the user asked for: `x` from AoA across the FOV, `y` from RSSI
  (near/strong = bottom, far/weak = top), so the bottom→top strobe reveals
  near targets first. *If a true polar display is wanted later, replace this
  module only — everyone else calls `angle_rssi_to_screen()`.*
- **Phosphor persistence** (`display.py`) uses a persistent `trail` surface
  faded each frame with `fill(..., BLEND_RGBA_SUB)`; the sweep is drawn bright
  onto it and decays. Blip glow is a per-blip alpha halo scaled by brightness.
- **Crossing detection**: `RadarDisplay.crossed(y)` checks if `y` fell between
  the previous and current sweep positions this frame; the wrap-to-bottom is
  deliberately *not* counted as a crossing.

## Plugging in real data (main next step)

The whole hardware side is one method. Implement `poll()` on a `DataSource`
subclass in `radar/datasource.py`, returning `[(tid, angle_deg, rssi), ...]`,
then swap the source line in `main.py`:
```python
source = SerialSource(port="/dev/ttyACM0")   # instead of SimulatedSource(...)
```
- `SerialSource` / `UDPSource` are stubbed with the intended shape. Serial is
  the likely path from a u-blox ANT-B10 anchor + BLE 5.1 AoA tag; parse frames
  into newest-value-per-tid and return them.
- Conventions the mapping expects: `angle_deg` in −FOV/2..+FOV/2 (0 = ahead),
  `rssi` in dBm (negative). Smooth noisy RSSI (EMA) before returning it, and
  calibrate `RSSI_NEAR`/`RSSI_FAR` in `config.py` to your environment.

## Config knobs (`config.py`)

Look: `COL_*` palette, `GRID_MARGIN`, `GRID_DIVS_X/Y`, `FONT_SIZE`.
Motion: `SWEEP_SPEED`, `TRAIL_FADE` (phosphor tail length), `BLIP_DECAY`.
Mapping: `FOV_DEG`, `RSSI_NEAR`, `RSSI_FAR`. Runtime: `FULLSCREEN`, `TARGET_FPS`.

## Conventions

- Keep all tunables in `config.py`; modules import from it, no magic numbers.
- Rendering stays in `display.py`; data/logic never touches Pygame.
- One data hook: `TargetManager.update_target()`. Keep `poll()` non-blocking.

## TODO / roadmap

- [ ] Implement `SerialSource` (pyserial) for the ANT-B10 / tag feed.
- [ ] EMA smoothing + RSSI→distance calibration; expose constants in config.
- [ ] Touch input (resistive): tap a blip to pin/inspect it, on-screen quit.
- [ ] Optional **polar** display mode (range rings + rotating radial sweep) as
      an alternative to the linear grid — swap `geometry.py`, add a mode flag.
- [ ] Range/bearing tick labels on the grid axes.
- [ ] Perf: `_draw_blip` allocates a halo Surface per blip per frame. Fine for
      a handful of targets on a Pi 4/5; pre-render/cache halos if target count
      grows or FPS drops.
- [ ] Fixed-timestep option if sweep speed should be frame-rate independent
      under load (currently dt-scaled, which is already stable).
