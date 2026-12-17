# setup_box.ps1: set a RelayBox's IP address, subnet mask, gateway and MAC over Ethernet, on a Windows PC
# without Python. Start it with setup_box.cmd. Needs RelayBox firmware 2.x.
#
# It finds boxes by broadcast, so it works even when this PC has no address in the box's subnet, and it
# addresses the chosen box by its MAC, so several new boxes that all start on 192.168.0.250 can be set up
# one at a time. The same protocol as relaybox.py: UDP port 8888, FIND / INFO / SET ... to=<MAC>.
param([int]$Port = 8888)

$ErrorActionPreference = 'Stop'
$DefaultIp = '192.168.0.250'   # where a box that has never been set up answers

# ---- network --------------------------------------------------------------------------------------

# This PC's IPv4 addresses, one per connected network interface.
function Get-LocalIPv4 {
    foreach ($nic in [System.Net.NetworkInformation.NetworkInterface]::GetAllNetworkInterfaces()) {
        if ($nic.OperationalStatus -ne 'Up' -or $nic.NetworkInterfaceType -eq 'Loopback') { continue }
        foreach ($ua in $nic.GetIPProperties().UnicastAddresses) {
            if ($ua.Address.AddressFamily -eq 'InterNetwork') {
                [pscustomobject]@{ Address = $ua.Address; Mask = $ua.IPv4Mask; Name = $nic.Name }
            }
        }
    }
}

# Broadcasts $text out of EVERY network interface (Windows would otherwise use only one), sends
# $directText straight to each address in $direct, and returns the reply lines received within $seconds.
# Stops early once $stop returns true for the replies so far.
function Invoke-Udp([string]$text, [string]$directText, [string[]]$direct, [double]$seconds, [scriptblock]$stop) {
    $socks = @()
    foreach ($a in @(Get-LocalIPv4)) {
        try {
            $u = [System.Net.Sockets.UdpClient]::new([System.Net.IPEndPoint]::new($a.Address, 0))
            $u.EnableBroadcast = $true
            $socks += $u
        } catch { }
    }
    $any = [System.Net.Sockets.UdpClient]::new(0)
    $replies = New-Object System.Collections.Generic.List[string]
    try {
        if ($text) {
            $bytes = [Text.Encoding]::ASCII.GetBytes($text)
            $to = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Broadcast, $Port)
            foreach ($u in $socks) { try { [void]$u.Send($bytes, $bytes.Length, $to) } catch { } }
        }
        if ($directText) {
            $bytes = [Text.Encoding]::ASCII.GetBytes($directText)
            foreach ($h in $direct) {
                try { [void]$any.Send($bytes, $bytes.Length, [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Parse($h), $Port)) } catch { }
            }
        }
        $socks += $any
        $deadline = (Get-Date).AddSeconds($seconds)
        while ((Get-Date) -lt $deadline) {
            $got = $false
            foreach ($u in $socks) {
                while ($u.Available -gt 0) {
                    try {
                        $from = [System.Net.IPEndPoint]::new([System.Net.IPAddress]::Any, 0)
                        $replies.Add([Text.Encoding]::ASCII.GetString($u.Receive([ref]$from)).Trim())
                        $got = $true
                    } catch { break }   # e.g. an ICMP "port unreachable" left over from a direct send
                }
            }
            if ($got -and $stop -and (& $stop $replies)) { break }
            Start-Sleep -Milliseconds 20
        }
    } finally {
        foreach ($u in $socks) { $u.Close() }
    }
    return $replies.ToArray()   # callers wrap the call in @( ) to always get an array
}

# "RelayBox 2.0.1 mac=... ip=... mask=... gw=... port=8888 relays=..." -> object
function ConvertTo-Box([string]$line) {
    if ($line -match '^RelayBox (\S+) mac=(\S+) ip=(\S+) mask=(\S+) gw=(\S+) port=(\d+)') {
        [pscustomobject]@{ Version = $Matches[1]; Mac = $Matches[2].ToUpper(); Ip = $Matches[3]
                           Mask = $Matches[4]; Gw = $Matches[5]; Port = [int]$Matches[6] }
    }
}

