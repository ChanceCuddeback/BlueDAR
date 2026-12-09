# RadarGun tag firmware

Zephyr / nRF Connect SDK firmware for the RadarGun AoA tag (NINA-B406 on a
CR2032; hardware in [`../README.md`](../README.md)). It is a cut-down port of
u-blox's [c209-aoa-tag](https://github.com/u-blox/c209-aoa-tag) (v2.0.1,
NCS 2.1). It sends the same signal, so the ANT-B10 anchor and u-locateEmbed
track it like a C209.

## Features

### What the tag transmits (unchanged from the C209)

| | |
|---|---|
| Extended advertising | Non-connectable, every 200–300 ms. Holds an Eddystone-UID frame: namespace `NINA-B4TAG`, instance ID = the tag's BLE address (MSB first), TX power. Also holds the name `RadarGun Tag`. |
| Periodic advertising | Every 100 ms by default (C209: 50 ms). Each event carries one AoA Constant Tone Extension (CTE) of 160 µs, which the anchor samples to measure angle. |
| Collision avoidance | Random 0–255 ms delay at boot. Every 10 min, advertising stops and restarts after another random delay. |

### On the tag

| Feature | Notes |
|---|---|
| Heartbeat LED | The red LED flashes 200 ms at boot, then 10 ms every 5 s while advertising. Turn it off with `CONFIG_TAG_HEARTBEAT_LED=n`. |
| AT commands on the UART | J2 edge pads, 115200 8N1. The tag listens for 10 s after boot, then powers the UART down. Any valid command keeps the UART on until the next reset. |
| Saved settings | TX power and periodic interval are kept in the nRF52833's internal flash (NVS) and survive power cycles. |

### Compared with the C209 firmware

| C209 feature | Here | Why |
|---|---|---|
| BME280 / LIS2DW12 / APDS sensors, I²C, `AT+TEST` | Removed | Not on this board |
| Sensor data in the periodic advertising payload | Removed | No sensors |
| SW1 cycles the interval (50/100/250/1000 ms), SW2 starts/stops advertising | Removed. Use `AT+ADVINT` (saved to flash) and `AT+ADVENABLE` instead. | No buttons |
| Nordic UART Service: connectable advertising + AT over BLE | Removed. Broadcaster only. | Saves power and code. No BLE connections. |
| RGB LED | One red LED | Hardware |
| Open Bootloader / DFU build (`-DNRF_DFU_BOOT_SUPPORT`) | Removed. No bootloader; flash over SWD. | Flashing is SWD only |
| Public address from UICR `CUSTOMER[0..1]` | Removed. Uses the factory random static address (FICR). | Same result on a fresh module |
| Zephyr link layer (`BT_LL_SW_SPLIT`) | Nordic SoftDevice Controller | Default and supported controller in NCS 3.x |
| NCS 2.1 | NCS **v3.4.0** (Zephyr 4.4) | |

## Dev requirements

| Need | Version / part | Notes |
|---|---|---|
| Windows + PowerShell 5.1+ | | The scripts are PowerShell |
| nRF Connect SDK | **v3.4.0** in `C:\ncs\v3.4.0` | Install with nRF Connect for Desktop → Toolchain Manager, or the nRF Connect VS Code extension. That also installs the matching toolchain (west, CMake, Ninja, `arm-zephyr-eabi-gcc` / `-gdb`). `scripts/ncs-env.ps1` finds it. Override with `TAG_NCS_ROOT` / `TAG_NCS_VERSION`. |
| Black Magic Probe | Firmware **v1.9 or newer** (needed for RTT logs; flashing works on older firmware) | Windows enumerates it as two COM ports. The scripts find it by USB ID 1d50:6018. |
| Tag-Connect cable | **TC2030-CTX-NL** (10-pin 1.27 mm Cortex plug, fits the BMP) | J1 uses the standard TC2030 SWD pinout: VCC, SWDIO, RESET_N, SWDCLK, GND, SWO |
| Optional: 3.3 V USB-serial adapter | | For AT commands on J2 (3 = TX, 4 = RX, 2 = GND) |

Nothing else is needed: no nrfjprog, no J-Link, no Python install.

## Build

```powershell
cd tag\tag-software
.\scripts\build.ps1               # debug:   build\debug\zephyr\zephyr.elf
.\scripts\build.ps1 -Release      # release: build\release\zephyr\zephyr.elf
.\scripts\build.ps1 -Pristine     # clean rebuild (after board / Kconfig changes)
```

The two variants:

| Variant | Logging | Build |
|---|---|---|
| `debug` | Logs over SEGGER RTT, asserts on, `-Og` | ~174 KB flash |
| `release` | No logs or asserts, size-optimised. Use for battery life. | ~112 KB flash |

Plain `west` also works once the environment is loaded:

```powershell
. .\scripts\ncs-env.ps1
west build -b radargun_tag --no-sysbuild -d build\debug .
west build -b radargun_tag --no-sysbuild -d build\release . -- -DTAG_VARIANT=release
```

`--no-sysbuild` gives a single image with no bootloader. The custom board
lives in `boards/radargun/radargun_tag/`. `CMakeLists.txt` adds this folder
to `BOARD_ROOT`.

## Flash with the Black Magic Probe

