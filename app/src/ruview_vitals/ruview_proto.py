"""RuView wire packets emitted by the ESP32-C3 LD2450 node.

Pure stdlib -- no serial, no Qt -- same contract as
:mod:`ruview_vitals.protocol`: this module owns the framing so the worker, the
model and the GUI cannot disagree.

Three upstream RuView packet types are accepted, all little-endian and
self-delimiting by magic::

    0xC5110002   32 B   edge_vitals_pkt_t         (ADR-039)
    0xC5110003   48 B   edge_feature_pkt_t        (ADR-069)
    0xC5110004   48 B   edge_fused_vitals_pkt_t   (ADR-063, mmWave fields)

Layouts (verified against firmware/esp32-csi-node/main/edge_processing.h and
against a live ESP32-C3 node, firmware in ``firmware/c3_ld2450_node``)::

    vitals  : <I B B H I b B 2x f f I I
    fused   : <I B B H I b B B B f f I f f f B B H I
    features: <I B B H q 8f

``features[0:6]`` carry ``x1,y1,x2,y2,x3,y3`` in millimetres (the LD2450 frame
only provides position per target), ``features[6]`` is the active target count
and ``features[7]`` the mean absolute radial speed in cm/s.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Final

__all__ = [
    "MAGIC_VITALS",
    "MAGIC_FEATURE",
    "MAGIC_FUSED",
    "PACKET_SIZES",
    "MMWAVE_TYPE_NAMES",
    "FLAG_PRESENCE",
    "FLAG_FALL",
    "FLAG_MOTION",
    "FLAG_MMWAVE",
    "VitalsPacket",
    "FusedPacket",
    "FeaturePacket",
    "Packet",
    "RuViewParser",
    "decode_packet",
    "looks_like_ruview",
]

MAGIC_VITALS: Final[int] = 0xC5110002
MAGIC_FEATURE: Final[int] = 0xC5110003
MAGIC_FUSED: Final[int] = 0xC5110004

PACKET_SIZES: Final[dict[int, int]] = {
    MAGIC_VITALS: 32,
    MAGIC_FEATURE: 48,
    MAGIC_FUSED: 48,
}

_MAGIC_LE: Final[tuple[tuple[bytes, int], ...]] = tuple(
    (magic.to_bytes(4, "little"), magic) for magic in PACKET_SIZES
)

MMWAVE_TYPE_NAMES: Final[dict[int, str]] = {
    0: "none",
    1: "MR60BHA2",
    2: "LD2410",
    99: "mock",
}

FLAG_PRESENCE: Final[int] = 0x01
FLAG_FALL: Final[int] = 0x02
FLAG_MOTION: Final[int] = 0x04
FLAG_MMWAVE: Final[int] = 0x08

#: Hard cap on the streaming buffer; a runaway stream cannot grow unbounded.
MAX_BUFFER: Final[int] = 64 * 1024

_VITALS = struct.Struct("<IBBHIbB2xffII")
_FEATURES_HEAD = struct.Struct("<IBBHq")
_FEATURES_BODY = struct.Struct("<8f")
_FUSED = struct.Struct("<IBBHIbBBBffIfffBBHI")

assert _VITALS.size == 32
assert _FEATURES_HEAD.size + _FEATURES_BODY.size == 48
assert _FUSED.size == 48


@dataclass(frozen=True, slots=True)
class VitalsPacket:
    """``edge_vitals_pkt_t`` -- presence/occupancy, no heart or breath."""

    node: int
    flags: int
    breath_bpm: float
    heart_bpm: float
    rssi: int
    n_persons: int
    motion_energy: float
    presence_score: float
    ts_ms: int
    magic: int = MAGIC_VITALS

    @property
    def present(self) -> bool:
        return bool(self.flags & FLAG_PRESENCE)

    @property
    def fall(self) -> bool:
        return bool(self.flags & FLAG_FALL)

    @property
    def moving(self) -> bool:
        return bool(self.flags & FLAG_MOTION)


@dataclass(frozen=True, slots=True)
class FusedPacket:
    """``edge_fused_vitals_pkt_t`` -- carries the mmWave-specific fields."""

    node: int
    flags: int
    n_persons: int
    mmwave_type: int
    fusion_confidence: int
    motion_energy: float
    presence_score: float
    ts_ms: int
    mmwave_hr_bpm: float
    mmwave_br_bpm: float
    distance_cm: float
    mmwave_targets: int
    mmwave_confidence: int
    magic: int = MAGIC_FUSED

    @property
    def present(self) -> bool:
        return bool(self.flags & FLAG_PRESENCE)

    @property
    def mmwave_present(self) -> bool:
        return bool(self.flags & FLAG_MMWAVE)

    @property
    def moving(self) -> bool:
        return bool(self.flags & FLAG_MOTION)

    @property
    def sensor_name(self) -> str:
        return MMWAVE_TYPE_NAMES.get(self.mmwave_type, f"0x{self.mmwave_type:02x}")


@dataclass(frozen=True, slots=True)
class FeaturePacket:
    """``edge_feature_pkt_t`` -- ADR-069 feature vector from the LD2450."""

    node: int
    seq: int
    timestamp_us: int
    features: tuple[float, ...]
    magic: int = MAGIC_FEATURE

    @property
    def n_targets(self) -> int:
        return max(0, int(self.features[6]))

    @property
    def mean_speed_cms(self) -> float:
        return self.features[7]

    @property
    def targets(self) -> tuple[tuple[float, float], ...]:
        """``(x_mm, y_mm)`` for each slot; zero slots are dropped."""
        f = self.features
        slots = ((f[0], f[1]), (f[2], f[3]), (f[4], f[5]))
        return tuple((x, y) for x, y in slots if x or y)

    @property
    def nearest_mm(self) -> float:
        dists = [(x * x + y * y) ** 0.5 for x, y in self.targets]
        return min(dists) if dists else 0.0


Packet = VitalsPacket | FusedPacket | FeaturePacket


def _decode_vitals(buf: bytes) -> VitalsPacket:
    (
        _magic,
        node,
        flags,
        breath,
        heart,
        rssi,
        n_persons,
        motion,
        presence,
        ts_ms,
        _reserved,
    ) = _VITALS.unpack(buf)
    return VitalsPacket(
        node=node,
        flags=flags,
        breath_bpm=breath / 100.0,
        heart_bpm=heart / 10000.0,
        rssi=rssi,
        n_persons=n_persons,
        motion_energy=motion,
        presence_score=presence,
        ts_ms=ts_ms,
    )


def _decode_fused(buf: bytes) -> FusedPacket:
    (
        _magic,
        node,
        flags,
        _breath,
        _heart,
        _rssi,
        n_persons,
        mmwave_type,
        fusion_confidence,
        motion,
        presence,
        ts_ms,
        mm_hr,
        mm_br,
        distance,
        targets,
        mm_conf,
        _r3,
        _r4,
    ) = _FUSED.unpack(buf)
    return FusedPacket(
        node=node,
        flags=flags,
        n_persons=n_persons,
        mmwave_type=mmwave_type,
        fusion_confidence=fusion_confidence,
        motion_energy=motion,
        presence_score=presence,
        ts_ms=ts_ms,
        mmwave_hr_bpm=mm_hr,
        mmwave_br_bpm=mm_br,
        distance_cm=distance,
        mmwave_targets=targets,
        mmwave_confidence=mm_conf,
    )


def _decode_features(buf: bytes) -> FeaturePacket:
    _magic, node, _reserved, seq, ts_us = _FEATURES_HEAD.unpack_from(buf)
    feats = _FEATURES_BODY.unpack_from(buf, _FEATURES_HEAD.size)
    return FeaturePacket(node=node, seq=seq, timestamp_us=ts_us, features=feats)


_DECODERS = {
    MAGIC_VITALS: _decode_vitals,
    MAGIC_FEATURE: _decode_features,
    MAGIC_FUSED: _decode_fused,
}


def decode_packet(buf: bytes) -> Packet | None:
    """Decode one complete packet, or ``None`` if it is not one."""
    if len(buf) < 4:
        return None
    magic = int.from_bytes(buf[:4], "little")
    size = PACKET_SIZES.get(magic)
    if size is None or len(buf) < size:
        return None
    return _DECODERS[magic](buf[:size])


def looks_like_ruview(data: bytes) -> bool:
    """True if ``data`` contains at least one RuView packet magic."""
    return any(marker in data for marker, _ in _MAGIC_LE)


class RuViewParser:
    """Incremental parser: feed arbitrary chunks, get whole packets back.

    Resynchronisation is magic-driven: bytes that cannot start a known packet
    are discarded one run at a time (counted in :attr:`bytes_skipped`), so a
    mid-stream attach or a truncated packet cannot wedge the parser.
    """

    __slots__ = ("_buf", "_max", "frames_bad", "bytes_skipped", "resyncs")

    def __init__(self, max_buffer: int = MAX_BUFFER) -> None:
        self._buf = bytearray()
        self._max = max_buffer
        self.frames_bad = 0
        self.bytes_skipped = 0
        self.resyncs = 0

    @property
    def buffered(self) -> int:
        return len(self._buf)

    def reset(self) -> None:
        self._buf.clear()

    def feed(self, data: bytes, packets: list[Packet] | None = None) -> list[Packet]:
        out: list[Packet] = [] if packets is None else packets
        buf = self._buf
        buf += data
        if len(buf) > self._max:
            drop = len(buf) - self._max
            del buf[:drop]
            self.bytes_skipped += drop
            self.resyncs += 1

        while True:
            idx, magic = self._locate(buf)
            if idx < 0:
                if len(buf) > 3:
                    self.bytes_skipped += len(buf) - 3
                    del buf[: len(buf) - 3]
                break
            if idx:
                self.bytes_skipped += idx
                self.resyncs += 1
                del buf[:idx]
            size = PACKET_SIZES[magic]
            if len(buf) < size:
                break
            packet = _DECODERS[magic](bytes(buf[:size]))
            del buf[:size]
            out.append(packet)
        return out

    @staticmethod
    def _locate(buf: bytearray) -> tuple[int, int]:
        best_idx = -1
        best_magic = 0
        for marker, magic in _MAGIC_LE:
            idx = buf.find(marker)
            if idx >= 0 and (best_idx < 0 or idx < best_idx):
                best_idx = idx
                best_magic = magic
        return best_idx, best_magic
