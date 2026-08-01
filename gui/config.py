"""
Central configuration for the AoA radar GUI.

Every tunable lives here so the render/data code stays clean. Edit these
values to change look and behavior without touching the modules in radar/.
"""

# --- display ---------------------------------------------------------------
SCREEN_W = 480          # native width of the SunFounder 3.5" panel
SCREEN_H = 320          # native height
FULLSCREEN = True       # set True when running on the Pi's 3.5" screen
TARGET_FPS = 30         # panel does up to ~50 FPS over SPI; 30 leaves headroom

# --- deployment mode ---------------------------------------------------
# "test":    SimulatedSource -- wandering fake targets, no hardware needed.
# "release": SerialSource -- reads real AoA/RSSI frames from the anchor.
# Overridden by the --mode command-line flag; this is just the default.
MODE = "test"
SERIAL_PORT = "/dev/ttyACM0"
SERIAL_BAUD = 115200

# --- grid layout -----------------------------------------------------------
GRID_MARGIN = 24        # px border between the grid and the screen edge
GRID_DIVS_X = 8         # vertical grid lines
GRID_DIVS_Y = 6         # horizontal grid lines
FONT_SIZE = 12

# --- radar behavior --------------------------------------------------------
SWEEP_SPEED = 120.0     # px/sec, strobe travels bottom -> top
TRAIL_FADE = 16         # per-frame phosphor decay (0..255, higher = shorter tail)
BLIP_DECAY = 0.35       # blip brightness lost per second between sweep passes
TARGET_MAX_AGE = 8.0    # seconds without a reading before a target is pruned

# --- signal -> position mapping -------------------------------------------
# Horizontal (x) comes from Angle of Arrival; vertical (y) from RSSI.
# Near/strong targets sit at the BOTTOM; far/weak targets near the TOP,
# so the bottom->top strobe reveals near targets first.
FOV_DEG = 120.0         # total horizontal field of view shown (AoA span)
RSSI_NEAR = -45.0       # dBm mapped to the bottom edge (closest)
RSSI_FAR = -95.0        # dBm mapped to the top edge (farthest)

# --- palette (retro phosphor green on black) ------------------------------
COL_BG = (0, 8, 0)          # near-black with a faint green cast
COL_GRID = (0, 170, 60)     # main grid lines / border
COL_GRID_DIM = (0, 70, 25)  # inner division lines
COL_BLIP = (80, 255, 120)   # target blip (scaled by brightness)
COL_SWEEP = (120, 255, 160) # the moving strobe line
COL_TEXT = (0, 200, 80)     # HUD text