# Every box that answers: FIND by broadcast, plus INFO straight to $direct (answered without broadcast,
# so it still gets through if Windows Firewall drops the broadcast replies).
function Find-Boxes([string[]]$direct, [double]$seconds = 2) {
    $boxes = [ordered]@{}
    foreach ($line in @(Invoke-Udp 'FIND' 'INFO' $direct $seconds $null)) {
        $b = ConvertTo-Box $line
        if ($b -and -not $boxes.Contains($b.Mac)) { $boxes[$b.Mac] = $b }
    }
    foreach ($b in $boxes.Values) { $b }   # callers wrap the call in @( )
}

# ---- address checks -------------------------------------------------------------------------------

function ConvertTo-IpBytes([string]$s) {
    if ($s -notmatch '^\s*(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\s*$') { return $null }
    $b = @([int]$Matches[1], [int]$Matches[2], [int]$Matches[3], [int]$Matches[4])
    if (@($b | Where-Object { $_ -gt 255 }).Count) { return $null }
    return , $b
}

function Test-SameSubnet($a, $b, $mask) {
    for ($i = 0; $i -lt 4; $i++) { if (($a[$i] -band $mask[$i]) -ne ($b[$i] -band $mask[$i])) { return $false } }
    return $true
}

function Test-MaskBytes($m) {
    $bits = ($m | ForEach-Object { [Convert]::ToString($_, 2).PadLeft(8, '0') }) -join ''
    return ($bits -match '^1+0*$')
}

# aa:bb:cc:dd:ee:ff, aa-bb-cc-dd-ee-ff or aabbccddeeff -> AA:BB:CC:DD:EE:FF, or $null
function ConvertTo-Mac([string]$s) {
    $s = $s.Trim()
    if ($s -notmatch '^[0-9A-Fa-f]{2}([:-]?[0-9A-Fa-f]{2}){5}$') { return $null }
    $h = ($s -replace '[:-]', '').ToUpper()
    return ((0..5 | ForEach-Object { $h.Substring($_ * 2, 2) }) -join ':')
}

function Test-IpAnswers([string]$ip) {
    try { return ([System.Net.NetworkInformation.Ping]::new().Send($ip, 700).Status -eq 'Success') } catch { return $false }
}

function Read-Default([string]$prompt, [string]$default) {
    $v = Read-Host "$prompt [$default]"
    if ([string]::IsNullOrWhiteSpace($v)) { return $default }
    return $v.Trim()
}

function Read-YesNo([string]$prompt, [bool]$default) {
    $v = Read-Host ($prompt + $(if ($default) { ' (Y/n)' } else { ' (y/N)' }))
    if ([string]::IsNullOrWhiteSpace($v)) { return $default }
    return ($v.Trim() -match '^[Yy]')
}

function Show-Box($b) {
    Write-Host ("  MAC {0}   IP {1}   mask {2}   gateway {3}   firmware {4}" -f $b.Mac, $b.Ip, $b.Mask, $b.Gw, $b.Version)
}

# ---- one box --------------------------------------------------------------------------------------

