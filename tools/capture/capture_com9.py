import pathlib
import sys
import time

from serial.tools import list_ports

ports = [p for p in list_ports.comports() if p.vid == 0x303A]
if not ports:
    print("no 303A port found")
    sys.exit(2)
port = ports[0]
print(f"capturing from {port.device} ({port.description})")

import serial  # noqa: E402

# <repo>/fixtures/ruview_ld2450_live_20s.bin — repo = two levels up from this file.
out = pathlib.Path(__file__).resolve().parents[2] / "fixtures" / "ruview_ld2450_live_20s.bin"
ser = serial.Serial(port.device, 115200, timeout=0.2)
start = time.monotonic()
chunks = 0
total = 0
with out.open("wb") as fh:
    while time.monotonic() - start < 20.0:
        data = ser.read(4096)
        if data:
            fh.write(data)
            chunks += 1
            total += len(data)
ser.close()
dur = time.monotonic() - start
print(f"{total} bytes in {chunks} reads over {dur:.1f} s -> {total/dur:.0f} B/s")
print(out)
