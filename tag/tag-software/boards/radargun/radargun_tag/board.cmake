# Black Magic Probe is the default flasher/debugger for this board:
#   west flash   -> load the ELF over SWD
#   west debug   -> load + drop into GDB
#   west attach  -> GDB on the running target, no reload
# The GDB serial port is auto-detected; override with --gdb-serial or the
# BMP_GDB_SERIAL environment variable (on Windows use \.\COMnn for COM10+).
include(${ZEPHYR_BASE}/boards/common/blackmagicprobe.board.cmake)

# Fallbacks if a different probe is ever used: west flash -r jlink / -r pyocd
board_runner_args(jlink "--device=nRF52833_xxAA" "--speed=4000")
board_runner_args(pyocd "--target=nrf52833" "--frequency=4000000")
include(${ZEPHYR_BASE}/boards/common/jlink.board.cmake)
include(${ZEPHYR_BASE}/boards/common/pyocd.board.cmake)
