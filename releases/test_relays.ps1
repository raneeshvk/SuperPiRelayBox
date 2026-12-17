# test_relays.ps1: check, after assembly, that each of a RelayBox's 32 relays can be switched over UDP.
# Start it with test_relays.cmd. Windows PowerShell only, nothing to install. The same test as
# "relaybox.py IP test" on Linux.
#
# The box answers every relay command with the pin level it reads back from its MCP23017 after switching,
# so the tool checks the box received and carried out each command. Whether the relay itself clicked only
# you can see: in step mode you confirm each one. Relay states are put back as they were when you quit.
param([string]$Ip, [int]$Port = 8888, [ValidateSet('0', '1')][string]$On = '0')

$ErrorActionPreference = 'Stop'
$Off = if ($On -eq '0') { '1' } else { '0' }

# Relay n (1-32) -> its relay module and channel, as wired (see the schematic's channel map).
function Get-BoardChannel([int]$n) {
    if ($n -le 8) { return "K1 CH$(9 - $n)" }
    if ($n -le 16) { return "K2 CH$($n - 8)" }
    if ($n -le 24) { return "K3 CH$(25 - $n)" }
    return "K4 CH$($n - 24)"
}

# Sends $text to the box and returns its answer, or $null after 3 tries of 0.5 s.
function Invoke-Box([string]$text) {
    $bytes = [Text.Encoding]::ASCII.GetBytes($text)
    for ($try = 0; $try -lt 3; $try++) {
        while ($udp.Available -gt 0) {   # drop late answers to an earlier try
            try { $from = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Any, 0); [void]$udp.Receive([ref]$from) } catch { break }
        }
        try { [void]$udp.Send($bytes, $bytes.Length, $box) } catch { continue }
        $deadline = (Get-Date).AddMilliseconds(500)
        while ((Get-Date) -lt $deadline) {
            try {
                $from = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Any, 0)
                $data = $udp.Receive([ref]$from)
                if ($from.Address.Equals($box.Address)) { return [Text.Encoding]::ASCII.GetString($data).Trim() }
            } catch { break }   # timeout, or ICMP "port unreachable"
        }
    }
    return $null
}

# XX0 / XX1 / XX2, XX = relay - 1 in hex. Returns 0, 1 or $null.
function Invoke-Relay([int]$n, [string]$action) {
    $r = Invoke-Box ('{0:x2}{1}' -f ($n - 1), $action)
    if ($r -eq '0' -or $r -eq '1') { return [int]$r }
    return $null
}

# Switches relay n; returns a problem description, or $null.
function Switch-Relay([int]$n, [string]$action) {
    $r = Invoke-Relay $n $action
    if ($null -eq $r) { return 'no answer' }
    if ($r -ne [int]$action) { return "box read back $r after command $action" }
    return $null
}

function Set-AllOff {
    $bad = @(1..32 | Where-Object { Switch-Relay $_ $Off })
    if ($bad.Count) { Write-Host ('Could not switch off: ' + (($bad | ForEach-Object { "R$_" }) -join ' ')) -ForegroundColor Yellow }
}

function Show-Status {
    for ($row = 0; $row -lt 4; $row++) {
        $cells = for ($n = $row * 8 + 1; $n -le $row * 8 + 8; $n++) {
            $s = Invoke-Relay $n '2'
            $t = if ($null -eq $s) { '?' } elseif ($s -eq [int]$On) { 'ON' } else { 'off' }
            '{0,-3} {1,-3}' -f "R$n", $t
        }
        Write-Host ('  ' + ($cells -join '  '))
    }
}

