# flash_usb.ps1: install RelayBox or RelayBox Tester firmware (.uf2) over USB on a Windows PC, without
# PlatformIO or Python. Start it with flash_usb.cmd: double-click it, or drop a .uf2 file onto it.
#
# The script restarts the board into its USB bootloader through its USB serial port. A board with no
# firmware yet has no serial port: the script then asks for the BOOTSEL button instead. It refuses an
# image built for the other board's chip, copies the image, and waits for the board to restart.
# For a RelayBox it can also write the IP address, subnet mask, gateway and MAC in the same step.
param([string]$Uf2)

$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path

# The two boards, by chip. Drive = the bootloader drive's volume name.
$Chips = @{
    'RP2040' = @{ Drive = 'RPI-RP2'; Board = 'RelayBox (W5100S-EVB-Pico)'; Button = 'BOOTSEL' }
    'RP2350' = @{ Drive = 'RP2350';  Board = 'RelayBox Tester (RP2350-ETH)'; Button = 'BOOT' }
}

function Fail([string]$msg) {
    Write-Host ''
    Write-Host "FAILED: $msg" -ForegroundColor Red
    exit 1
}

# Runs $test every half second until it returns something, for up to $seconds. Returns what it returned.
function Wait-Until([scriptblock]$test, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ($true) {
        $r = @(& $test)
        if ($r.Count) { return $r }
        if ((Get-Date) -ge $deadline) { return }
        Start-Sleep -Milliseconds 500
    }
}

# Which chip a .uf2 is for, from the family IDs in its blocks. Also checks it is a well-formed UF2.
function Get-Uf2Chip([string]$path) {
    $b = [IO.File]::ReadAllBytes($path)
    if ($b.Length -eq 0 -or $b.Length % 512 -ne 0) { throw 'not a UF2 file' }
    $families = @{}
    for ($o = 0; $o -lt $b.Length; $o += 512) {
        # compared as hex text: Windows PowerShell reads hex literals above 0x7FFFFFFF as negative numbers
        $magic = ('{0:X8}' -f [BitConverter]::ToUInt32($b, $o)) + ('{0:X8}' -f [BitConverter]::ToUInt32($b, $o + 4)) +
                 ('{0:X8}' -f [BitConverter]::ToUInt32($b, $o + 508))
        if ($magic -ne '0A3246559E5D51570AB16F30') { throw "not a UF2 file (bad block at byte $o)" }
        if ([BitConverter]::ToUInt32($b, $o + 8) -band 0x2000) {
            $families['{0:X8}' -f [BitConverter]::ToUInt32($b, $o + 28)] = $true
        }
    }
    $rp2040 = $families.ContainsKey('E48BFF56')
    $rp2350 = $families.ContainsKey('E48BFF59') -or $families.ContainsKey('E48BFF5A') -or $families.ContainsKey('E48BFF5B')
    if ($rp2040 -and -not $rp2350) { return 'RP2040' }
    if ($rp2350 -and -not $rp2040) { return 'RP2350' }
    throw "it doesn't say which chip it is for (UF2 families: $($families.Keys -join ', '))"
}

