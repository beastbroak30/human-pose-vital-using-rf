"""mmwave_probe.py -- synthetic RuView packet injector for ingestion testing.

Sends well-formed 0xC5110002 / 0xC5110003 / 0xC5110004 UDP datagrams, built to
the UPSTREAM byte layout (not our firmware's semantic overloading), so the
RuView sensing-server can be proven to ingest them before any firmware work.

Upstream layout authority (local clone of ruvnet/RuView @ 3686bc7):
  - vitals  32 B: v2/crates/wifi-densepose-sensing-server/src/main.rs:3404
                  (parse_esp32_vitals) and
                  firmware/esp32-csi-node/main/edge_processing.h:212-227
  - fused   48 B: main.rs:3565 (parse_edge_fused_vitals) and
                  edge_processing.h:246-270
  - features 48 B: edge_processing.h:232-241 (ADR-069 8-dim NORMALIZED vector,
                  1 Hz cadence per ADR-069 line 167). NOTE: the upstream server
                  has NO parser for 0xC5110003 (verified: no handler between
                  main.rs:12471 and 13251) -- it is silently dropped. This
                  script still emits it so the drop is observable.

All fields little-endian. Scales: breathing = BPM*100 (u16), heart = BPM*10000
(u32), motion_energy/presence_score = f32 0..1, n_persons <= 4 and must be 0
when the presence flag is clear (server sanitize at main.rs:3396).

Usage:
  python mmwave_probe.py --host 127.0.0.1 --port 5005 --rate 10 --duration 30
  python mmwave_probe.py --dry-run          # print hex, send nothing
  python mmwave_probe.py --scenario walk    # scripted presence/motion story

Stdlib only (struct, socket, argparse, time).
"""

from __future__ import annotations

import argparse
import math
import socket
import struct
import sys
import time
from typing import Iterator

MAGIC_VITALS = 0xC5110002
MAGIC_FEATURE = 0xC5110003
MAGIC_FUSED = 0xC5110004

FLAG_PRESENCE = 0x01
FLAG_FALL = 0x02
FLAG_MOTION = 0x04
FLAG_MMWAVE = 0x08

# mmwave_type_t: upstream enum has 1=MR60BHA2, 2=LD2410 (mmwave_sensor.h:23-24).
# There is no LD2450 member; 2 is the documented deviation our firmware uses.
MMWAVE_TYPE_LD2410 = 2

NODE_ID = 7  # arbitrary; must not collide with real CSI nodes (1..3 planned)


def build_vitals(
    node: int,
    presence: bool,
    motion: bool,
    breath_bpm: float,
    heart_bpm: float,
    n_persons: int,
    motion_energy: float,
    presence_score: float,
    ts_ms: int,
) -> bytes:
    """32-byte edge_vitals_pkt_t, upstream layout (edge_processing.h:212)."""
    flags = (FLAG_PRESENCE if presence else 0) | (FLAG_MOTION if motion else 0)
    # Server gate (main.rs:3396): count must be 0 when presence is clear,
    # and never above 4.
    n = n_persons if presence else 0
    assert 0 <= n <= 4, "n_persons must be 0..4 (EDGE_MAX_PERSONS)"
    return struct.pack(
        "<IBBHIbB2xffII",
        MAGIC_VITALS,
        node,
        flags,
        int(round(breath_bpm * 100)),   # u16 BPM*100
        int(round(heart_bpm * 10000)),  # u32 BPM*10000
        -50,                            # i8 RSSI (plausible: <= -10 dBm)
        n,
        # 2x = reserved[2] padding, consumes no argument
        motion_energy,                  # f32 phase-variance motion metric
        presence_score,                 # f32 0..1
        ts_ms & 0xFFFFFFFF,
        0,                              # reserved2
    )


def build_fused(
    node: int,
    presence: bool,
    motion: bool,
    n_persons: int,
    motion_energy: float,
    presence_score: float,
    ts_ms: int,
    mm_distance_cm: float,
    mm_targets: int,
    mm_confidence: int,
) -> bytes:
    """48-byte edge_fused_vitals_pkt_t, upstream layout (edge_processing.h:246)."""
    flags = (FLAG_PRESENCE if presence else 0) | (FLAG_MOTION if motion else 0) | FLAG_MMWAVE
    n = n_persons if presence else 0
    assert 0 <= n <= 4
    return struct.pack(
        "<IBBHIbBBBffIfffBBHI",
        MAGIC_FUSED,
        node,
        flags,
        0,                              # fused breathing BPM*100 (no CSI here)
        0,                              # fused heart BPM*10000
        -50,                            # i8 RSSI
        n,
        MMWAVE_TYPE_LD2410,             # u8 mmwave_type (documented deviation)
        90 if presence else 0,          # u8 fusion_confidence 0..100
        motion_energy,
        presence_score,
        ts_ms & 0xFFFFFFFF,
        0.0,                            # f32 mmwave_hr_bpm (LD2450 cannot)
        0.0,                            # f32 mmwave_br_bpm (LD2450 cannot)
        mm_distance_cm,                 # f32 nearest target distance, cm
        mm_targets,                     # u8 target count
        mm_confidence,                  # u8 mmwave signal quality 0..100
        0,                              # u16 reserved3
        0,                              # u32 reserved4
    )


