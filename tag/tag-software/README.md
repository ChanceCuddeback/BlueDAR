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
| Extended advertising | Non-connectable, every 200â€“300 ms. Holds an Eddystone-UID frame: namespace `NINA-B4TAG`, instance ID, TX power. Also holds the device name `RadarGun <name>`. |
| Instance ID = radar label | The anchor reports the instance ID as the tag ID, and the radar shows it next to the blip. With a `name` set, the instance ID is that name in ASCII (up to 6 characters); otherwise it is the tag's BLE address (12 hex digits, as on the C209). |
| Periodic advertising | Every `transmit.interval_ms` (default 100 ms; C209: 50 ms). Each event carries one AoA Constant Tone Extension (CTE) of 160 Âµs, which the anchor samples to measure angle. |
| Collision avoidance | Random 0â€“255 ms delay at boot. Every 10 min, advertising stops and restarts after another random delay. |

### On the tag

| Feature | Notes |
|---|---|
| Heartbeat LED | PWM-dimmed red LED. Flashes 200 ms at boot, then a short blink at a set interval while advertising. Brightness, interval and blink length come from `tag.yaml`. |
| AT commands on the UART | J2 edge pads, 115200 8N1. The tag listens for 10 s after boot, then powers the UART down. Any valid command keeps the UART on until the next reset. |
| Compiled-in settings | Name, TX power, interval and LED come from `tag.yaml` at build time, so they are the same on every boot. Nothing is stored in flash at run time. |

### Compared with the C209 firmware

| C209 feature | Here | Why |
|---|---|---|
| TX power saved to flash by `AT+TXPWR` | Set in `tag.yaml`. `AT+TXPWR` changes it until reset. | One source of truth: a reflash always applies the YAML |
| BME280 / LIS2DW12 / APDS sensors, IÂ²C, `AT+TEST` | Removed | Not on this board |
| Sensor data in the periodic advertising payload | Removed | No sensors |
| SW1 cycles the interval (50/100/250/1000 ms), SW2 starts/stops advertising | Removed. Set the interval in `tag.yaml`; `AT+ADVINT` / `AT+ADVENABLE` change it until reset. | No buttons |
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
| nRF Connect SDK | **v3.4.0** in `C:\ncs\v3.4.0` | Install with nRF Connect for Desktop â†’ Toolchain Manager, or the nRF Connect VS Code extension. That also installs the matching toolchain (west, CMake, Ninja, `arm-zephyr-eabi-gcc` / `-gdb`). `scripts/ncs-env.ps1` finds it. Override with `TAG_NCS_ROOT` / `TAG_NCS_VERSION`. |
| Black Magic Probe | Firmware **v1.9 or newer** (needed for RTT logs; flashing works on older firmware) | Windows enumerates it as two COM ports. The scripts find it by USB ID 1d50:6018. |
| Tag-Connect cable | **TC2030-CTX-NL** (10-pin 1.27 mm Cortex plug, fits the BMP) | J1 uses the standard TC2030 SWD pinout: VCC, SWDIO, RESET_N, SWDCLK, GND, SWO |
| Optional: 3.3 V USB-serial adapter | | For AT commands on J2 (3 = TX, 4 = RX, 2 = GND) |

Nothing else is needed: no nrfjprog, no J-Link, no Python install. The
build's `tag.yaml` step uses the Python that comes with the NCS toolchain.

## Tag settings (`tag.yaml`)

Each build compiles in the settings from [`tag.yaml`](tag.yaml):

```yaml
name: ""                    # radar label, 1-6 chars (A-Z a-z 0-9 _ . -); "" = MAC address
transmit:
  power_dbm: 4              # -40 -20 -16 -12 -8 -4 0 2 3 4 5 6 7 8
  interval_ms: 100          # how often the tag transmits (8-10000)
led:
  brightness_percent: 50    # 0 = off
  blink_interval_ms: 5000   # 0 = no heartbeat
  blink_on_ms: 10           # shorter than blink_interval_ms
```

Change a value, rebuild and reflash. The tag uses it on every boot. The
build checks the file and stops with a clear message on a typo, an
out-of-range value or an unsupported power step.

- **Name:** `build.ps1 -Name BLUE` (or `flash.ps1 -Name BLUE`) overrides the
  YAML name for that build. Without `-Name`, the YAML name is used, so an
  earlier `-Name` never sticks. The limit is 6 characters because the
  anchor's tag ID is the 6-byte Eddystone instance ID.
- **Unique names:** the anchor treats two tags with the same name as one
  tag. Give every tag its own name, or leave it empty to use the MAC address.
- **Radar GUI:** the anchor still reports the name in hex
  (`BLUE` â†’ `424C55450000`). `gui/radar/datasource.py` (`tag_label`) turns
  it back into text. **Deploy the GUI to the Pi** to see names.
- **Several tags:** keep one YAML file per tag and build with
  `-Config blue.yaml`.

How it works: `CMakeLists.txt` runs `scripts/gen_tag_config.py`, which
writes `build/<variant>/tag_config.conf`, a Kconfig fragment
(`CONFIG_TAG_NAME`, `CONFIG_TAG_TX_POWER_DBM`, ...). CMake also watches the
YAML file, so editing it is enough to trigger a rebuild.

## Build

