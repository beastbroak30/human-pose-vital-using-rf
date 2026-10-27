"""Host-side bridge: sensor streams -> RuView sensing-server UDP packets.

The sensors stay where they are:

* ``ld2450`` reads the RuView packets our ESP32-C3 node already emits over USB
  CDC and forwards them as-is, except for the two fields upstream rejects
  (see ``docs/ruview-integration.md``): ``motion_energy`` must be a 0..1 phase
  metric, not cm/s, and an RSSI of 0 fails the ``<= -10 dBm`` plausibility gate.
* ``ld6002`` reads the HLK-LD6002 TinyFrame stream and synthesises an ADR-063
  fused-vitals packet (``0xC5110004``) with heart, breath and distance, which
  is the only upstream packet that can carry them.

Nothing here talks to the GUI or to Qt. Stdlib + pyserial only.
"""

from __future__ import annotations

import argparse
import socket
import struct
import sys
import time
from dataclasses import dataclass, field
from typing import Final, Iterable, Iterator

from . import protocol
from .ruview_proto import (
    FLAG_MMWAVE,
    FLAG_MOTION,
    FLAG_PRESENCE,
    MAGIC_FEATURE,
    MAGIC_FUSED,
    MAGIC_VITALS,
    FusedPacket,
    VitalsPacket,
    decode_packet,
)

__all__ = [
    "BRIDGE_NODE_LD2450",
    "BRIDGE_NODE_LD6002",
    "MMWAVE_TYPE_MR60BHA2",
    "MMWAVE_TYPE_LD2450",
    "MMWAVE_TYPE_LD6002",
    "LD6002State",
    "BridgeStats",
    "normalize_motion",
    "plausible_rssi",
    "build_vitals",
    "build_fused",
    "rewrite_vitals",
    "rewrite_fused",
    "ld6002_to_fused",
    "forward_packet",
    "stream_packets",
    "main",
]

#: Node ids reserved for the host bridges (CSI nodes use 1..3, the C3 node 7).
BRIDGE_NODE_LD2450: Final[int] = 8
BRIDGE_NODE_LD6002: Final[int] = 9

#: ``mmwave_type_t`` values. Upstream defines 0/1/2/99; 3/4 are the Hi-Link
#: modules this bench uses (mirrored in ``mmwave_sensor.h`` and the server's
#: ``mmwave_type_name``).
MMWAVE_TYPE_MR60BHA2: Final[int] = 1
MMWAVE_TYPE_LD2450: Final[int] = 3
MMWAVE_TYPE_LD6002: Final[int] = 4

#: Upstream drops any RSSI above this (``main.rs`` MAX_PLAUSIBLE_RSSI_DBM).
MAX_PLAUSIBLE_RSSI: Final[int] = -10
FALLBACK_RSSI: Final[int] = -100

#: mean |speed| (cm/s) that counts as "full motion" for the 0..1 metric.
MOTION_SPEED_FULL_CMS: Final[float] = 100.0

_LD6002_STATUS_MEASURING: Final[int] = 2
_LD6002_STATUS_PERSON: Final[int] = 1


def normalize_motion(mean_speed_cms: float) -> float:
    """Map a radial speed to upstream's dimensionless motion energy."""
    speed = abs(float(mean_speed_cms))
    return max(0.0, min(speed / MOTION_SPEED_FULL_CMS, 1.0))


def plausible_rssi(rssi: int) -> int:
    """Upstream ignores RSSI values above -10 dBm; substitute a weak one."""
    value = int(rssi)
    return value if value <= MAX_PLAUSIBLE_RSSI else FALLBACK_RSSI


def build_vitals(
    node: int,
    flags: int,
    breath_bpm: float = 0.0,
    heart_bpm: float = 0.0,
    rssi: int = FALLBACK_RSSI,
    n_persons: int = 0,
    motion_energy: float = 0.0,
    presence_score: float = 0.0,
    ts_ms: int = 0,
) -> bytes:
    """Serialise ``edge_vitals_pkt_t`` (32 B) with upstream-correct fields."""
    return struct.pack(
        "<IBBHIbB2xffII",
        MAGIC_VITALS,
        node & 0xFF,
        flags & 0xFF,
        max(0, min(int(round(breath_bpm * 100.0)), 0xFFFF)),
        max(0, min(int(round(heart_bpm * 10000.0)), 0xFFFFFFFF)),
        plausible_rssi(rssi),
        max(0, min(int(n_persons), 0xFF)),
        max(0.0, min(float(motion_energy), 1.0)),
        max(0.0, min(float(presence_score), 1.0)),
        int(ts_ms) & 0xFFFFFFFF,
        0,
    )


