# probe_port.ps1 - raw validation of C3-bridge -> LD2450 chain
# Opens the bridge COM port at 256000 8N1, collects bytes, and decodes
# LD2450 data frames (AA FF 03 00 | 24 target bytes | 55 CC) @ ~10 fps.

$ErrorActionPreference = 'Stop'

# --- find the bridge COM port -------------------------------------------------
$ports = Get-CimInstance Win32_PnPEntity | Where-Object { $_.Name -match '\(COM\d+\)' } |
         ForEach-Object { $_.Name }
Write-Output ("COM devices: " + ($ports -join ' | '))
$c3 = $ports | Where-Object { $_ -match 'USB Serial Device' -or $_ -match 'JTAG' }
if (-not $c3) { Write-Output 'BRIDGE NOT FOUND - is the C3 plugged in (run mode, no BOOT held)?'; exit 1 }
$com = [regex]::Match($c3, 'COM\d+').Value
Write-Output "Using port: $com"

# --- open, settle through the native-USB reset-on-open, collect 5 s ------------
$sp = New-Object System.IO.Ports.SerialPort($com, 256000, [System.IO.Ports.Parity]::None, 8, [System.IO.Ports.StopBits]::One)
$sp.ReadBufferSize = 65536
try   { $sp.Open() } catch { Write-Output ("OPEN FAILED: " + $_.Exception.Message); exit 1 }
Write-Output 'Port open - settling 2 s through reset-on-open...'
Start-Sleep -Milliseconds 2000

$buf = New-Object System.Collections.Generic.List[byte]
$sw = [System.Diagnostics.Stopwatch]::StartNew()
while ($sw.Elapsed.TotalSeconds -lt 5) {
    $n = $sp.BytesToRead
    if ($n -gt 0) {
        $b = New-Object byte[] $n
        [void]$sp.Read($b, 0, $n)
        $buf.AddRange($b)
    } else { Start-Sleep -Milliseconds 40 }
}
$sp.Close()

$barr = $buf.ToArray()
Write-Output ("Collected bytes: " + $barr.Length)

# --- frame extraction & decode --------------------------------------------------
function Decode-C([byte[]]$b, [int]$o) {
    $x = $b[$o] -bor ($b[$o+1] -shl 8)
    $y = $b[$o+2] -bor ($b[$o+3] -shl 8)
    $s = $b[$o+4] -bor ($b[$o+5] -shl 8)
    $r = $b[$o+6] -bor ($b[$o+7] -shl 8)
    $fx = if (($x -band 0x8000) -ne 0) {  $x -band 0x7FFF } else { -($x -band 0x7FFF) }   # mm
    $fy = if (($y -band 0x8000) -ne 0) {  $y -band 0x7FFF } else { -($y -band 0x7FFF) }   # mm
    $fs = if (($s -band 0x8000) -ne 0) {  $s -band 0x7FFF } else { -($s -band 0x7FFF) }   # cm/s
    return @($fx, $fy, $fs, $r)
}

$frames = 0; $shown = 0; $hexdump = @()
for ($i = 0; $i -le $barr.Length - 32; $i++) {
    if ($barr[$i] -eq 0xAA -and $barr[$i+1] -eq 0xFF -and $barr[$i+2] -eq 0x03 -and $barr[$i+3] -eq 0x00 -and
        $barr[$i+28] -eq 0x55 -and $barr[$i+29] -eq 0xCC) {
        $frames++
        if ($shown -lt 3) {
            $hex = ($barr[$i..($i+31)] | ForEach-Object { $_.ToString('X2') }) -join ' '
            $hexdump += $hex
            $t1 = Decode-C $barr ($i+4);  $t2 = Decode-C $barr ($i+12); $t3 = Decode-C $barr ($i+20)
            $d1 = if ($t1[2] -ne 0 -or $t1[3] -ne 0) { [math]::Round([math]::Sqrt($t1[0]*$t1[0]+$t1[1]*$t1[1])/10,1) } else { $null }
            $d2 = if ($t2[2] -ne 0 -or $t2[3] -ne 0) { [math]::Round([math]::Sqrt($t2[0]*$t2[0]+$t2[1]*$t2[1])/10,1) } else { $null }
            $d3 = if ($t3[2] -ne 0 -or $t3[3] -ne 0) { [math]::Round([math]::Sqrt($t3[0]*$t3[0]+$t3[1]*$t3[1])/10,1) } else { $null }
            Write-Output ("FRAME: T1 x={0}mm y={1}mm v={2}cm/s res={3}mm d={4}cm | T2 d={5} | T3 d={6}" -f $t1[0],$t1[1],$t1[2],$t1[3],$d1,$d2,$d3)
            Write-Output ("  hex: " + $hex)
            $shown++
        }
        $i += 31
    }
}

$expected = 50  # 10 fps * 5 s
Write-Output ("Valid LD2450 data frames decoded: $frames (expect ~$expected in 5 s)")
if ($frames -ge 30) { Write-Output 'RESULT: BRIDGE + LD2450 WORKING. Vendor tool will find it.' }
elseif ($frames -eq 0) { Write-Output 'RESULT: NO FRAMES - check TX->GPIO1 wiring, radar 5V/GND, or radar power.' }
else { Write-Output 'RESULT: FRAMES PRESENT BUT UNSTABLE - partial frames / wiring noise.' }