function Start-Run([bool]$step) {
    Set-AllOff
    $problems = [ordered]@{}
    Write-Host 'Watch the relay modules: each relay is switched on, then off, one at a time.'
    for ($n = 1; $n -le 32; $n++) {
        $label = '{0,-3} ({1})' -f "R$n", (Get-BoardChannel $n)
        $p = Switch-Relay $n $On
        $extra = if ($p) { " - $p" } else { '' }
        $v = ''
        if ($step) {
            $v = (Read-Host "$label on$extra. Did it click and its LED light? (Y/n/q)").Trim().ToLower()
        } else {
            Write-Host "$label on$extra"
            Start-Sleep -Milliseconds 800
        }
        $p2 = Switch-Relay $n $Off
        $notes = @()
        if ($p) { $notes += $p }
        if ($p2) { $notes += "off: $p2" }
        if ($v.StartsWith('n')) { $notes += 'not seen to switch' }
        if ($notes.Count) { $problems["$n"] = $notes }
        if ($v.StartsWith('q')) { break }
        if (-not $step) { Start-Sleep -Milliseconds 200 }
    }
    Write-Host ''
    if ($problems.Count) {
        Write-Host "PROBLEMS on $($problems.Count) relay(s):" -ForegroundColor Red
        foreach ($k in $problems.Keys) {
            Write-Host ('  {0,-3} ({1}): {2}' -f "R$k", (Get-BoardChannel ([int]$k)), ($problems[$k] -join '; '))
        }
    } else {
        $seen = if ($step) { ' and were seen to switch' } else { '' }
        Write-Host "All relays answered as expected$seen." -ForegroundColor Green
    }
}

# ---- main -----------------------------------------------------------------------------------------

Write-Host 'RelayBox relay test over UDP'
if (-not $Ip) { $Ip = (Read-Host 'Box IP address').Trim() }
$addr = $null
if (-not [System.Net.IPAddress]::TryParse($Ip, [ref]$addr) -or $addr.AddressFamily -ne 'InterNetwork') {
    Write-Host "Not an IP address: $Ip" -ForegroundColor Red
    exit 1
}
$box = [System.Net.IPEndPoint]::new($addr, $Port)
$udp = [System.Net.Sockets.UdpClient]::new(0)
$udp.Client.ReceiveTimeout = 500

$info = Invoke-Box 'INFO'
if (-not $info) {
    Write-Host "No reply from $Ip on UDP port $Port." -ForegroundColor Red
    Write-Host "Check that this PC has an address in the box's subnet on the network port the box is plugged into."
    Write-Host 'setup_box.cmd lists every box on the network with its IP.'
    exit 1
}
Write-Host $info
$saved = New-Object object[] 32   # filled by index: a pipeline would drop the $null of a relay that does not answer
for ($n = 1; $n -le 32; $n++) { $saved[$n - 1] = Invoke-Relay $n '2' }
$silent = @(1..32 | Where-Object { $null -eq $saved[$_ - 1] })
if ($silent.Count) { Write-Host ('Relays that did not answer a status request: ' + (($silent | ForEach-Object { "R$_" }) -join ' ')) -ForegroundColor Yellow }
$why = if ($On -eq '0') { ' (the relay modules are active-low)' } else { '' }
Write-Host "'On' (energise) = command $On$why. If on this box '$Off' is what clicks a relay, run again with -On $Off."

$help = "Commands:  s = step through R1-R32, you confirm each click   a = automatic run (about 1 s each)`n" +
        "           5 on / 5 off = one relay   off = all off   st = status   q = quit"
Write-Host $help
try {
    while ($true) {
        $cmd = (Read-Host '>').Trim().ToLower()
        if ($cmd -in 'q', 'quit', 'exit') { break }
        elseif ($cmd -eq 's') { Start-Run $true }
        elseif ($cmd -eq 'a') { Start-Run $false }
        elseif ($cmd -eq 'off') { Set-AllOff }
        elseif ($cmd -in 'st', 'status') { Show-Status }
        elseif ($cmd -match '^(\d+)\s+(on|off)$' -and [int]$Matches[1] -ge 1 -and [int]$Matches[1] -le 32) {
            $n = [int]$Matches[1]; $word = $Matches[2]
            $p = Switch-Relay $n $(if ($word -eq 'on') { $On } else { $Off })
            Write-Host ("R$n ($(Get-BoardChannel $n)) $word" + $(if ($p) { " - $p" } else { '' }))
        }
        elseif ($cmd) { Write-Host $help }
    }
} finally {
    Write-Host 'Putting the relays back as they were...'
    for ($n = 1; $n -le 32; $n++) {
        if ($null -ne $saved[$n - 1]) { [void](Invoke-Relay $n ([string]$saved[$n - 1])) }
    }
    $udp.Close()
}