def build_fused(
    node: int,
    flags: int,
    breath_bpm: float = 0.0,
    heart_bpm: float = 0.0,
    rssi: int = FALLBACK_RSSI,
    n_persons: int = 0,
    mmwave_type: int = MMWAVE_TYPE_LD6002,
    fusion_confidence: int = 0,
    motion_energy: float = 0.0,
    presence_score: float = 0.0,
    ts_ms: int = 0,
    mmwave_hr_bpm: float = 0.0,
    mmwave_br_bpm: float = 0.0,
    distance_cm: float = 0.0,
    mmwave_targets: int = 0,
    mmwave_confidence: int = 0,
) -> bytes:
    """Serialise ``edge_fused_vitals_pkt_t`` (48 B)."""
    return struct.pack(
        "<IBBHIbBBBffIfffBBHI",
        MAGIC_FUSED,
        node & 0xFF,
        flags & 0xFF,
        max(0, min(int(round(breath_bpm * 100.0)), 0xFFFF)),
        max(0, min(int(round(heart_bpm * 10000.0)), 0xFFFFFFFF)),
        plausible_rssi(rssi),
        max(0, min(int(n_persons), 0xFF)),
        mmwave_type & 0xFF,
        max(0, min(int(fusion_confidence), 100)),
        max(0.0, min(float(motion_energy), 1.0)),
        max(0.0, min(float(presence_score), 1.0)),
        int(ts_ms) & 0xFFFFFFFF,
        max(0.0, min(abs(float(mmwave_hr_bpm)), 300.0)),
        max(0.0, min(abs(float(mmwave_br_bpm)), 120.0)),
        max(0.0, min(abs(float(distance_cm)), 2000.0)),
        max(0, min(int(mmwave_targets), 0xFF)),
        max(0, min(int(mmwave_confidence), 100)),
        0,
        0,
    )


def rewrite_vitals(pkt: VitalsPacket) -> bytes:
    """Fix the two upstream-incompatible fields of a node vitals packet."""
    return build_vitals(
        node=pkt.node,
        flags=pkt.flags,
        breath_bpm=pkt.breath_bpm,
        heart_bpm=pkt.heart_bpm,
        rssi=pkt.rssi,
        n_persons=pkt.n_persons,
        motion_energy=pkt.motion_energy,
        presence_score=pkt.presence_score,
        ts_ms=pkt.ts_ms,
    )


def rewrite_fused(pkt: FusedPacket, mmwave_type: int | None = None) -> bytes:
    """Fix motion/RSSI (and optionally retype) a node fused packet."""
    return build_fused(
        node=pkt.node,
        flags=pkt.flags,
        n_persons=pkt.n_persons,
        mmwave_type=pkt.mmwave_type if mmwave_type is None else mmwave_type,
        fusion_confidence=pkt.fusion_confidence,
        motion_energy=pkt.motion_energy,
        presence_score=pkt.presence_score,
        ts_ms=pkt.ts_ms,
        mmwave_hr_bpm=pkt.mmwave_hr_bpm,
        mmwave_br_bpm=pkt.mmwave_br_bpm,
        distance_cm=pkt.distance_cm,
        mmwave_targets=pkt.mmwave_targets,
        mmwave_confidence=pkt.mmwave_confidence,
        rssi=0,
    )