# Boards in bootloader mode: removable drives named RPI-RP2 or RP2350 that hold INFO_UF2.TXT.
function Find-BootDrives {
    Get-CimInstance Win32_LogicalDisk |
        Where-Object { $_.VolumeName -eq 'RPI-RP2' -or $_.VolumeName -eq 'RP2350' } |
        Where-Object { Test-Path -LiteralPath (Join-Path ($_.DeviceID + '\') 'INFO_UF2.TXT') }
}

# Boards running firmware: USB serial ports with the Raspberry Pi vendor ID (2E8A).
function Find-PicoPorts {
    Get-CimInstance Win32_PnPEntity |
        Where-Object { $_.PNPDeviceID -like 'USB\VID_2E8A*' -and $_.Name -match '\(COM\d+\)' } |
        ForEach-Object {
            $null = $_.Name -match '\((COM\d+)\)'
            [pscustomobject]@{ Port = $Matches[1]; Name = $_.Name }
        }
}

# Opening the port at 1200 baud and dropping DTR makes the Arduino-Pico firmware restart into the
# USB bootloader.
function Reset-ToBootloader([string]$port) {
    try {
        $sp = New-Object System.IO.Ports.SerialPort $port, 1200
        $sp.DtrEnable = $true
        $sp.Open()
        Start-Sleep -Milliseconds 100
        $sp.DtrEnable = $false
        Start-Sleep -Milliseconds 100
        $sp.Close()
    } catch {
        # the port often disappears under us as the board restarts: the drive check that follows decides
    }
}

# ---- network settings written together with the RelayBox firmware --------------------------------
#
# The RelayBox keeps its settings in a 256-byte EEPROM image at the start of the last 4 KB flash sector
# (_EEPROM_start = 0x101FF000 in the RelayBox build). One extra UF2 block written there gives the box its
# settings at first start. Layout (RelayBox/firmware/src/config.h):
#   0..5 MAC (all FF = make one from the Pico's unique ID)   6..9 IP   10..13 relay states (FF = all off)
#   16.. "RCFG" magic, version 1, mask[4], gateway[4], dns[4], UDP port (little-endian)
# The bootloader erases the whole sector before writing the block, so anything else stored there goes.

function ConvertTo-IpBytes([string]$s) {
    if ($s -notmatch '^\s*(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})\s*$') { return $null }
    $b = @([int]$Matches[1], [int]$Matches[2], [int]$Matches[3], [int]$Matches[4])
    if (@($b | Where-Object { $_ -gt 255 }).Count) { return $null }
    return , $b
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

# Asks for IP, mask, gateway and MAC. Returns them, or $null if the user does not confirm.
function Read-NetSettings {
    while ($true) {
        $ip = ConvertTo-IpBytes (Read-Host '  IP address, e.g. 10.1.20.31')
        if ($ip -and ($ip -join '.') -ne '0.0.0.0' -and ($ip -join '.') -ne '255.255.255.255') { break }
        Write-Host '  Not a valid IP address' -ForegroundColor Yellow
    }
    while ($true) {
        $mask = ConvertTo-IpBytes (Read-Default '  Subnet mask' '255.255.255.0')
        $bits = if ($mask) { ($mask | ForEach-Object { [Convert]::ToString($_, 2).PadLeft(8, '0') }) -join '' } else { '' }
        if ($bits -match '^1+0*$') { break }
        Write-Host '  Not a valid subnet mask, e.g. 255.255.255.0' -ForegroundColor Yellow
    }
    $net = @(0..3 | ForEach-Object { $ip[$_] -band $mask[$_] })
    $net[3] = [Math]::Min($net[3] + 1, 255)
    while ($true) {
        $gw = ConvertTo-IpBytes (Read-Default '  Gateway' ($net -join '.'))
        if ($gw) { break }
        Write-Host '  Not a valid IP address' -ForegroundColor Yellow
    }
    while ($true) {
        $m = Read-Host "  MAC address (Enter = automatic: the box's own unique 02:... address)"
        if ([string]::IsNullOrWhiteSpace($m)) { $mac = $null; $macText = 'automatic'; break }
        $m = $m.Trim()
        if ($m -match '^[0-9A-Fa-f]{2}([:-]?[0-9A-Fa-f]{2}){5}$') {
            $h = $m -replace '[:-]', ''
            $mac = @(0..5 | ForEach-Object { [Convert]::ToInt32($h.Substring($_ * 2, 2), 16) })
            $macText = ($mac | ForEach-Object { '{0:X2}' -f $_ }) -join ':'
            $zero = -not @($mac | Where-Object { $_ -ne 0 }).Count
            $ones = -not @($mac | Where-Object { $_ -ne 255 }).Count
            if (-not $zero -and -not $ones -and -not ($mac[0] -band 1)) { break }
        }
        Write-Host '  Not a valid device MAC address, e.g. 02:1A:2B:3C:4D:5E (the first byte must be even)' -ForegroundColor Yellow
    }
    Write-Host ''
    Write-Host ("  The box will start on IP {0}, mask {1}, gateway {2}, MAC {3}, UDP port 8888." -f
        ($ip -join '.'), ($mask -join '.'), ($gw -join '.'), $macText)
    if (-not (Read-YesNo '  Correct?' $true)) { return $null }
    return @{ Ip = $ip; Mask = $mask; Gw = $gw; Mac = $mac; Text = "$($ip -join '.') (MAC $macText)" }
}

# Writes a copy of the .uf2 with one more block that holds the settings. Returns the copy's path.
function New-SettingsUf2([string]$path, $s) {
    $in = [IO.File]::ReadAllBytes($path)
    $n = $in.Length / 512
    $out = New-Object byte[] ($in.Length + 512)
    [Array]::Copy($in, $out, $in.Length)
    $put = { param($at, [uint32]$v) [Array]::Copy([BitConverter]::GetBytes($v), 0, $out, $at, 4) }
    $hex = { param($h) [Convert]::ToUInt32($h, 16) }

    # every block carries the total block count: one more now
    for ($k = 0; $k -lt $n; $k++) { & $put ($k * 512 + 24) ($n + 1) }

    $ee = New-Object byte[] 256
    for ($i = 0; $i -lt 256; $i++) { $ee[$i] = 255 }
    if ($s.Mac) { for ($i = 0; $i -lt 6; $i++) { $ee[$i] = $s.Mac[$i] } }
    for ($i = 0; $i -lt 4; $i++) { $ee[6 + $i] = $s.Ip[$i] }
    $cfg = @(0x52, 0x43, 0x46, 0x47, 1) + $s.Mask + $s.Gw + @(8, 8, 8, 8) + @(0xB8, 0x22)   # "RCFG", v1, ..., port 8888
    for ($i = 0; $i -lt $cfg.Count; $i++) { $ee[16 + $i] = $cfg[$i] }

    $o = $n * 512
    & $put $o        (& $hex '0A324655')     # UF2 magic
    & $put ($o + 4)  (& $hex '9E5D5157')
    & $put ($o + 8)  (& $hex '00002000')     # flags: family ID present
    & $put ($o + 12) (& $hex '101FF000')     # target address: the EEPROM sector
    & $put ($o + 16) 256                     # payload size
    & $put ($o + 20) $n                      # block number
    & $put ($o + 24) ($n + 1)                # total blocks
    & $put ($o + 28) (& $hex 'E48BFF56')     # family: RP2040
    [Array]::Copy($ee, 0, $out, $o + 32, 256)
    & $put ($o + 508) (& $hex '0AB16F30')    # final magic

    $tmp = Join-Path $env:TEMP ([IO.Path]::GetFileNameWithoutExtension($path) + '-with-settings.uf2')
    [IO.File]::WriteAllBytes($tmp, $out)
    return $tmp
}

Write-Host 'RelayBox / RelayBox Tester: install firmware over USB'
Write-Host ''

# ---- 1. the image --------------------------------------------------------------------------------
if (-not $Uf2) {
    $files = @(Get-ChildItem -LiteralPath $here -Filter *.uf2 | Sort-Object Name)
    if ($files.Count -eq 0) { Fail "no .uf2 file in $here" }
    Write-Host 'Firmware files:'
    for ($i = 0; $i -lt $files.Count; $i++) { Write-Host ('  {0}. {1}' -f ($i + 1), $files[$i].Name) }
    $n = Read-Host "Which one? (1-$($files.Count))"
    if ($n -notmatch '^\d+$' -or [int]$n -lt 1 -or [int]$n -gt $files.Count) { Fail "no file number '$n'" }
    $Uf2 = $files[[int]$n - 1].FullName
}
if (-not (Test-Path -LiteralPath $Uf2 -PathType Leaf)) { Fail "file not found: $Uf2" }
$Uf2 = (Resolve-Path -LiteralPath $Uf2).Path
$leaf = Split-Path -Leaf $Uf2
try { $chip = Get-Uf2Chip $Uf2 } catch { Fail "${leaf}: $($_.Exception.Message)" }
$want = $Chips[$chip]
Write-Host ''
Write-Host "Image: $leaf"
Write-Host "For:   $($want.Board), $chip"

$settings = $null
if ($chip -eq 'RP2040') {
    Write-Host ''
    Write-Host 'The box can get its IP address, subnet mask, gateway and MAC in the same step.'
    Write-Host 'If you do, they replace the settings already stored on the box, and its saved relay states (all off).'
    Write-Host 'If you do not, the box keeps its settings (a new box starts on 192.168.0.250).'
    while (Read-YesNo 'Set them now?' $false) {
        $settings = Read-NetSettings
        if ($settings) { break }
    }
}

# ---- 2. connect ----------------------------------------------------------------------------------
Write-Host ''
if ($chip -eq 'RP2040') {
    Write-Host 'DISCONNECT THE RELAYBOX 5 V SUPPLY (J1) BEFORE CONNECTING USB.' -ForegroundColor Yellow
    Write-Host "J1 feeds the Pico board's USB power pin directly and would back-feed this PC's USB port." -ForegroundColor Yellow
    Write-Host 'Ethernet can stay connected.'
    Write-Host ''
}
$null = Read-Host 'Connect the board to this PC by USB, then press Enter'

# ---- 3. bootloader mode --------------------------------------------------------------------------
$null = Wait-Until { if ((Find-BootDrives) -or (Find-PicoPorts)) { $true } } 5
$drives = @(Find-BootDrives)
if ($drives.Count -eq 0) {
    $ports = @(Find-PicoPorts)
    if ($ports.Count -gt 1) {
        Fail "more than one Raspberry Pi board is connected ($(($ports | ForEach-Object { $_.Port }) -join ', ')). Connect only the one to flash."
    }
    if ($ports.Count -eq 1) {
        Write-Host "Restarting the board on $($ports[0].Port) into its USB bootloader..."
        Reset-ToBootloader $ports[0].Port
        $drives = @(Wait-Until { Find-BootDrives } 15)
    }
    if ($drives.Count -eq 0) {
        Write-Host ''
        Write-Host 'The board did not show up as a USB drive. Put it into bootloader mode by hand:'
        Write-Host "  unplug USB, hold the $($want.Button) button, plug USB back in, then release the button."
        Write-Host "Waiting for the $($want.Drive) drive (up to 2 minutes, Ctrl+C to stop)..."
        $drives = @(Wait-Until { Find-BootDrives } 120)
        if ($drives.Count -eq 0) { Fail "no $($want.Drive) drive appeared" }
    }
}
if ($drives.Count -gt 1) {
    Fail "more than one board is in bootloader mode ($(($drives | ForEach-Object { "$($_.DeviceID) $($_.VolumeName)" }) -join ', ')). Connect only the one to flash."
}
$drive = $drives[0]
$d = $drive.DeviceID
if ($drive.VolumeName -ne $want.Drive) {
    Fail ("the board on $d is a $($drive.VolumeName), but $leaf is for $chip ($($want.Board)). " +
          'Nothing was written. Unplug USB to restart the board on its old firmware.')
}

# ---- 4. install ----------------------------------------------------------------------------------
$image = $Uf2
if ($settings) {
    $image = New-SettingsUf2 $Uf2 $settings
    Write-Host "Writing $leaf with the settings for $($settings.Text) to $d ($($drive.VolumeName))..."
} else {
    Write-Host "Writing $leaf to $d ($($drive.VolumeName))..."
}
$copyError = ''
try { Copy-Item -LiteralPath $image -Destination "$d\" } catch { $copyError = $_.Exception.Message }
if ($settings) { Remove-Item -LiteralPath $image -ErrorAction SilentlyContinue }
# The bootloader restarts the board as soon as it has the whole image, so the drive disappears.
$gone = Wait-Until { if (-not (Find-BootDrives | Where-Object { $_.DeviceID -eq $d })) { $true } } 30
if (-not $gone) { Fail "the $($drive.VolumeName) drive is still there, so the board did not take the image. $copyError" }
Write-Host 'Installed. The board is restarting on the new firmware.' -ForegroundColor Green

$ports = @(Wait-Until { Find-PicoPorts } 15)
if ($ports.Count) {
    Write-Host "The new firmware is running (USB serial port $($ports[0].Port))."
} else {
    Write-Host 'No USB serial port came back within 15 s. If the board does not work, run this again.' -ForegroundColor Yellow
}

if ($chip -eq 'RP2040') {
    Write-Host ''
    Write-Host 'UNPLUG USB NOW, then reconnect the 5 V supply.' -ForegroundColor Yellow
    Write-Host 'On USB alone the relay boards run from the PC, and restored relays can draw more than a USB port supplies.'
    if ($settings) {
        Write-Host "The box starts on $($settings.Text)."
    } else {
        Write-Host 'A new box answers on 192.168.0.250. A box that was already set up keeps its MAC, IP and relay states.'
        Write-Host 'To set or change them over Ethernet, use setup_box.cmd.'
    }
}
