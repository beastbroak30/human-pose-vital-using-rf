param(
    [string]$Port = "COM11",
    [int]$Baud = 1382400,
    [int]$Seconds = 15,
    # Default output: <repo>\fixtures\com11_capture.bin (repo = two levels up).
    [string]$Out = (Join-Path (Split-Path -Parent (Split-Path -Parent $PSScriptRoot)) "fixtures\com11_capture.bin")
)

$sp = New-Object System.IO.Ports.SerialPort $Port, $Baud, 'None', 8, 'One'
$sp.ReadTimeout = 500
try {
    $sp.Open()
} catch {
    Write-Output "OPEN_FAILED: $($_.Exception.Message)"
    exit 1
}

$sw = [System.Diagnostics.Stopwatch]::StartNew()
$ms = New-Object System.IO.MemoryStream
$buf = New-Object byte[] 4096
$lastReport = 0

while ($sw.Elapsed.TotalSeconds -lt $Seconds) {
    try {
        $n = $sp.Read($buf, 0, $buf.Length)
        if ($n -gt 0) { $ms.Write($buf, 0, $n) }
    } catch {
        # timeout, keep going
    }
    if (($sw.Elapsed.TotalSeconds - $lastReport) -ge 3) {
        $lastReport = [int]$sw.Elapsed.TotalSeconds
        Write-Output ("t={0,3}s bytes={1}" -f $lastReport, $ms.Length)
    }
}
$sp.Close()

$bytes = $ms.ToArray()
[System.IO.File]::WriteAllBytes($Out, $bytes)
Write-Output "SAVED $($bytes.Length) bytes to $Out"
if ($bytes.Length -ge 32) {
    $hex = ($bytes[0..31] | ForEach-Object { $_.ToString("X2") }) -join ' '
    Write-Output "FIRST32: $hex"
}
