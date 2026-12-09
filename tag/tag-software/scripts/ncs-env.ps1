<#
Dot-source to put the nRF Connect SDK toolchain (west, cmake, ninja, dtc,
arm-zephyr-eabi-gcc/gdb, python with pyserial) on PATH and point ZEPHYR_BASE
at the SDK:

    . .\scripts\ncs-env.ps1                 # default NCS version
    . .\scripts\ncs-env.ps1 -NcsVersion v3.4.0

Reads the same metadata the nRF Connect toolchain manager writes, so no
separate install is needed beyond the toolchain manager / VS Code extension.
#>
param(
    [string]$NcsVersion = $(if ($env:TAG_NCS_VERSION) { $env:TAG_NCS_VERSION } else { "v3.4.0" }),
    [string]$NcsRoot = $(if ($env:TAG_NCS_ROOT) { $env:TAG_NCS_ROOT } else { "C:\ncs" })
)
$ErrorActionPreference = "Stop"

$sdk = Join-Path $NcsRoot $NcsVersion
if (-not (Test-Path (Join-Path $sdk "zephyr"))) {
    throw "NCS $NcsVersion not found at $sdk. Install it with the nRF Connect toolchain manager, or pass -NcsRoot/-NcsVersion."
}

$index = Get-Content (Join-Path $NcsRoot "toolchains\toolchains.json") -Raw | ConvertFrom-Json
$entry = $index.toolchains | Where-Object { $_.ncs_versions -contains $NcsVersion } | Select-Object -First 1
if (-not $entry) { throw "No toolchain registered for $NcsVersion in $NcsRoot\toolchains\toolchains.json" }
$tc = Join-Path $NcsRoot ("toolchains\" + $entry.identifier.bundle_id)

$envSpec = Get-Content (Join-Path $tc "environment.json") -Raw | ConvertFrom-Json
foreach ($var in $envSpec.env_vars) {
    if ($var.type -eq "string") {
        $value = $var.value
    } else {
        $value = ($var.values | ForEach-Object { Join-Path $tc $_ }) -join ";"
        if ($var.existing_value_treatment -eq "prepend_to") {
            $existing = [Environment]::GetEnvironmentVariable($var.key, "Process")
            # Don't stack duplicate entries when dot-sourced repeatedly.
            if ($existing -and -not $existing.StartsWith($value)) { $value = "$value;$existing" }
            elseif ($existing) { $value = $existing }
        }
    }
    [Environment]::SetEnvironmentVariable($var.key, $value, "Process")
}
$env:ZEPHYR_BASE = Join-Path $sdk "zephyr"

Write-Host "NCS $NcsVersion  toolchain $($entry.identifier.bundle_id)  ZEPHYR_BASE=$env:ZEPHYR_BASE"