# Asks for the new settings of $box, sends them and checks the box comes back on them.
# Returns the IP it was given, or $null.
function Set-Box($box, $others, [string]$suggestIp) {
    Write-Host ''
    Write-Host 'Current settings:'
    Show-Box $box
    Write-Host 'Press Enter to keep the value in [brackets].'

    $defIp = if ($suggestIp -and $box.Ip -eq $DefaultIp) { $suggestIp } else { $box.Ip }
    while ($true) {
        $ip = ConvertTo-IpBytes (Read-Default '  IP address' $defIp)
        if ($ip -and ($ip -join '.') -ne '0.0.0.0' -and ($ip -join '.') -ne '255.255.255.255') { break }
        Write-Host '  Not a valid IP address, e.g. 10.1.20.31' -ForegroundColor Yellow
    }
    while ($true) {
        $mask = ConvertTo-IpBytes (Read-Default '  Subnet mask' $box.Mask)
        if ($mask -and (Test-MaskBytes $mask)) { break }
        Write-Host '  Not a valid subnet mask, e.g. 255.255.255.0' -ForegroundColor Yellow
    }
    # host part all zeros or all ones: the subnet's own address or its broadcast address
    $hostBits = @(0..3 | ForEach-Object { $ip[$_] -band (255 -bxor $mask[$_]) })
    $hostMax = @(0..3 | ForEach-Object { 255 -bxor $mask[$_] })
    if (($mask -join '.') -ne '255.255.255.255' -and (($hostBits -join '.') -eq '0.0.0.0' -or ($hostBits -join '.') -eq ($hostMax -join '.'))) {
        Write-Host "  $($ip -join '.') is the subnet's own address or its broadcast address, not a device address." -ForegroundColor Yellow
        return $null
    }
    $oldGw = ConvertTo-IpBytes $box.Gw
    $defGw = if ($oldGw -and (Test-SameSubnet $oldGw $ip $mask)) { $box.Gw } else {
        $n = @(0..3 | ForEach-Object { $ip[$_] -band $mask[$_] }); $n[3] += 1; $n -join '.' }
    while ($true) {
        $gw = ConvertTo-IpBytes (Read-Default '  Gateway' $defGw)
        if ($gw) { break }
        Write-Host '  Not a valid IP address' -ForegroundColor Yellow
    }
    if (-not (Test-SameSubnet $gw $ip $mask)) {
        Write-Host "  Note: gateway $($gw -join '.') is outside the box's subnet." -ForegroundColor Yellow
    }
    while ($true) {
        $mac = ConvertTo-Mac (Read-Default '  MAC address' $box.Mac)
        if (-not $mac) { Write-Host '  Not a valid MAC address, e.g. 02:1A:2B:3C:4D:5E' -ForegroundColor Yellow; continue }
        $first = [Convert]::ToInt32($mac.Substring(0, 2), 16)
        if ($mac -eq '00:00:00:00:00:00' -or $mac -eq 'FF:FF:FF:FF:FF:FF' -or ($first -band 1)) {
            Write-Host '  Not a device MAC address: the first byte must be even (02 is the usual choice).' -ForegroundColor Yellow
            continue
        }
        if ($mac -ne $box.Mac -and @($others | Where-Object { $_.Mac -eq $mac }).Count) {
            Write-Host "  Another box on the network already has $mac." -ForegroundColor Yellow
            continue
        }
        break
    }

    $ipText = $ip -join '.'; $maskText = $mask -join '.'; $gwText = $gw -join '.'
    $changes = @()
    if ($ipText -ne $box.Ip) { $changes += "ip=$ipText" }
    if ($maskText -ne $box.Mask) { $changes += "mask=$maskText" }
    if ($gwText -ne $box.Gw) { $changes += "gw=$gwText" }
    if ($mac -ne $box.Mac) { $changes += "mac=$mac" }
    if (-not $changes.Count) {
        Write-Host 'Nothing changed.'
        return $box.Ip
    }

    if ($ipText -ne $box.Ip) {
        $warn = $null
        $clash = @($others | Where-Object { $_.Ip -eq $ipText })
        if ($clash.Count) { $warn = "Box $($clash[0].Mac) already uses $ipText." }
        elseif (Test-IpAnswers $ipText) { $warn = "Something on the network already answers on $ipText (ping)." }
        if ($warn) {
            Write-Host "  $warn" -ForegroundColor Yellow
            if (-not (Read-YesNo '  Use it anyway?' $false)) { return $null }
        }
    }

    Write-Host ''
    Write-Host ("Box {0}: {1}" -f $box.Mac, ($changes -join '  '))
    if (-not (Read-YesNo 'Save these settings to the box?' $true)) { return $null }

    $cmd = 'SET ' + ($changes -join ' ') + ' to=' + $box.Mac
    $reply = @(Invoke-Udp $cmd $null @() 3 { param($r) @($r | Where-Object { $_ -match '^(OK|ERR)' }).Count -gt 0 }) |
        Where-Object { $_ -match '^(OK|ERR)' } | Select-Object -First 1
    if ($reply -like 'ERR*') {
        Write-Host "The box refused: $reply" -ForegroundColor Red
        return $null
    }
    if ($reply) { Write-Host 'Saved. The box is restarting...' } else { Write-Host 'No answer to SET (yet). Checking whether the box restarted on the new settings...' }

    # It restarts in a few seconds: look for it, by MAC, on its new settings.
    $deadline = (Get-Date).AddSeconds(25)
    while ((Get-Date) -lt $deadline) {
        Start-Sleep -Seconds 2
        $now = @(Find-Boxes @($ipText) 1.5) | Where-Object { $_.Mac -eq $mac } | Select-Object -First 1
        if ($now -and $now.Ip -eq $ipText -and $now.Mask -eq $maskText -and $now.Gw -eq $gwText) {
            Write-Host 'Done. The box is running on:' -ForegroundColor Green
            Show-Box $now
            $reach = @(Get-LocalIPv4 | Where-Object { Test-SameSubnet $_.Address.GetAddressBytes() $ip $mask })
            if (-not $reach.Count) {
                Write-Host "Note: this PC has no address in $ipText's subnet, so it can find the box but not control it." -ForegroundColor Yellow
            }
            return $ipText
        }
    }
    Write-Host "The box did not come back on $ipText within 25 s." -ForegroundColor Red
    Write-Host 'Search again: it may have kept its old settings, or Windows Firewall may be dropping its answers.'
    return $null
}

