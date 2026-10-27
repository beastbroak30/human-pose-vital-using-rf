# RuView bench - PC Wi-Fi IP provisioning (SSID-scoped).
#
# Sets this PC to 192.168.1.30/24, gateway 192.168.1.1, but ONLY while the
# Wi-Fi adapter is associated with the "Ruview" SSID. On any other network the
# adapter is returned to DHCP, so the address is never global.
#
# Usage (double-click or from any shell - it self-elevates):
#   powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1
#   powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1 -Watch
#   powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1 -Dhcp
#   powershell -ExecutionPolicy Bypass -File D:\Ruview_v1\provision_pc_ip.ps1 -Status
#
# Bench plan: PC .30 | C3 .5 | S3 .10 / .11 / .12 | gateway .1

[CmdletBinding()]
param(
    [string]$Ssid = 'Ruview',
    [string]$Address = '192.168.1.30',
    [int]$PrefixLength = 24,
    [string]$Gateway = '192.168.1.1',
    [string]$Dns = '192.168.1.1',
    [string]$InterfaceAlias,
    [switch]$Watch,
    [int]$IntervalSeconds = 20,
    [switch]$Dhcp,
    [switch]$Status,
    [switch]$NoElevate
)

$ErrorActionPreference = 'Stop'

function Test-Admin {
    $id = [Security.Principal.WindowsIdentity]::GetCurrent()
    (New-Object Security.Principal.WindowsPrincipal($id)).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
}

if (-not (Test-Admin) -and -not $NoElevate) {
    $cliArgs = @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$PSCommandPath`"",
              '-Ssid', $Ssid, '-Address', $Address, '-PrefixLength', $PrefixLength,
              '-Gateway', $Gateway, '-Dns', $Dns)
    if ($InterfaceAlias) { $cliArgs += @('-InterfaceAlias', $InterfaceAlias) }
    if ($Watch) { $cliArgs += '-Watch' }
    if ($Dhcp) { $cliArgs += '-Dhcp' }
    if ($Status) { $cliArgs += '-Status' }
    Write-Host "requesting administrator rights..." -ForegroundColor Yellow
    Start-Process -FilePath 'powershell.exe' -Verb RunAs -ArgumentList $cliArgs | Out-Null
    return
}

function Get-WifiAdapter {
    param([string]$Alias)
    if ($Alias) { return Get-NetAdapter -Name $Alias -ErrorAction Stop }
    $adapter = Get-NetAdapter -ErrorAction SilentlyContinue |
        Where-Object { $_.InterfaceDescription -match 'Wi-?Fi|Wireless|WLAN' } |
        Select-Object -First 1
    return $adapter
}

function Get-CurrentSsid {
    param([string]$Alias)
    try {
        $profile = Get-NetConnectionProfile -InterfaceAlias $Alias -ErrorAction Stop
        if ($profile -and $profile.Name) { return $profile.Name }
    } catch { }
    foreach ($line in (netsh wlan show interfaces)) {
        if ($line -match '^\s*SSID\s*:\s*(.+)$') { return $Matches[1].Trim() }
    }
    return ''
}

function Get-PrefixMask {
    param([int]$Prefix)
    if ($Prefix -ge 32) { return '255.255.255.255' }
    $m = [uint32]::MaxValue -shl (32 - $Prefix)
    return '{0}.{1}.{2}.{3}' -f (($m -shr 24) -band 255), (($m -shr 16) -band 255),
        (($m -shr 8) -band 255), ($m -band 255)
}

function Get-PrimaryRssi {
    $rssi = (netsh wlan show interfaces | Select-String -Pattern 'Signal|RSSI').Line
    if ($rssi) { return ($rssi -split ':', 2)[1].Trim() }
    return ''
}

function Show-State {
    param($Adapter)
    $current = Get-CurrentSsid -Alias $Adapter.Name
    $ip = Get-NetIPAddress -InterfaceAlias $Adapter.Name -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.PrefixOrigin -ne 'WellKnown' } | Select-Object -First 1
    Write-Host ''
    Write-Host ('adapter : {0} ({1})' -f $Adapter.Name, $Adapter.InterfaceDescription)
    Write-Host ('ssid    : {0}' -f ($(if ($current) { $current } else { '<not connected>' })))
    Write-Host ('ip      : {0}/{1}  origin={2}' -f $ip.IPAddress, $ip.PrefixLength, $ip.PrefixOrigin)
    Write-Host ('target  : {0}/{1} gw {2} dns {3} on ssid "{4}"' -f $Address, $PrefixLength, $Gateway, $Dns, $Ssid)
    $signal = Get-PrimaryRssi
    if ($signal) { Write-Host ('signal  : {0}' -f $signal) }
    Write-Host ''
}

function Set-DhcpMode {
    param($Adapter)
    $ip = Get-NetIPAddress -InterfaceAlias $Adapter.Name -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.PrefixOrigin -eq 'Manual' } | Select-Object -First 1
    if ($ip) {
        netsh interface ip set address name="$($Adapter.Name)" source=dhcp | Out-Null
        netsh interface ip set dns name="$($Adapter.Name)" source=dhcp | Out-Null
        Write-Host "reverted $($Adapter.Name) to DHCP (not on '$Ssid')" -ForegroundColor Yellow
    }
}

function Set-StaticMode {
    param($Adapter)
    $ip = Get-NetIPAddress -InterfaceAlias $Adapter.Name -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.PrefixOrigin -ne 'WellKnown' } | Select-Object -First 1
    if ($ip -and $ip.PrefixOrigin -eq 'Manual' -and $ip.IPAddress -eq $Address) {
        Write-Host "already $Address on $($Adapter.Name) (ssid '$Ssid')" -ForegroundColor Green
        return
    }
    $mask = Get-PrefixMask -Prefix $PrefixLength
    netsh interface ip set address name="$($Adapter.Name)" source=static address=$Address mask=$mask gateway=$Gateway | Out-Null
    netsh interface ip set dns name="$($Adapter.Name)" source=static address=$Dns | Out-Null
    Write-Host "set $Address/$PrefixLength gw $Gateway on $($Adapter.Name) (ssid '$Ssid')" -ForegroundColor Green
}

$adapter = Get-WifiAdapter -Alias $InterfaceAlias
if (-not $adapter) {
    Write-Error "no Wi-Fi adapter found (use -InterfaceAlias)"
}

if ($Status) {
    Show-State -Adapter $adapter
    return
}

do {
    $ssidNow = Get-CurrentSsid -Alias $adapter.Name
    if ($Dhcp) {
        Set-DhcpMode -Adapter $adapter
    } elseif ($ssidNow -eq $Ssid) {
        Set-StaticMode -Adapter $adapter
    } else {
        Set-DhcpMode -Adapter $adapter
    }
    Show-State -Adapter $adapter
    if (-not $Watch) { break }
    Start-Sleep -Seconds $IntervalSeconds
} while ($true)