def build_features(
    node: int,
    seq: int,
    ts_us: int,
    features: tuple[float, ...],
) -> bytes:
    """48-byte edge_feature_pkt_t, upstream layout (edge_processing.h:232).

    ADR-069 semantics: features[0..7] is an 8-dim NORMALIZED feature vector
    (each dim 0..1), emitted at 1 Hz -- NOT target coordinates. The dims are:
      0 presence_score/10, 1 motion_energy/10, 2 breathing band, 3 heart band,
      4 variance, 5 spectral, 6 RSSI-normalized, 7 spare.
    (ADR-069 table lines 139-167; dim 6 = (rssi+100)/100 clamped.)
    """
    assert len(features) == 8
    return struct.pack(
        "<IBBHq8f",
        MAGIC_FEATURE,
        node,
        0,            # u8 reserved
        seq & 0xFFFF,  # u16 seq
        ts_us,        # i64 timestamp_us
        *features,
    )


def adr069_features(presence: bool, motion: bool, breath_bpm: float, heart_bpm: float,
                    motion_energy: float, presence_score: float, rssi: int,
                    n_persons: int = 1, fall: bool = False) -> tuple[float, ...]:
    """One normalized ADR-069 8-dim vector.

    Dimension semantics are the authoritative ones from the upstream user
    guide (docs/user-guide.md, "Feature vector dimensions"):
      0 presence_score / 10      4 phase variance (Welford, top-K)
      1 motion_energy / 10       5 person count / 4
      2 breathing_bpm / 30       6 fall detected (0/1)
      3 heartrate_bpm / 120      7 (rssi + 100) / 100
    """
    return (
        min(presence_score / 10.0, 1.0),
        min(motion_energy / 10.0, 1.0),
        min(breath_bpm / 30.0, 1.0),
        min(heart_bpm / 120.0, 1.0),
        min(motion_energy, 1.0),
        min(n_persons / 4.0, 1.0),
        1.0 if fall else 0.0,
        min((rssi + 100) / 100.0, 1.0),
    )


def scenario_walk(t: float) -> dict:
    """Scripted story: person walks in, lingers, walks out. 30 s period."""
    phase = t % 30.0
    if phase < 5.0:                       # approaching
        d = 300.0 - phase * 40.0          # 300 -> 100 cm
        return dict(presence=True, motion=True, n=1, d=d, targets=1,
                    me=0.6, ps=0.8, br=0.0, hr=0.0)
    if phase < 20.0:                      # seated still
        d = 100.0 + 3.0 * math.sin(t * 2.0)
        return dict(presence=True, motion=False, n=1, d=d, targets=1,
                    me=0.05, ps=0.9, br=14.0, hr=72.0)
    # leaving
    d = 100.0 + (phase - 20.0) * 40.0
    return dict(presence=d < 250.0, motion=True, n=1 if d < 250.0 else 0,
                d=d, targets=1 if d < 250.0 else 0,
                me=0.5, ps=0.6, br=0.0, hr=0.0)


def datagrams(t: float, seq: int, scenario) -> list[bytes]:
    """The three packets for one tick, upstream layout, clearly commented."""
    s = scenario(t)
    ts_ms = int(t * 1000) & 0xFFFFFFFF
    vitals = build_vitals(
        NODE_ID, s["presence"], s["motion"], s["br"], s["hr"], s["n"],
        s["me"], s["ps"], ts_ms,
    )
    fused = build_fused(
        NODE_ID, s["presence"], s["motion"], s["n"], s["me"], s["ps"],
        ts_ms, s["d"], s["targets"], 85 if s["presence"] else 0,
    )
    feats = build_features(
        NODE_ID, seq, int(t * 1_000_000),
        adr069_features(s["presence"], s["motion"], s["br"], s["hr"],
                        s["me"], s["ps"], -50, s["n"]),
    )
    return [vitals, fused, feats]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1", help="server host (default 127.0.0.1)")
    ap.add_argument("--port", type=int, default=5005, help="server UDP port (default 5005)")
    ap.add_argument("--rate", type=float, default=10.0, help="packet-group rate per second")
    ap.add_argument("--duration", type=float, default=30.0, help="seconds to run")
    ap.add_argument("--scenario", choices=["walk", "static"], default="walk")
    ap.add_argument("--dry-run", action="store_true", help="print hex dumps, send nothing")
    args = ap.parse_args()

    scenario = scenario_walk if args.scenario == "walk" else (
        lambda t: dict(presence=True, motion=False, n=1, d=120.0, targets=1,
                       me=0.05, ps=0.9, br=15.0, hr=70.0)
    )

    if args.dry_run:
        for i, pkt in enumerate(datagrams(1.0, 1, scenario)):
            print(f"packet {i}: {len(pkt)} bytes\n  {pkt.hex(' ')}")
        return 0

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    interval = 1.0 / max(args.rate, 0.1)
    t0 = time.monotonic()
    seq = 0
    sent = 0
    print(f"sending to {args.host}:{args.port} at {args.rate} groups/s for {args.duration}s "
          f"(node_id={NODE_ID}, scenario={args.scenario})")
    try:
        while time.monotonic() - t0 < args.duration:
            t = time.monotonic() - t0
            seq += 1
            for pkt in datagrams(t, seq, scenario):
                sock.sendto(pkt, (args.host, args.port))
                sent += 1
            time.sleep(interval)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
    print(f"done: {sent} datagrams ({sent // 3} groups) in {args.duration:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
