# Applies a static IPv4 to the Wi-Fi adapter ONLY while it is joined to one
# specific SSID. On any other network the adapter is returned to DHCP, so the
# machine is never pinned to a static address globally.
#
# Requires an elevated shell (netsh changes the adapter).
#
#   powershell -ExecutionPolicy Bypass -File tools\wifi_ip_for_ssid.ps1
#   powershell -ExecutionPolicy Bypass -File tools\wifi_ip_for_ssid.ps1 -Watch
#
# Defaults match the RuView bench plan:
#   SSID RuView -> PC 192.168.1.30/24, gw 192.168.1.1
#   node IPs: C3 192.168.1.5, S3 192.168.1.10 / .11 / .12

[CmdletBinding()]
param(
    [string]$Ssid = 'Ruview',
    [string]$Address = '192.168.1.30',
    [string]$PrefixLength = '24',
    [string]$Gateway = '192.168.1.1',
    [string]$Dns = '192.168.1.1',
    [string]$InterfaceAlias,
    [switch]$Watch,
    [int]$IntervalSeconds = 20
)

$ErrorActionPreference = 'Stop'

function Get-WifiAdapter {
    param([string]$Alias)
    if ($Alias) {
        return Get-NetAdapter -Name $Alias -ErrorAction Stop
    }
    $up = Get-NetAdapter |
        Where-Object { $_.Status -eq 'Up' -and $_.InterfaceDescription -match 'Wi-?Fi|Wireless|WLAN' } |
        Sort-Object -Property ifIndex |
        Select-Object -First 1
    if (-not $up) {
        $up = Get-NetAdapter | Where-Object { $_.Status -eq 'Up' -and $_.Name -ne 'Loopback' } |
            Select-Object -First 1
    }
    return $up
}

function Get-CurrentSsid {
    $lines = netsh wlan show interfaces
    foreach ($line in $lines) {
        if ($line -match '^\s*SSID\s*:\s*(.+)$') {
            return $Matches[1].Trim()
        }
    }
    return ''
}

function Get-AdapterIpv4 {
    param([string]$Alias)
    $ip = Get-NetIPAddress -InterfaceAlias $Alias -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.PrefixOrigin -ne 'WellKnown' } |
        Select-Object -First 1
    return $ip
}

function Set-Dhcp {
    param([string]$Alias)
    $ip = Get-AdapterIpv4 -Alias $Alias
    if ($ip -and $ip.PrefixOrigin -eq 'Manual') {
        netsh interface ip set address name="$Alias" source=dhcp | Out-Null
        netsh interface ip set dns name="$Alias" source=dhcp | Out-Null
        Write-Output "reverted to DHCP on $Alias (SSID is not $Ssid)"
    }
}

function Set-Static {
    param([string]$Alias)
    $ip = Get-AdapterIpv4 -Alias $Alias
    if ($ip -and $ip.PrefixOrigin -eq 'Manual' -and $ip.IPAddress -eq $Address) {
        return
    }
    $prefix = [int]$PrefixLength
    $maskInt = if ($prefix -ge 32) { [uint32]::MaxValue } else { [uint32]::MaxValue -shl (32 - $prefix) }
    $maskStr = '{0}.{1}.{2}.{3}' -f (($maskInt -shr 24) -band 255), (($maskInt -shr 16) -band 255),
        (($maskInt -shr 8) -band 255), ($maskInt -band 255)
    netsh interface ip set address name="$Alias" source=static address=$Address mask=$maskStr gateway=$Gateway | Out-Null
    netsh interface ip set dns name="$Alias" source=static address=$Dns | Out-Null
    Write-Output "static $Address/$PrefixLength gw $Gateway on $Alias (SSID $Ssid)"
}

$principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Error 'Run this script from an elevated PowerShell (netsh needs admin).'
}

do {
    $adapter = Get-WifiAdapter -Alias $InterfaceAlias
    if (-not $adapter) {
        if (-not $Watch) { Write-Output 'no active Wi-Fi adapter'; break }
        Start-Sleep -Seconds $IntervalSeconds
        continue
    }
    $current = Get-CurrentSsid
    if ($current -eq $Ssid) {
        Set-Static -Alias $adapter.Name
    } else {
        Set-Dhcp -Alias $adapter.Name
    }
    if (-not $Watch) { break }
    Start-Sleep -Seconds $IntervalSeconds
} while ($true)
