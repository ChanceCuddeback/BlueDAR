"""
Central configuration for the AoA radar GUI.

Every tunable lives here so the render/data code stays clean. Edit these
values to change look and behavior without touching the modules in radar/.
"""

# --- display ---------------------------------------------------------------
SCREEN_W = 480          # native width of the SunFounder 3.5" panel
SCREEN_H = 320          # native height
FULLSCREEN = True       # set True when running on the Pi's 3.5" screen
TARGET_FPS = 50         # panel does up to ~50 FPS over SPI; 30 leaves headroom

# --- deployment mode ---------------------------------------------------
# "test":    SimulatedSource -- wandering fake targets, no hardware needed.
# "release": SerialSource -- reads real AoA/RSSI frames from the anchor.
# Overridden by the --mode command-line flag; this is just the default.
MODE = "test"

# --- serial link (release mode) ---------------------------------------------
# The anchor exposes 4 USB serial interfaces; the AoA/RSSI stream we want is
# the 3rd. SERIAL_PORT = None auto-detects it (3rd of the enumerated serial
# ports, sorted, excluding the Pi's own built-in UART) and re-scans every
# SERIAL_RECONNECT_INTERVAL seconds until it's plugged in. If auto-detect
# ever picks the wrong port, set SERIAL_PORT to an explicit device path
# ("/dev/ttyUSB2") or COM port ("COM7") to hard-code it instead.
SERIAL_PORT = None
SERIAL_PORT_INDEX = 2               # 0-based; 2 = third, when auto-detecting
SERIAL_BAUD = 115200
SERIAL_RECONNECT_INTERVAL = 1.0     # seconds between (re)connect attempts while down
# Position filter: each tag's az/el/RSSI is a MOVING average over the last
# SERIAL_AVG_WINDOW seconds of readings, recomputed and emitted every
# SERIAL_REFRESH_RATE seconds. Shorter window = less smearing/lag on a
# moving tag but more jitter; longer = smoother but slower to follow.
SERIAL_AVG_WINDOW = 0.5             # seconds of readings in the moving average
SERIAL_REFRESH_RATE = 0.1           # seconds between averaged readings emitted

# --- grid layout -----------------------------------------------------------
GRID_MARGIN = 24        # px border between the grid and the screen edge
GRID_DIVS_X = 8         # vertical grid lines
GRID_DIVS_Y = 6         # horizontal grid lines
FONT_SIZE = 12
LABEL_OFFSET = (12, -14)  # px, tag name position relative to its blip (x right, y down)

# --- radar behavior --------------------------------------------------------
SWEEP_SPEED = 120.0     # px/sec, strobe travels bottom -> top
TRAIL_FADE = 16         # per-frame phosphor decay (0..255, higher = shorter tail)
BLIP_DECAY = 0.35       # blip brightness lost per second between sweep passes
TARGET_MAX_AGE = 8.0    # seconds without a reading before a target is pruned

# --- angle -> position mapping ----------------------------------------------
# Horizontal (x) comes from azimuth, vertical (y) from elevation -- a true
# 2D angular plot. Readings outside the FOV are SATURATED (clamped) to the
# edge rather than dropped, so an out-of-frame target still shows up pinned
# to the boundary instead of disappearing. +elevation (up) is the TOP of the
# grid, so the bottom->top strobe sweeps from looking down to looking up.
FOV_AZ_DEG = 120.0      # total horizontal field of view shown
FOV_EL_DEG = 60.0       # total vertical field of view shown

# --- RSSI -> "hot/cold" mask -------------------------------------------------
# RSSI is no longer mapped to a position. Instead each target latches its
# first-ever RSSI reading as a baseline; the "heat" (0..1) tracks how much
# the LIVE reading has improved relative to that baseline, driving a
# tunnel-vision-style reveal mask around the blip (small/tight when cold,
# wide/bright when hot). Heat tracks live, so it cools back down too.
RSSI_HEAT_RANGE_DB = 20.0   # dB of improvement over baseline for full heat (1.0)
MASK_MIN_RADIUS = 6         # px, halo radius at heat == 0 (cold / baseline)
MASK_MAX_RADIUS = 26        # px, halo radius at heat == 1 (hottest)

# --- palette (retro phosphor green on black) ------------------------------
COL_BG = (0, 8, 0)          # near-black with a faint green cast
COL_GRID = (0, 170, 60)     # main grid lines / border
COL_GRID_DIM = (0, 70, 25)  # inner division lines
COL_BLIP = (80, 255, 120)   # target blip (scaled by brightness)
COL_SWEEP = (120, 255, 160) # the moving strobe line
COL_TEXT = (0, 200, 80)     # HUD text

# status box (top-right): reflects the data source's live status() value
COL_STATUS_TEST = (0, 160, 70)        # dim green -- simulated, not real hardware
COL_STATUS_STANDBY = (210, 160, 0)    # amber -- release mode, no serial link yet
COL_STATUS_CONNECTED = (120, 255, 160) # bright green -- live serial link

# --- on-screen quit button ---------------------------------------------
# There's no keyboard on the deployed touchscreen, so this is the primary
# way to close the app there; Esc/Q still work too when a keyboard is handy.
QUIT_BUTTON_SIZE = 44   # px, square touch target, bottom-right corner

# --- tag filter ("TAGS" dropdown, bottom-left) --------------------------
# Choose which discovered tags are shown. Nothing selected (the default)
# shows every tag and never beeps; once tags are selected, only they are
# shown and only they beep. See radar/selection.py and radar/tag_menu.py.
COL_SELECTED = COL_BLIP         # selected tags' rows and the active TAGS button
COL_UNSELECTED = (110, 110, 110) # grey: tags in the list that aren't selected
UI_FONT_SIZE = 18       # menu text; falls back ~5 px smaller if a name won't fit
TAGS_BUTTON_W = 84      # px, TAGS button (bottom-left corner)
TAGS_BUTTON_H = 44
TAG_ROW_H = 40          # px, height of each tag row -- big for a resistive panel
TAG_COL_W = 140         # px, width of each column of rows
UI_TAP_DEBOUNCE = 0.25  # s, ignore repeat taps this soon after the last one

# --- commit sound --------------------------------------------------------
# Plays once each time a blip is committed (the sweep crosses a target and
# snaps it to its live position -- see Target.commit()). If there's no
# audio device (or the file fails to load), the app logs a warning and
# carries on silently rather than crashing -- sound is a nice-to-have.
SOUND_ENABLED = True
SOUND_FILE = "assets/beep.mp3"
SOUND_VOLUME = 0.6      # 0..1