1. Plug the BMP in. Press the TC2030-CTX-NL onto J1 (the legs go through the
   three holes). Power the tag with a coin cell, or let the probe power it
   with `-PowerTarget` (the BMP's `tpwr`, 3.3 V; D1 keeps the cell from being
   back-fed).
2. **First time on each board:**

   ```powershell
   .\scripts\flash.ps1 -Prepare            # add -PowerTarget if there's no cell
   ```

   `-Prepare` mass-erases the chip, which also unlocks a debug port locked by
   APPROTECT. Blank modules may arrive locked. It then writes
   `UICR.APPROTECT = 0x5A`. Newer nRF52833 silicon re-locks SWD on every
   reset unless that value is set. The firmware
   (`CONFIG_NRF_APPROTECT_USE_UICR`) reads it and keeps the port open. The
   mass erase also wipes anything that was on the module at the factory.
3. **After that:**

   ```powershell
   .\scripts\flash.ps1                     # build if needed, flash debug, verify
   .\scripts\flash.ps1 -Release -Build     # rebuild and flash release
   ```

`flash.ps1` loads the ELF over GDB, verifies it with `compare-sections`, and
resets the tag. If it reports a locked chip, run `-Prepare` again. Pass
`-Port COMx` to skip auto-detection.

Avoid relying on `west flash` here. Its `blackmagicprobe` runner exits 0
even when GDB fails to connect or load.

## Debug and logs

```powershell
. .\scripts\ncs-env.ps1
west debug  -d build\debug     # load + GDB (break main, continue, ...)
west attach -d build\debug     # GDB on the running tag, no reload
.\scripts\rtt.ps1              # stream the debug build's log
```

The board is set up for the BMP runner. Pass `--gdb-serial \\.\COMx` if
auto-detection picks the wrong port.

`rtt.ps1` attaches, runs `monitor rtt enable`, and lets the tag run. The log
appears on the BMP's **second** COM port, which the script prints. Open that
port in any serial terminal at any baud rate.

## AT commands

Connect at 115200 8N1 and reset the tag. Send a command within 10 s. Lines
end with CR or LF, and the tag echoes what you type.

| Command | Response | Notes |
|---|---|---|
| `AT` | `OK` | |
| `ATI9` | `"<git describe>","<build date>","<version>"` | |
| `AT+GMM` | `"RADARGUN-TAG"` | |
| `AT+UMLA=1` | `+UMLA:<MAC>` | 12 hex digits, MSB first. The same value is the Eddystone instance ID, which the anchor reports. |
| `AT+TXPWR=<dBm>` / `AT+TXPWR?` | `OK` / `+TXPWR:<dBm>` | Allowed: -40, -20, -16, -12, -8, -4, 0, 2–8. Applied at once and saved. |
| `AT+ADVINT=<ms>` / `AT+ADVINT?` | `OK` / `+ADVINT:<ms>` | Periodic advertising interval, 8–10000 ms. Applied at once and saved. |
| `AT+ADVENABLE=<0\|1>` / `AT+ADVENABLE?` | `OK` / `+ADVENABLE:<0\|1>` | Not saved; the tag always boots advertising. |
| `AT+CPWROFF` | `OK` | Reboots the tag |

## Configuration

Build-time defaults are in `Kconfig`. Override them in `prj.conf`, or pass
`-- -DCONFIG_...=...` to `west build`.

| Option | Default | |
|---|---|---|
| `TAG_PER_ADV_INT_MS` | 100 | Periodic (CTE) interval. This is the main battery-vs-update-rate setting. C209 measured 50 ms ≈ 153 µA, 100 ms ≈ 92 µA, 250 ms ≈ 56 µA, 1 s ≈ 38 µA. |
| `TAG_EXT_ADV_INT_MS_MIN` / `_MAX` | 200 / 300 | How often the anchor gets a chance to find the tag and sync to it |
| `TAG_DEFAULT_TX_POWER_DBM` | 4 | Until `AT+TXPWR` saves a value |
| `TAG_EDDYSTONE_NAMESPACE` | `NINA-B4TAG` | Exactly 10 characters |
| `TAG_ADV_RESTART_INTERVAL_S` | 600 | 0 disables it |
| `TAG_HEARTBEAT_LED` | y | |
| `TAG_AT_UART_WINDOW_S` | 10 | |

## Project layout

```
CMakeLists.txt  Kconfig  prj.conf  debug.conf  release.conf  VERSION
boards/radargun/radargun_tag/   board: pins, no-bootloader partitions, RC LF clock, DCDC, BMP runner
src/main.c        startup, heartbeat, periodic advertising restart
src/tag_adv.c     extended + periodic advertising, AoA CTE, TX power
src/at_host.c     UART AT commands
src/storage.c     NVS settings
src/led.c         debug LED
scripts/          ncs-env, build, flash (+ -Prepare), rtt, bmp helpers
```

Flash layout: app at `0x0`–`0x7BFFF`, NVS `storage` at `0x7C000` (16 KiB).
Version: `VERSION` (reported by `ATI9`).

## Not verified on hardware yet

Both variants build cleanly with NCS v3.4.0. None of this has run on a tag
yet. On the first board, check that:

- The anchor syncs and reports `+UUDF` lines with the tag's `AT+UMLA` MAC as
  the ID.
- `-Prepare` unlocks and re-locks as described.
- The UART powers down after 10 s.
- Sleep current on the release build is in line with the C209 numbers above.
