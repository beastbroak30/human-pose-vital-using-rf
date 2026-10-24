"""Read an ESP32-C3 RuView node on USB CDC and decode its RuView packets.

Packet types (upstream RuView, little-endian):
  0xC5110002  32 B  edge_vitals_pkt_t        (ADR-039)
  0xC5110003  48 B  edge_feature_pkt_t       (ADR-069)
  0xC5110004  48 B  edge_fused_vitals_pkt_t  (ADR-063, mmWave fields)

Also prints '#'-prefixed text lines from the firmware's command channel.

    python tools/ld2450/rv_stream_probe.py --port COM9 --seconds 10
"""

from __future__ import annotations

import argparse
import struct
import sys
import time
from collections import Counter

import serial

MAGIC_VITALS = 0xC5110002
MAGIC_FEATURE = 0xC5110003
MAGIC_FUSED = 0xC5110004

LEN = {MAGIC_VITALS: 32, MAGIC_FEATURE: 48, MAGIC_FUSED: 48}

FLAG_PRESENCE = 0x01
FLAG_FALL = 0x02
FLAG_MOTION = 0x04
FLAG_MMWAVE = 0x08

MMWAVE_TYPES = {0: "NONE", 1: "MR60BHA2", 2: "LD2410", 99: "MOCK"}


def decode_vitals(b: bytes) -> dict:
    magic, node, flags, breath, hr, rssi, n, motion, presence, ts, _r = struct.unpack(
        "<IBBHIbBxxffII", b
    )
    return {
        "node": node,
        "flags": flags,
        "breath": breath / 100.0,
        "hr": hr / 10000.0,
        "rssi": rssi,
        "n": n,
        "motion": motion,
        "presence": presence,
        "ts": ts,
    }


def decode_fused(b: bytes) -> dict:
    (
        magic,
        node,
        flags,
        breath,
        hr,
        rssi,
        n,
        mtype,
        fconf,
        motion,
        presence,
        ts,
        mhr,
        mbr,
        mdist,
        mtargets,
        mconf,
        _r3,
        _r4,
    ) = struct.unpack("<IBBHIbBBBffIfffBBHI", b)
    return {
        "node": node,
        "flags": flags,
        "n": n,
        "mmwave_type": MMWAVE_TYPES.get(mtype, f"?{mtype}"),
        "conf": fconf,
        "motion": motion,
        "presence": presence,
        "ts": ts,
        "mdist_cm": mdist,
        "mtargets": mtargets,
        "mconf": mconf,
    }


def decode_features(b: bytes) -> dict:
    magic, node, _r, seq, ts_us = struct.unpack("<IBB H q", b[:16])
    feats = struct.unpack("<8f", b[16:48])
    return {
        "node": node,
        "seq": seq,
        "ts_us": ts_us,
        "feats": feats,
        "n": int(feats[6]),
        "speed": feats[7],
        "targets": [(feats[0], feats[1]), (feats[2], feats[3]), (feats[4], feats[5])],
    }


DECODERS = {
    MAGIC_VITALS: decode_vitals,
    MAGIC_FEATURE: decode_features,
    MAGIC_FUSED: decode_fused,
}


def run(port: str, seconds: float, baud: int) -> int:
    buf = bytearray()
    counts: Counter[int] = Counter()
    last: dict[int, dict] = {}
    text = bytearray()
    started = time.monotonic()
    last_report = started

    with serial.Serial(port, baud, timeout=0.1) as ser:
        ser.reset_input_buffer()
        while time.monotonic() - started < seconds:
            buf += ser.read(4096)

            progressed = True
            while progressed and len(buf) >= 4:
                progressed = False
                if buf[0:1] == b"#":
                    end = buf.find(b"\n")
                    if end < 0:
                        break
                    print(f"[fw] {bytes(buf[1:end]).decode('utf-8', 'replace')}")
                    del buf[: end + 1]
                    progressed = True
                    continue

                magic = int.from_bytes(buf[0:4], "little")
                size = LEN.get(magic)
                if size is None:
                    del buf[0]
                    progressed = True
                    continue
                if len(buf) < size:
                    break
                pkt = bytes(buf[:size])
                del buf[:size]
                progressed = True
                if struct.unpack("<I", pkt[:4])[0] != magic:
                    continue
                counts[magic] += 1
                last[magic] = DECODERS[magic](pkt)

            now = time.monotonic()
            if now - last_report >= 2.0:
                last_report = now
                v = last.get(MAGIC_FUSED)
                f = last.get(MAGIC_FEATURE)
                fps = counts[MAGIC_FEATURE] / max(1e-9, now - started)
                print(
                    f"t={now - started:5.1f}s feat={counts[MAGIC_FEATURE]:4d} "
                    f"vitals={counts[MAGIC_VITALS]:3d} fused={counts[MAGIC_FUSED]:3d} "
                    f"feat_fps={fps:4.1f}  {v}  {f}"
                )

    print("\n--- totals ---")
    for magic, n in sorted(counts.items()):
        print(f"0x{magic:08X}: {n}")
    if not counts:
        print("no packets received")
        return 1
    if counts[MAGIC_FEATURE] == 0:
        print("features missing")
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", default="COM9")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--seconds", type=float, default=10.0)
    a = ap.parse_args()
    try:
        return run(a.port, a.seconds, a.baud)
    except serial.SerialException as exc:
        print(f"serial error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
