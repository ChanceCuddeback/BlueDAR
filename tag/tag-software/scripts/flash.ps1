<#
Flash the RadarGun tag over SWD with a Black Magic Probe (Tag-Connect J1).

    .\scripts\flash.ps1                  # flash build\debug (builds it if missing)
    .\scripts\flash.ps1 -Release         # flash build\release
    .\scripts\flash.ps1 -Build           # rebuild before flashing
    .\scripts\flash.ps1 -Name BLUE       # rebuild with radar label "BLUE", then flash
    .\scripts\flash.ps1 -Config red.yaml # rebuild with another settings file, then flash
    .\scripts\flash.ps1 -Prepare         # FIRST TIME on a new board (see below)
    .\scripts\flash.ps1 -PowerTarget     # power the tag from the probe (no coin cell)
    .\scripts\flash.ps1 -Port COM7       # skip probe auto-detection

-Prepare (needed once per board, and after any mass erase):
  1. Mass-erases the nRF52833. This also unlocks a chip whose debug port
     is locked (APPROTECT), which is how blank NINA-B406 modules arrive.
  2. Writes UICR.APPROTECT = 0x5A (HwDisabled). The firmware
     (CONFIG_NRF_APPROTECT_USE_UICR) then keeps SWD open across resets.
     Without this, newer nRF52833 silicon locks the debug port again on
     every reset and the next flash needs another mass erase.
#>
param(
    [switch]$Debug,      # the default; accepted so callers can be explicit
    [switch]$Release,
    [switch]$Build,
    [string]$Name = "",
    [string]$Config = "",
    [switch]$Prepare,
    [switch]$PowerTarget,
    [string]$Port
)
$ErrorActionPreference = "Stop"
$app = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "ncs-env.ps1") | Out-Null
. (Join-Path $PSScriptRoot "bmp.ps1")

$variant = if ($Release) { "release" } else { "debug" }
$buildDir = Join-Path $app "build\$variant"
$elf = Join-Path $buildDir "zephyr\zephyr.elf"

# -Name/-Config change what gets compiled in, so they always rebuild.
if ($Build -or $Name -or $Config -or -not (Test-Path $elf)) {
    & (Join-Path $PSScriptRoot "build.ps1") -Release:$Release -Name $Name -Config $Config
}

$gdbPort = Resolve-BmpGdbPort $Port
Write-Host "==> Black Magic Probe GDB port: $gdbPort"

$scan = Invoke-BmpGdb -GdbPort $gdbPort -PowerTarget:$PowerTarget -Commands @("monitor swdp_scan")
Write-Host $scan
if ($scan -notmatch "Nordic nRF52") {
    throw "No nRF52 found on SWD. Check the Tag-Connect seating, and that the tag is powered (coin cell, or -PowerTarget)."
}
$locked = ($scan -match "\(protected\)") -and ($scan -notmatch "M4")

if ($Prepare) {
    Write-Host "==> Mass erase + UICR.APPROTECT = HwDisabled"
    $out = Invoke-BmpGdb -GdbPort $gdbPort -PowerTarget:$PowerTarget -Commands @(
        "monitor swdp_scan",
        "attach 1",
        "monitor erase_mass",
        "detach",
        "monitor swdp_scan",
        "attach 1",
        "set {unsigned int}0x4001E504 = 1",      # NVMC.CONFIG = WEN
        "set {unsigned int}0x10001208 = 0x5A",   # UICR.APPROTECT = HwDisabled
        "set {unsigned int}0x4001E504 = 0",      # NVMC.CONFIG = REN
        "x/wx 0x10001208",
        "detach"
    )
    Write-Host $out
    if ($out -notmatch "0x10001208:\s+0x0*5a") {
        throw "UICR.APPROTECT readback is not 0x5A. If the chip was locked, power-cycle the tag and run -Prepare again."
    }
} elseif ($locked) {
    throw "The nRF52833 debug port is locked (APPROTECT). Run again with -Prepare to mass-erase and unlock it."
}

# Same steps as "west flash -r blackmagicprobe", plus a verify. west flash
# exits 0 even when GDB fails to connect or load, so it can't be trusted here.
Write-Host "==> Flashing $elf"
$elfGdb = $elf -replace "\\", "/"
$out = Invoke-BmpGdb -GdbPort $gdbPort -PowerTarget:$PowerTarget -Commands @(
    "monitor swdp_scan",
    "attach 1",
    "load $elfGdb",
    "compare-sections",
    "kill"
)
Write-Host $out
if ($out -notmatch "Transfer rate" -or $out -notmatch "matched" -or $out -match "MIS-MATCHED") {
    throw "Flash or verify failed (see GDB output above)."
}
Write-Host "==> Flashed and verified. The tag resets and starts advertising (red LED flashes once at boot)."
