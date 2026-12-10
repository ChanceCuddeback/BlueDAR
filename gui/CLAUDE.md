# CLAUDE.md — AoA Radar GUI

Context for Claude Code. Read this first, then `main.py` and `config.py`.

## What this is

A retro (green-on-black phosphor) radar display for a Raspberry Pi with a
small SPI touchscreen. It plots targets from **2D Angle-of-Arrival (azimuth +
elevation)** data and simulates the classic strobe sweeping **bottom → top**,
refreshing each blip as the strobe crosses it. RSSI drives a separate
"hot/cold" reveal mask rather than position (see Key concepts). Written in
**Pygame** for easy dev and direct 2D control of the look.

Status: working end-to-end with both a simulated feed and the real u-blox
ANT-B10 anchor over serial (`SerialSource` parses live `+UUDF:` frames —
confirmed tracking a real BLE tag). `preview.png` shows the intended look
(predates the az/el + hot/cold rework, so treat it as a look/feel
reference, not a literal current screenshot).

Two run modes, picked with `--mode` (default `test`, see `config.MODE`):
- `test` — `SimulatedSource`, wandering fake targets, no hardware needed.
- `release` — `SerialSource`, auto-detects and opens the anchor's serial
  port and shows STANDBY/SERIAL LINK depending on whether it's connected.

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
  datasource.py      # DataSource ABC, SimulatedSource, SerialSource (+UUDF: parsing), UDP stub
  selection.py       # TagSelection: which tags are shown/beep (pure logic, no Pygame)
  tag_menu.py        # TagMenu: TAGS button + touch tag list (bottom-left)
  display.py         # RadarDisplay: grid, phosphor sweep, blips, hot/cold mask, HUD/status
  audio.py           # CommitSound: plays assets/beep.mp3 on each Target.commit()
assets/
  beep.mp3           # commit sound effect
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
- **Tag filter** (`radar/selection.py`, `radar/tag_menu.py`): the TAGS
  button (bottom-left) opens a panel of big rows, one per tag discovered
  this session (names only) plus ALL (clears the selection). Rules:
  nothing selected (default) = every tag shown, **no beeps**; once tags are
  selected, only they are shown and only they beep. In the list, selected
  tags are green (`COL_SELECTED`) and unselected ones grey (`COL_UNSELECTED`).
  Tags discovered after a selection start unselected (hidden). The
  selection is keyed by tag name and outlives pruning, so a selected tag
  that drops out and returns is still selected. Tags not currently
  tracked are dimmed in the list. Taps go to the menu first
  (`TagMenu.handle_tap`); taps within `UI_TAP_DEBOUNCE` are ignored for
  the jittery resistive panel. The list holds 17 tags + ALL; beyond that
  the last cell shows "+N more" (ALL still clears everything).
- **Commit sound** (`radar/audio.py`): `CommitSound.play()` is called
  alongside a `Target.commit()` in `main.py`'s loop **for selected tags only** — one beep per blip
  update, not per frame, so simultaneous commits layer naturally across
  pygame's mixer channels. Loading/playback failures (no audio device, file
  missing) are caught and logged once; `play()` then just becomes a no-op
  rather than crashing the app. `SOUND_ENABLED=False` disables it outright.

## Real data (`SerialSource`, `radar/datasource.py`)

Fully working against the real u-blox ANT-B10 anchor:
- **Port auto-detect**: the anchor exposes 4 USB serial interfaces (FTDI
  FT4232H → `/dev/ttyUSB0-3` on Linux); the AoA stream is the 3rd
  (`SERIAL_PORT_INDEX`). `_candidate_ports()` enumerates and natural-sorts
  serial ports, excluding the Pi's own UART (`ttyAMA*`) which otherwise
  throws the index off. Confirmed correct against real hardware. Set
  `SERIAL_PORT` explicitly to bypass auto-detect if it ever picks wrong.
- **Connect/retry**: opens the port, `reset_input_buffer()`, writes
  `AT\r\n` (matches the working `read_serial.py` reference script), and
  retries every `SERIAL_RECONNECT_INTERVAL` seconds while down. A bare
  `AT` gets `ERROR`/`UNKNOWN_COMMAND` back from the anchor's u-blox AT
  command set (unlike classic Hayes modems, that's expected/harmless —
  frames stream regardless once a tag is powered on nearby).
