<#
Build the RadarGun tag firmware. Settings (name, TX power and interval, LED)
come from tag.yaml and are compiled in.

    .\scripts\build.ps1                    # debug   -> build\debug\zephyr\zephyr.{elf,hex}
    .\scripts\build.ps1 -Release           # release -> build\release\zephyr\zephyr.{elf,hex}
    .\scripts\build.ps1 -Name BLUE         # radar label "BLUE" (overrides tag.yaml's name)
    .\scripts\build.ps1 -Config red.yaml   # use another settings file
    .\scripts\build.ps1 -Pristine          # wipe the build dir first (after board changes)
#>
param(
    [switch]$Debug,      # the default; accepted so callers can be explicit
    [switch]$Release,
    [string]$Name = "",
    [string]$Config = "",
    [switch]$Pristine
)
$ErrorActionPreference = "Stop"
$app = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "ncs-env.ps1") | Out-Null

$variant = if ($Release) { "release" } else { "debug" }
$buildDir = Join-Path $app "build\$variant"
$pristineMode = if ($Pristine) { "always" } else { "auto" }
$configPath = if ($Config) { (Resolve-Path $Config).Path } else { Join-Path $app "tag.yaml" }

Write-Host "==> Building $variant into $buildDir (settings: $configPath$(if ($Name) { ", name: $Name" }))"
# TAG_NAME and TAG_CONFIG are always passed so a value from an earlier build
# never sticks in the CMake cache. --no-sysbuild: single image at 0x0.
& west build -b radargun_tag --no-sysbuild -p $pristineMode -d $buildDir $app -- `
    "-DTAG_VARIANT=$variant" "-DTAG_CONFIG=$configPath" "-DTAG_NAME=$Name"
if ($LASTEXITCODE -ne 0) { throw "west build failed (exit $LASTEXITCODE)" }
Write-Host "==> Built $buildDir\zephyr\zephyr.elf"
