<#
Stream the debug build's log (SEGGER RTT) through the Black Magic Probe.

    .\scripts\rtt.ps1            # attach, enable RTT, let the target run

BMP's RTT support (firmware v1.9 or later) sends the RTT output to the
probe's second serial port (the aux UART). Open that COM port in any serial
terminal (any baud rate). The port is printed below. Press Ctrl+C in this
window to stop (the target keeps running).
#>
param([string]$Port)
$ErrorActionPreference = "Stop"
$app = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot "ncs-env.ps1") | Out-Null
. (Join-Path $PSScriptRoot "bmp.ps1")

$gdbPort = Resolve-BmpGdbPort $Port
$uart = Find-BmpPort -Interface uart
Write-Host "==> RTT output on: $(if ($uart) { $uart } else { 'the probe''s second COM port' })"

$elf = Join-Path $app "build\debug\zephyr\zephyr.elf"
$gdbArgs = @("-q", "-nx", "-ex", "set confirm off", "-ex", "target extended-remote $gdbPort",
             "-ex", "monitor swdp_scan", "-ex", "attach 1")
if (Test-Path $elf) { $gdbArgs += @("-ex", "file $elf") }
$gdbArgs += @("-ex", "monitor rtt enable", "-ex", "continue")
& arm-zephyr-eabi-gdb @gdbArgs
