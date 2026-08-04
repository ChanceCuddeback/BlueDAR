# CLAUDE.md — AoA Radar GUI

Context for Claude Code. Read this first, then `main.py` and `config.py`.

## What this is

A retro (green-on-black phosphor) radar display for a Raspberry Pi with a
small SPI touchscreen. It plots targets from **2D Angle-of-Arrival (azimuth +
elevation)** data and simulates the classic strobe sweeping **bottom → top**,
refreshing each blip as the strobe crosses it. RSSI drives a separate
"hot/cold" reveal mask rather than position (see Key concepts). Written in
**Pygame** for easy dev and direct 2D control of the look.

Status: working first pass with a built-in simulated data feed. Real
hardware link (`SerialSource`) opens the port and tracks connection status,
but the on-wire frame protocol itself is still unimplemented — see TODO.
`preview.png` shows the intended look (predates the az/el + hot/cold rework,
so treat it as a look/feel reference, not a literal current screenshot).

Two run modes, picked with `--mode` (default `test`, see `config.MODE`):
- `test` — `SimulatedSource`, wandering fake targets, no hardware needed.
- `release` — `SerialSource`, opens the real serial port and shows
  STANDBY/SERIAL LINK depending on whether it's connected; no target data
  flows yet since frame parsing is still TODO.

Not auto-started at boot. Launched on demand from the **"AoA Radar" desktop
icon** (double-tap on the touchscreen) or the **"Pi: Run Radar"** VS Code
task — see "Launching on the Pi" below.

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
python main.py                       # test mode (simulated data), Esc or Q quits
python main.py --mode release        # real serial feed (once SerialSource is implemented)
```
- **In the Pi desktop session:** runs as-is. Set `FULLSCREEN = True` in
  `config.py` for the deployed look.
- **From console (no X):** you may need to pick an SDL driver, e.g.
  `SDL_VIDEODRIVER=kmsdrm python main.py` (or `fbcon`).
- **Dev on a laptop:** runs anywhere Pygame runs — the simulated source needs
  no hardware. For headless CI, `SDL_VIDEODRIVER=dummy`.

## Launching on the Pi

The app does **not** autostart at boot (it used to; that was replaced with
manual launch by request). The Pi still boots straight to the desktop
(lightdm autologin, see root `CLAUDE.md`) so the icon is there to tap, but
nothing runs until you do.

- **Desktop icon:** `gui/desktop/radar-gui.desktop` is the source of truth,
  deployed to `~/Desktop/radar-gui.desktop` by `scripts/deploy-to-pi.ps1`
  (which also `chmod +x`s it and marks it `gio` "trusted" so double-tapping
  it on the touchscreen launches directly with no warning dialog). It runs
  `run.sh --mode release`.
- **VS Code task:** "Pi: Run Radar" (`scripts/run-on-pi.ps1`) stops any
  running instance and launches it over SSH in the foreground, defaulting to
  `--mode test` — for dev iteration without walking over to the Pi.
- A deploy (`scripts/deploy-to-pi.ps1`) stops any instance left running and
  refreshes the icon; it does **not** relaunch the app automatically.

## Architecture (file map)

```
main.py              # loop: poll source -> sweep -> commit crossed -> decay -> draw
config.py            # ALL tunables (colors, geometry, speeds, FOV, heat mask)
radar/
  geometry.py        # azimuth+elevation -> (x,y) pixels, saturating out-of-frame
  target.py          # Target dataclass + TargetManager (sweep-commit model, heat)
  datasource.py      # DataSource ABC, SimulatedSource, SerialSource, UDP stub
  display.py         # RadarDisplay: grid, phosphor sweep, blips, hot/cold mask, HUD/status
desktop/
  radar-gui.desktop  # source of truth for the Pi's "AoA Radar" desktop icon
