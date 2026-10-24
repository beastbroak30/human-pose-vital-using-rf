#!/usr/bin/env python3
"""
ld6002_view.py - live HLK-LD6002 vitals viewer (TinyFrame decoder)

Decoded protocol (verified against the unit in this workspace, 115200 8N1):
  frame: SOF 0x01 | ID u16 BE | LEN u16 BE | TYPE u16 BE | HCK | payload | PCK
         HCK = ~XOR(header 7 bytes), PCK = ~XOR(payload)

  TYPE 0x0A38  u8   status: 0=no person, 1=person, 2=measuring
  TYPE 0x0A18  u16  state (BE)            01 00 = person detected
  TYPE 0x0F09  u16  quality / validity    01 00 = valid
  TYPE 0x0A16  u8+  flag(4B) + f32 BE distance (cm)
  TYPE 0x0A15  f32 LE  HEART RATE  [bpm]
  TYPE 0x0A14  f32 LE  BREATH RATE [rpm]
  TYPE 0x0A17  2 x f32 LE  phase pair
  TYPE 0x0A04  u32 + 2 x f32 LE  phase pair + u32
  TYPE 0x0100  ASCII module text ("heart rate = ...", "breath rate = ...")

usage:  python ld6002_view.py [COM11] [115200]
"""
import sys
import time
import struct
import collections

import serial

PORT = sys.argv[1] if len(sys.argv) > 1 else "COM11"
BAUD = int(sys.argv[2]) if len(sys.argv) > 2 else 115200

SOF = 0x01

st = {
    "status": 0,
    "state": 0,
    "quality": 0,
    "dist": 0.0,
    "hr": 0.0,
    "br": 0.0,
    "frames": 0,
    "bad": 0,
    "last_frame_ts": 0.0,
}
recent_text = collections.deque(maxlen=3)

buf = bytearray()


def parse(buf):
    """Return (consumed, frames). Keeps partial tail for next read."""
    out = []
    i = 0
    n = len(buf)
    while i + 9 <= n:
        if buf[i] != SOF:
            i += 1
            continue
        fid, ln, ty = struct.unpack_from(">HHH", buf, i + 1)
        if ln > 512:
            i += 1
            continue
        if i + 9 + ln > n:
            break  # need more data
        hdr = buf[i:i + 7]
        hck = 0
        for b in hdr:
            hck ^= b
        if (~hck & 0xFF) != buf[i + 7]:
            i += 1
            st["bad"] += 1
            continue
        payload = bytes(buf[i + 8:i + 8 + ln])
        pck = buf[i + 8 + ln]
        xp = 0
        for b in payload:
            xp ^= b
        if (~xp & 0xFF) != pck:
            i += 1
            st["bad"] += 1
            continue
        out.append((fid, ty, payload))
        i += 9 + ln
    return i, out


def handle(fid, ty, pl):
    st["frames"] += 1
    st["last_frame_ts"] = time.monotonic()
    if ty == 0x0A38 and len(pl) >= 1:
        st["status"] = pl[0]
    elif ty == 0x0A18 and len(pl) >= 2:
        st["state"] = struct.unpack(">H", pl[:2])[0]
    elif ty == 0x0F09 and len(pl) >= 2:
        st["quality"] = struct.unpack(">H", pl[:2])[0]
    elif ty == 0x0A16 and len(pl) >= 8:
        st["dist"] = struct.unpack("<f", pl[4:8])[0]  # LE float, cm
    elif ty == 0x0A15 and len(pl) >= 4:
        st["hr"] = struct.unpack("<f", pl[:4])[0]
    elif ty == 0x0A14 and len(pl) >= 4:
        st["br"] = struct.unpack("<f", pl[:4])[0]
    elif ty == 0x0100:
        try:
            recent_text.append(pl.decode("ascii", "replace").strip())
        except Exception:
            pass


def status_name():
    return {0: "empty", 1: "person", 2: "MEASURING"}.get(st["status"], f"?{st['status']}")


def main():
    print(f"Opening {PORT} @ {BAUD} ...")
    try:
        ser = serial.Serial(PORT, BAUD, timeout=0.2)
    except Exception as e:
        print(f"ERROR opening port: {e}")
        print("Close RadarGui / any other terminal that holds the port.")
        return 1

    print("Connected. Ctrl+C to stop.\n")
    print("  time | status    | dist cm | HEART bpm | BREATH rpm | frames  bad | module text")
    print("  -----+-----------+---------+-----------+------------+-------------+-------------")

    last_print = 0.0
    t0 = time.monotonic()
    try:
        while True:
            chunk = ser.read(4096)
            if chunk:
                buf.extend(chunk)
                consumed, frames = parse(buf)
                if consumed:
                    del buf[:consumed]
                for fid, ty, pl in frames:
                    handle(fid, ty, pl)
            now = time.monotonic()
            if now - last_print >= 0.5:
                last_print = now
                txt = recent_text[-1] if recent_text else ""
                print(
                    f"  {now - t0:5.1f} | {status_name():9s} | {st['dist']:7.1f} | "
                    f"{st['hr']:9.1f} | {st['br']:10.1f} | {st['frames']:6d} {st['bad']:4d} | {txt}"
                )
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        ser.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