- **Frame parsing**: `+UUDF:<tid>,<rssi>,<az>,<el>,...` (csv-parsed after
  the prefix; quoted fields like `anchor_id` are handled correctly). A
  related `+UUDFP:` (raw payload) event type is correctly ignored — it
  doesn't match the `+UUDF:` prefix. Unrecognized/malformed lines are
  skipped, not fatal.
- **Tag names**: `tid` is the tag's 6-byte Eddystone instance ID in hex.
  RadarGun tags built with a name (`tag/tag-software/tag.yaml` or
  `build.ps1 -Name`) carry it there as zero-padded ASCII; `tag_label()`
  decodes it ("424C55450000" -> "BLUE") before it becomes the target key and
  on-screen label. MAC-based IDs (first byte >= 0xC0) stay hex.
- **Moving average**: each tid keeps a time window (`deque`) of its
  readings from the last `SERIAL_AVG_WINDOW` s (0.5); `poll()` emits each
  tid's mean over its window every `SERIAL_REFRESH_RATE` s (0.1). Readings
  slide out as they age (no batch reset), so a tag moving at a steady rate
  lags by about half the window (~0.25 s) instead of being smeared across 1 s
  batches. A tid whose window empties stops being emitted, so it still ages
  out via `TARGET_MAX_AGE` pruning. Tune the window for smoothness vs lag.
- Sign conventions already match the hardware as-is, no flipping needed:
  +azimuth = right, +elevation = up, both feed straight into
  `az_el_to_screen()` which saturates out-of-frame values.

## Config knobs (`config.py`)

Look: `COL_*` palette, `GRID_MARGIN`, `GRID_DIVS_X/Y`, `FONT_SIZE`, `LABEL_OFFSET`.
Motion: `SWEEP_SPEED`, `TRAIL_FADE` (phosphor tail length), `BLIP_DECAY`.
Mapping: `FOV_AZ_DEG`, `FOV_EL_DEG`. Heat mask: `RSSI_HEAT_RANGE_DB`,
`MASK_MIN_RADIUS`, `MASK_MAX_RADIUS`. Status box: `COL_STATUS_TEST`,
`COL_STATUS_STANDBY`, `COL_STATUS_CONNECTED`. Quit button:
`QUIT_BUTTON_SIZE`. Sound: `SOUND_ENABLED`, `SOUND_FILE`, `SOUND_VOLUME`.
Tag filter: `COL_SELECTED`, `COL_UNSELECTED`, `UI_FONT_SIZE`, `TAGS_BUTTON_W/H`, `TAG_ROW_H`,
`TAG_COL_W`, `UI_TAP_DEBOUNCE`.
Serial: `SERIAL_PORT`, `SERIAL_PORT_INDEX`, `SERIAL_BAUD`,
`SERIAL_RECONNECT_INTERVAL`, `SERIAL_AVG_WINDOW`, `SERIAL_REFRESH_RATE`. Runtime: `FULLSCREEN`,
`TARGET_FPS`, `MODE`.

## Conventions

- Keep all tunables in `config.py`; modules import from it, no magic numbers.
- Rendering stays in `display.py`; data/logic never touches Pygame.
- One data hook: `TargetManager.update_target()`. Keep `poll()` non-blocking.

## TODO / roadmap

- [ ] EMA smoothing for RSSI (and az/el, if noisy) in `SerialSource`, if the
      `SERIAL_AVG_WINDOW` moving average isn't smooth enough.
- [ ] Touch input: tap a blip to pin/inspect it (on-screen quit is done).
- [ ] Optional **polar** display mode (range rings + rotating radial sweep) as
      an alternative to the linear grid — swap `geometry.py`, add a mode flag.
- [ ] Range/bearing tick labels on the grid axes.
- [ ] Perf: `_draw_blip` allocates a halo Surface per blip per frame. Fine for
      a handful of targets on a Pi 4/5; pre-render/cache halos if target count
      grows or FPS drops.
- [ ] Fixed-timestep option if sweep speed should be frame-rate independent
      under load (currently dt-scaled, which is already stable).