```powershell
cd tag\tag-software
.\scripts\build.ps1               # debug:   build\debug\zephyr\zephyr.elf
.\scripts\build.ps1 -Release      # release: build\release\zephyr\zephyr.elf
.\scripts\build.ps1 -Name BLUE    # radar label BLUE (overrides tag.yaml)
.\scripts\build.ps1 -Config red.yaml  # another settings file
.\scripts\build.ps1 -Pristine     # clean rebuild (after board changes)
```

The two variants:

| Variant | Logging | Build |
|---|---|---|
| `debug` | Logs over SEGGER RTT, asserts on, `-Og` | ~167 KB flash |
| `release` | No logs or asserts, size-optimised. Use for battery life. | ~107 KB flash |

Plain `west` also works once the environment is loaded:

```powershell
. .\scripts\ncs-env.ps1
west build -b radargun_tag --no-sysbuild -d build\debug .
west build -b radargun_tag --no-sysbuild -d build\release . -- -DTAG_VARIANT=release "-DTAG_NAME=BLUE"
```

With plain `west`, `-DTAG_NAME` / `-DTAG_CONFIG` stay in that build
directory's CMake cache until you change them. `build.ps1` always passes
both.

`--no-sysbuild` gives a single image with no bootloader. The custom board
lives in `boards/radargun/radargun_tag/`. `CMakeLists.txt` adds this folder
to `BOARD_ROOT`.

## Flash with the Black Magic Probe

1. Plug the BMP in. Press the TC2030-CTX-NL onto J1 (the legs go through the
   three holes). Power the tag with a coin cell, or let the probe power it
   with `-PowerTarget` (the BMP's `tpwr`, 3.3 V; D1 keeps the cell from being
   back-fed).
2. Flash:

   ```powershell
   .\scripts\flash.ps1                     # build if needed, flash debug, verify
   .\scripts\flash.ps1 -Release -Build     # rebuild and flash release
   .\scripts\flash.ps1 -Prepare            # force a mass erase first
   ```

   Power the tag from a stable supply. If the probe's 3.3 V sags (weak USB
   port), the probe drops out mid-flash and its voltage reading jumps
   between 3.3 V and 1.8 V. A bench supply or coin cell avoids this.

**Debug port protection (APPROTECT).** On this nRF52833 revision, any
`UICR.APPROTECT` value other than `0xFFFFFFFF` locks SWD at the next reset,
so it must stay erased. Do not write `0x5A` ("HwDisabled"). That value is
for newer silicon, and here it locks the chip. If `flash.ps1` finds the
chip locked, or `UICR.APPROTECT` not erased, it mass-erases the chip
first. That unlocks it, leaves UICR erased, and wipes whatever was on the
module from the factory.

`flash.ps1` loads the ELF over GDB, verifies it with `compare-sections`, and
resets the tag. Pass `-Port COMx` to skip auto-detection.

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
| `AT+NAME?` | `+NAME:"<name>"` | The compiled-in name (empty = MAC address) |
| `AT+TXPWR=<dBm>` / `AT+TXPWR?` | `OK` / `+TXPWR:<dBm>` | Allowed: -40, -20, -16, -12, -8, -4, 0, 2â€“8. Lasts until reset; then `tag.yaml` applies again. |
| `AT+ADVINT=<ms>` / `AT+ADVINT?` | `OK` / `+ADVINT:<ms>` | Periodic advertising interval, 8â€“10000 ms. Lasts until reset. |
| `AT+ADVENABLE=<0\|1>` / `AT+ADVENABLE?` | `OK` / `+ADVENABLE:<0\|1>` | Not saved; the tag always boots advertising. |
| `AT+CPWROFF` | `OK` | Reboots the tag |

## Configuration

Day-to-day settings are in `tag.yaml` (above). These less-used options are
in `Kconfig`. Override them in `prj.conf`, or pass `-- -DCONFIG_...=...` to
`west build`.

| Option | Default | |
|---|---|---|
| `TAG_EXT_ADV_INT_MS_MIN` / `_MAX` | 200 / 300 | How often the anchor gets a chance to find the tag and sync to it |
| `TAG_EDDYSTONE_NAMESPACE` | `NINA-B4TAG` | Exactly 10 characters. The anchor only tracks this namespace by default. |
| `TAG_ADV_RESTART_INTERVAL_S` | 600 | 0 disables it |
| `TAG_AT_UART_WINDOW_S` | 10 | |

## Project layout

```
CMakeLists.txt  Kconfig  prj.conf  debug.conf  release.conf  VERSION
tag.yaml          per-tag settings: name, TX power/interval, LED
boards/radargun/radargun_tag/   board: pins, PWM LED, no bootloader, RC LF clock, DCDC, BMP runner
src/main.c        startup, heartbeat, periodic advertising restart
src/tag_adv.c     extended + periodic advertising, AoA CTE, TX power
src/at_host.c     UART AT commands
src/led.c         PWM debug LED
scripts/          ncs-env, build, flash, rtt, bmp helpers, gen_tag_config.py
```

Flash layout: the app owns all 512 KiB from `0x0` (no bootloader, no settings storage).
Version: `VERSION` (reported by `ATI9`).

## Not verified on hardware yet

Both variants build cleanly with NCS v3.4.0. None of this has run on a tag
yet. On the first board, check that:

- The anchor syncs and reports `+UUDF` lines. With no name the ID is the
  tag's `AT+UMLA` MAC; with a name it is the name in hex, and the radar
  shows the name.
- LED brightness and blink match `tag.yaml`, and the LED draws nothing
  between blinks.
- The UART powers down after 10 s.
- Sleep current on the release build is in line with the C209 numbers above.
