"""Dump N seconds of a serial port (useful to read a node's boot log).

    python tools/serial_tail.py --port COM6 --baud 115200 --seconds 8
    python tools/serial_tail.py --port COM6 --baud 115200 --seconds 8 --reset

`--reset` pulses the ESP32 auto-reset lines (DTR/RTS) so the boot log is
replayed. Without it the tool only prints what the board emits from now on —
an already-booted node is silent unless it logs actively.

Exit codes: 0 = bytes were dumped; 3 = the port opened but the board emitted
zero bytes in the window (a silent, already-booted node is not an error).
"""

from __future__ import annotations

import argparse
import sys
import time

import serial


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=8.0)
    ap.add_argument("--reset", action="store_true", help="pulse DTR/RTS to reboot the board")
    args = ap.parse_args()

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    try:
        ser = serial.Serial(args.port, args.baud, timeout=0.2)
    except serial.SerialException as exc:
        print(f"cannot open {args.port}: {exc}")
        return 2

    total = 0
    with ser:
        if args.reset:
            ser.dtr = False
            ser.rts = True
            time.sleep(0.15)
            ser.rts = False
            ser.dtr = False
            print(f"-- reset pulsed, listening on {args.port} @ {args.baud} --")
        else:
            print(f"-- listening on {args.port} @ {args.baud} (no reset) --")
        deadline = time.time() + args.seconds
        while time.time() < deadline:
            data = ser.read(4096)
            if data:
                total += len(data)
                sys.stdout.write(data.decode("utf-8", "replace"))
                sys.stdout.flush()
    print(f"\n-- {total} bytes --")
    return 0 if total else 3


if __name__ == "__main__":
    raise SystemExit(main())