@dataclass(slots=True)
class LD6002State:
    """Latest values seen on the LD6002 stream, in the sensor's own units."""

    heart_bpm: float = 0.0
    breath_bpm: float = 0.0
    distance_cm: float = 0.0
    status: int = 0
    quality: int = 0

    @property
    def measuring(self) -> bool:
        return self.status == _LD6002_STATUS_MEASURING and self.distance_cm > 0.0

    @property
    def present(self) -> bool:
        return self.status >= _LD6002_STATUS_PERSON and self.distance_cm > 0.0

    def feed(self, frame: protocol.Frame) -> bool:
        """Fold one decoded frame in; return True when it carried vitals."""
        if frame.type == 0x0A15:
            value = protocol.decode_heart_rate(frame)
            if value is not None:
                self.heart_bpm = value
                return True
        elif frame.type == 0x0A14:
            value = protocol.decode_breath_rate(frame)
            if value is not None:
                self.breath_bpm = value
                return True
        elif frame.type == 0x0A16:
            decoded = protocol.decode_distance(frame)
            if decoded is not None:
                self.distance_cm = decoded[1]
        elif frame.type == 0x0A38:
            value = protocol.decode_status(frame)
            if value is not None:
                self.status = value
        elif frame.type == 0x0F09:
            value = protocol.decode_quality(frame)
            if value is not None:
                self.quality = value
        return False

    def to_fused(self, node: int = BRIDGE_NODE_LD6002, ts_ms: int = 0) -> bytes:
        """Build the ADR-063 packet upstream can actually consume."""
        present = self.present
        flags = (FLAG_PRESENCE if present else 0) | (FLAG_MMWAVE if present else 0)
        if present and self.heart_bpm > 0:
            flags |= FLAG_MOTION
        return build_fused(
            node=node,
            flags=flags,
            heart_bpm=self.heart_bpm if self.measuring else 0.0,
            breath_bpm=self.breath_bpm if self.measuring else 0.0,
            n_persons=1 if self.measuring else 0,
            fusion_confidence=100 if self.measuring else 0,
            motion_energy=0.0,
            presence_score=1.0 if present else 0.0,
            ts_ms=ts_ms,
            mmwave_hr_bpm=self.heart_bpm if self.measuring else 0.0,
            mmwave_br_bpm=self.breath_bpm if self.measuring else 0.0,
            distance_cm=self.distance_cm if present else 0.0,
            mmwave_targets=1 if self.measuring else 0,
            mmwave_confidence=100 if self.measuring else 0,
        )


@dataclass(slots=True)
class BridgeStats:
    packets_in: int = 0
    packets_out: int = 0
    dropped: int = 0
    by_type: dict[int, int] = field(default_factory=dict)
    started: float = field(default_factory=time.monotonic)

    def note_in(self, magic: int) -> None:
        self.packets_in += 1
        self.by_type[magic] = self.by_type.get(magic, 0) + 1

    def summary(self) -> str:
        elapsed = max(time.monotonic() - self.started, 1e-6)
        parts = " ".join(
            f"{magic:08X}={count}" for magic, count in sorted(self.by_type.items())
        )
        return (
            f"in={self.packets_in} out={self.packets_out} dropped={self.dropped} "
            f"rate={self.packets_out / elapsed:.1f}/s {parts}".strip()
        )


def forward_packet(
    pkt: object,
    *,
    drop_features: bool = True,
    mmwave_type: int | None = None,
) -> bytes | None:
    """Return the bytes to send upstream for one decoded packet, or None."""
    if isinstance(pkt, VitalsPacket):
        return rewrite_vitals(pkt)
    if isinstance(pkt, FusedPacket):
        return rewrite_fused(pkt, mmwave_type)
    if getattr(pkt, "magic", None) == MAGIC_FEATURE:
        return None if drop_features else _feature_bytes(pkt)
    return None


def _feature_bytes(pkt: object) -> bytes:
    features = getattr(pkt, "features", ())
    head = struct.pack(
        "<IBBHq",
        MAGIC_FEATURE,
        int(getattr(pkt, "node", 0)) & 0xFF,
        0,
        int(getattr(pkt, "seq", 0)) & 0xFFFF,
        int(getattr(pkt, "timestamp_us", 0)) & 0x7FFFFFFFFFFFFFFF,
    )
    body = struct.pack("<8f", *[float(v) for v in features[:8]])
    return head + body


def stream_packets(
    chunks: Iterable[bytes],
    *,
    stats: BridgeStats | None = None,
) -> Iterator[object]:
    """Yield decoded RuView packets from raw serial/stream chunks."""
    from .ruview_proto import RuViewParser

    parser = RuViewParser()
    for chunk in chunks:
        for pkt in parser.feed(chunk):
            if stats is not None:
                stats.note_in(getattr(pkt, "magic", 0))
            yield pkt


