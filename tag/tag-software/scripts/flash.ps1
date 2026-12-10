<#
Flash the RadarGun tag over SWD with a Black Magic Probe (Tag-Connect J1).

    .\scripts\flash.ps1                  # flash build\debug (builds it if missing)
    .\scripts\flash.ps1 -Release         # flash build\release
    .\scripts\flash.ps1 -Build           # rebuild before flashing
    .\scripts\flash.ps1 -Name BLUE       # rebuild with radar label "BLUE", then flash
    .\scripts\flash.ps1 -Config red.yaml # rebuild with another settings file, then flash
    .\scripts\flash.ps1 -Prepare         # force a mass erase before flashing
    .\scripts\flash.ps1 -PowerTarget     # power the tag from the probe (no coin cell)
    .\scripts\flash.ps1 -Port COM7       # skip probe auto-detection

Debug port protection (APPROTECT): on this nRF52833 revision, any
UICR.APPROTECT value other than 0xFFFFFFFF protects the chip, so
UICR.APPROTECT must stay erased. Do NOT write 0x5A ("HwDisabled"): that
value is for newer silicon and locks this chip at the next reset. If the
chip is locked, or UICR.APPROTECT is not erased, the script first
mass-erases the chip. That unlocks it and leaves UICR erased.

Power the tag from a stable supply. A sagging supply (e.g. the probe's
3.3 V output on a weak USB port) makes the probe drop out mid-flash.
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
# BMP names the targets "nRF52 M4" / "nRF52 Access Port" (older firmware:
# "Nordic nRF52 ..."); a locked chip shows only the access port, "(protected)".
if ($scan -notmatch "nRF52") {
    throw "No nRF52 found on SWD. Check the Tag-Connect seating, and that the tag is powered (coin cell, or -PowerTarget)."
}
$locked = ($scan -match "\(protected\)") -and ($scan -notmatch "nRF52 M4")

$erase = [bool]$Prepare
if ($locked) {
    Write-Host "==> Debug port is locked (APPROTECT): mass-erasing to unlock it"
    $erase = $true
} elseif (-not $Prepare) {
    $uicr = Invoke-BmpGdb -GdbPort $gdbPort -PowerTarget:$PowerTarget -Commands @(
        "monitor swdp_scan", "attach 1", "x/wx 0x10001208", "detach")
    if ($uicr -notmatch "0x10001208:\s+0xffffffff") {
        Write-Host "==> UICR.APPROTECT is not erased, so the chip would lock at reset: mass-erasing"
        $erase = $true
    }
}

if ($erase) {
    # Target 1 is the M4 on an unlocked chip and the access port on a locked
    # one; erase_mass works on both. On the locked access port GDB prints
    # "Truncated register" errors, which are harmless.
    $out = Invoke-BmpGdb -GdbPort $gdbPort -PowerTarget:$PowerTarget -Commands @(
        "monitor swdp_scan", "attach 1", "monitor erase_mass", "detach",
        "monitor swdp_scan", "attach 1", "x/wx 0x10001208", "detach")
    Write-Host $out
    if ($out -notmatch "nRF52 M4" -or $out -notmatch "0x10001208:\s+0xffffffff") {
        throw "Mass erase did not unlock the chip (see GDB output above). Check the supply and the Tag-Connect, then retry."
    }
}

# Same steps as "west flash -r blackmagicprobe", plus a verify. west flash
# exits 0 even when GDB fails to connect or load, so it can't be trusted here.
Write-Host "==> Flashing $elf"
$elfGdb = $elf -replace "\\", "/"
$out = Invoke-BmpGdb -GdbPort $gdbPort -PowerTarget:$PowerTarget -Commands @(
    "monitor swdp_scan",
    "attach 1",
    "file $elfGdb",
    "load",
    "compare-sections",
    "kill"
)
Write-Host $out
if ($out -notmatch "Transfer rate" -or $out -notmatch "matched" -or $out -match "MIS-MATCHED") {
    throw "Flash or verify failed (see GDB output above)."
}
Write-Host "==> Flashed and verified. The tag resets and starts advertising (LED flashes once at boot)."