# ---- main -----------------------------------------------------------------------------------------

Write-Host 'RelayBox setup: IP address, subnet mask, gateway and MAC'
$suggest = $null
while ($true) {
    Write-Host ''
    Write-Host "Searching for RelayBoxes (UDP port $Port)..."
    $boxes = @(Find-Boxes @($DefaultIp) 2)
    if (-not $boxes.Count) {
        Write-Host 'No box answered. Check that:' -ForegroundColor Yellow
        Write-Host '  - the box is powered and its Ethernet cable is on the same network (or switch) as this PC;'
        Write-Host '  - it runs firmware 2.x (1.x boxes do not answer: install 2.x with flash_usb.cmd);'
        Write-Host '  - Windows Firewall lets "Windows PowerShell" receive on this network. If Windows asked, allow it.'
        Write-Host "    Or give this PC an address in the box's subnet, e.g. 192.168.0.1 / 255.255.255.0 for a new box."
        if (Read-YesNo 'Search again?' $true) { continue }
        break
    }
    Write-Host ''
    for ($i = 0; $i -lt $boxes.Count; $i++) {
        Write-Host ("{0,3}. {1}   {2,-15}  mask {3}  gw {4}  fw {5}{6}" -f ($i + 1), $boxes[$i].Mac, $boxes[$i].Ip,
            $boxes[$i].Mask, $boxes[$i].Gw, $boxes[$i].Version, $(if ($boxes[$i].Ip -eq $DefaultIp) { '  (new)' } else { '' }))
    }
    Write-Host ''
    $n = Read-Host "Box to set up (1-$($boxes.Count)), R to search again, Q to quit"
    if ($n -match '^[Qq]') { break }
    if ($n -notmatch '^\d+$' -or [int]$n -lt 1 -or [int]$n -gt $boxes.Count) { continue }
    $box = $boxes[[int]$n - 1]
    $others = @($boxes | Where-Object { $_.Mac -ne $box.Mac })
    $done = Set-Box $box $others $suggest
    if ($done) {
        # next new box: suggest the following address
        $b = ConvertTo-IpBytes $done
        if ($b[3] -lt 254) { $b[3] += 1; $suggest = $b -join '.' }
    }
    if (-not (Read-YesNo 'Set up another box?' $true)) { break }
}