def _serial_chunks(port: str, baud: int) -> Iterator[bytes]:
    import serial  # pyserial

    ser = serial.Serial(port, baud, timeout=0.2)
    try:
        while True:
            data = ser.read(4096)
            if data:
                yield data
    finally:
        ser.close()


def _file_chunks(
    path: str, chunk: int = 4096, loop: bool = False, delay: float = 0.0
) -> Iterator[bytes]:
    while True:
        with open(path, "rb") as fh:
            while True:
                data = fh.read(chunk)
                if not data:
                    break
                yield data
        if not loop:
            return
        if delay:
            time.sleep(delay)


def _run_ld2450(args: argparse.Namespace) -> int:
    stats = BridgeStats()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    source = (
        _file_chunks(args.replay, loop=args.loop, delay=args.loop_delay)
        if args.replay
        else _serial_chunks(args.port, args.baud)
    )
    sent = 0
    try:
        for pkt in stream_packets(source, stats=stats):
            payload = forward_packet(
                pkt, drop_features=not args.keep_features, mmwave_type=args.mmwave_type
            )
            if payload is None:
                stats.dropped += 1
                continue
            if not args.dry_run:
                sock.sendto(payload, (args.host, args.udp_port))
            sent += 1
            stats.packets_out = sent
            if args.duration and time.monotonic() - stats.started >= args.duration:
                break
            if args.stats_interval and sent % args.stats_interval == 0:
                print(stats.summary(), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        print(stats.summary(), flush=True)
    return 0


def _run_ld6002(args: argparse.Namespace) -> int:
    stats = BridgeStats()
    state = LD6002State()
    parser = protocol.FrameParser()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    source = (
        _file_chunks(args.replay, loop=args.loop, delay=args.loop_delay)
        if args.replay
        else _serial_chunks(args.port, args.baud)
    )
    last_send = 0.0
    try:
        for chunk in source:
            for frame in parser.feed(chunk):
                stats.note_in(frame.type)
                if state.feed(frame):
                    now = time.monotonic()
                    if now - last_send >= args.min_interval:
                        payload = state.to_fused(
                            node=args.node, ts_ms=int(now * 1000.0) & 0xFFFFFFFF
                        )
                        if not args.dry_run:
                            sock.sendto(payload, (args.host, args.udp_port))
                        stats.packets_out += 1
                        last_send = now
            if args.duration and time.monotonic() - stats.started >= args.duration:
                break
            if args.stats_interval and stats.packets_out % args.stats_interval == 0:
                print(stats.summary(), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        sock.close()
        print(stats.summary(), flush=True)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ruview-bridge",
        description="Forward LD2450 (C3) / LD6002 serial data to a RuView sensing-server.",
    )
    parser.add_argument("--mode", choices=("ld2450", "ld6002"), default="ld2450")
    parser.add_argument("--port", default="COM9", help="serial port (ignored with --replay)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--udp-port", type=int, default=5005)
    parser.add_argument("--node", type=int, default=BRIDGE_NODE_LD6002)
    parser.add_argument("--mmwave-type", type=int, default=None,
                        help="override mmwave_type_t (default: keep node value)")
    parser.add_argument("--keep-features", action="store_true",
                        help="forward 0xC5110003 (upstream has no parser; dropped by default)")
    parser.add_argument("--min-interval", type=float, default=0.2,
                        help="ld6002: minimum seconds between fused packets")
    parser.add_argument("--duration", type=float, default=0.0,
                        help="stop after N seconds (0 = run forever)")
    parser.add_argument("--stats-interval", type=int, default=50)
    parser.add_argument("--replay", default=None, help="read a capture file instead of a port")
    parser.add_argument("--loop", action="store_true", help="loop --replay forever")
    parser.add_argument("--loop-delay", type=float, default=1.0,
                        help="seconds between replay passes with --loop")
    parser.add_argument("--dry-run", action="store_true", help="parse and report, send nothing")
    args = parser.parse_args(argv)
    if not args.replay and not args.port:
        parser.error("--port is required unless --replay is given")
    return _run_ld2450(args) if args.mode == "ld2450" else _run_ld6002(args)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
