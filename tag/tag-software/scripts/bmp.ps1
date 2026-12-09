<#
Shared helpers for the Black Magic Probe scripts. Dot-source it.
#>

# BMP USB IDs. Interface 0 is the GDB server, interface 2 the aux UART
# (which carries RTT output when "monitor rtt" is enabled).
$script:BmpVidPid = "VID_1D50&PID_6018"

function Find-BmpPort {
    param([ValidateSet("gdb", "uart")][string]$Interface = "gdb")
    $mi = if ($Interface -eq "gdb") { "MI_00" } else { "MI_02" }
    $dev = Get-CimInstance Win32_PnPEntity |
        Where-Object { $_.DeviceID -like "USB\$script:BmpVidPid&$mi*" -and $_.Name -match "\((COM\d+)\)" } |
        Select-Object -First 1
    if (-not $dev) { return $null }
    $null = $dev.Name -match "\((COM\d+)\)"
    return $Matches[1]
}

# GDB on Windows needs \\.\COMnn for COM10 and up; the form works for all.
function Format-GdbPort([string]$Port) {
    if ($Port -match "^COM\d+$") { return "\\.\$Port" }
    return $Port
}

function Resolve-BmpGdbPort([string]$Port) {
    if (-not $Port) { $Port = $env:BMP_GDB_SERIAL }
    if (-not $Port) { $Port = Find-BmpPort -Interface gdb }
    if (-not $Port) { throw "Black Magic Probe not found. Plug it in, or pass -Port COMx." }
    return Format-GdbPort $Port
}

# Run arm-zephyr-eabi-gdb in batch mode with the given commands; return its output.
function Invoke-BmpGdb {
    param([string]$GdbPort, [string[]]$Commands, [switch]$PowerTarget)
    $gdbArgs = @("-q", "-batch", "-nx", "-ex", "set confirm off", "-ex", "target extended-remote $GdbPort")
    if ($PowerTarget) { $gdbArgs += @("-ex", "monitor tpwr enable") }
    foreach ($c in $Commands) { $gdbArgs += @("-ex", $c) }
    # cmd /c keeps PowerShell 5.1 from turning gdb's stderr into error records.
    $quoted = ($gdbArgs | ForEach-Object { '"' + $_ + '"' }) -join " "
    $out = cmd /c "arm-zephyr-eabi-gdb $quoted 2>&1"
    return ($out -join "`n")
}