run.sh               # launcher: resolves DISPLAY/XAUTHORITY, execs main.py
preview.png          # reference screenshot of the intended look/feel
```

Data flow: `DataSource.poll()` → `TargetManager.update_target(tid, az, el, rssi)`
(updates *live* values only, latches `baseline_rssi` the first time a tid is
seen) → strobe crosses a target's live y → `Target.commit()` (blip snaps to
that spot, brightness → 1.0) → `decay()` each frame dims it until the next
pass. `Target.heat` is read live every frame regardless of commit state.

## Key concepts / decisions

- **Sweep-commit model** (`target.py`): fresh readings flow in continuously,
  but a blip only *moves* when the strobe crosses its live position. Between
  passes it holds position and fades — authentic "stale until swept" radar.
- **Coordinate mapping** (`geometry.py`) is **linear/cartesian**, matching the
  sonar look the user asked for: `x` from azimuth, `y` from elevation (up =
  top of grid) — a true 2D angular plot. Readings outside `FOV_AZ_DEG` /
  `FOV_EL_DEG` are **saturated** (clamped) to the nearest edge rather than
  dropped, so an out-of-frame target still shows up pinned to the boundary.
  *If a true polar display is wanted later, replace this module only —
  everyone else calls `az_el_to_screen()`.*
- **RSSI → "hot/cold" mask, not position** (`target.py` / `display.py`):
  RSSI no longer maps to distance. Each target latches its first-ever RSSI
  reading as `baseline_rssi` when it's first seen; `Target.heat` (0..1)
  tracks, live, how far the *current* reading has improved relative to that
  baseline (`RSSI_HEAT_RANGE_DB` = dB improvement for heat 1.0). `heat`
  drives a per-blip halo radius/brightness in `_draw_blip` — small and dim
  at baseline ("cold"), wide and bright the closer/stronger it gets ("hot").
  It tracks live in both directions (cools back down too), it isn't a
  high-water-mark.
- **Phosphor persistence** (`display.py`) uses a persistent `trail` surface
  faded each frame with `fill(..., BLEND_RGBA_SUB)`; the sweep is drawn bright
  onto it and decays. Blip glow is a per-blip alpha halo scaled by brightness
  *and* heat.
- **Crossing detection**: `RadarDisplay.crossed(y)` checks if `y` fell between
  the previous and current sweep positions this frame; the wrap-to-bottom is
  deliberately *not* counted as a crossing.
- **Status box** (`display.py::_draw_status`, top-right): renders
  `DataSource.status()` — `"test"` / `"standby"` / `"connected"` — as a
  colored, bordered label (`STATUS_STYLES`). Queried fresh every frame in
  `main.py`'s loop and passed into `render()`, so it updates live (e.g. the
  moment `SerialSource` opens the port, STANDBY flips to SERIAL LINK with no
  restart needed). There's no more targets-count HUD line — removed in
  favor of this.
- **On-screen quit button** (`display.py::_draw_quit_button`, bottom-right):
  the deployed touchscreen has no keyboard, so this is the primary way to
  close the app there (Esc/Q still work when a keyboard is attached).
  `RadarDisplay.quit_rect` is hit-tested in `main.py` against
  `pygame.MOUSEBUTTONDOWN` events — the resistive touch panel surfaces taps
  as ordinary mouse clicks under X11, no separate touch-event handling
  needed.

## Plugging in real data (main next step)

`SerialSource` (`radar/datasource.py`) already opens the port and tracks
link status for the STANDBY/SERIAL LINK indicator, retrying every
`RECONNECT_INTERVAL` seconds while down. What's left is the on-wire frame
protocol: fill in `poll()` to read available bytes, parse
tid/azimuth/elevation/rssi frames, keep a dict of the newest value per tid,
and return `[(tid, azimuth_deg, elevation_deg, rssi), ...]`. On a read
error, close the port and drop `self._serial` back to `None` so `status()`
falls back to standby. Run with `python main.py --mode release` (or the
desktop icon, which already launches in release mode).
- Serial is the likely path from a u-blox ANT-B10 anchor + BLE 5.1 AoA tag;
  parse frames into newest-value-per-tid and return them.
- Conventions the mapping expects: `azimuth_deg`/`elevation_deg` in degrees,
  0 = straight ahead / level. Out-of-frame values don't need pre-clamping —
  `az_el_to_screen()` saturates them. `rssi` in dBm (negative); smooth noisy
  RSSI (EMA) before returning it, since `Target.heat` reacts to it directly
  frame-to-frame with no smoothing of its own.

## Config knobs (`config.py`)

Look: `COL_*` palette, `GRID_MARGIN`, `GRID_DIVS_X/Y`, `FONT_SIZE`.
Motion: `SWEEP_SPEED`, `TRAIL_FADE` (phosphor tail length), `BLIP_DECAY`.
Mapping: `FOV_AZ_DEG`, `FOV_EL_DEG`. Heat mask: `RSSI_HEAT_RANGE_DB`,
`MASK_MIN_RADIUS`, `MASK_MAX_RADIUS`. Status box: `COL_STATUS_TEST`,
`COL_STATUS_STANDBY`, `COL_STATUS_CONNECTED`. Quit button:
`QUIT_BUTTON_SIZE`. Runtime: `FULLSCREEN`, `TARGET_FPS`, `MODE`,
`SERIAL_PORT`, `SERIAL_BAUD`.

## Conventions

- Keep all tunables in `config.py`; modules import from it, no magic numbers.
- Rendering stays in `display.py`; data/logic never touches Pygame.
- One data hook: `TargetManager.update_target()`. Keep `poll()` non-blocking.

## TODO / roadmap

- [ ] Implement the `SerialSource.poll()` frame protocol (port-open/status
      tracking is already done, see "Plugging in real data").
- [ ] EMA smoothing for RSSI (and az/el, if noisy) in `SerialSource` itself.
- [ ] Touch input: tap a blip to pin/inspect it (on-screen quit is done).
- [ ] Optional **polar** display mode (range rings + rotating radial sweep) as
      an alternative to the linear grid — swap `geometry.py`, add a mode flag.
- [ ] Range/bearing tick labels on the grid axes.
- [ ] Perf: `_draw_blip` allocates a halo Surface per blip per frame. Fine for
      a handful of targets on a Pi 4/5; pre-render/cache halos if target count
      grows or FPS drops.
- [ ] Fixed-timestep option if sweep speed should be frame-rate independent
      under load (currently dt-scaled, which is already stable).
