"""RuView packet tests: synthetic round-trips plus the live LD2450 capture.

stdlib ``unittest`` only. The capture is ``<repo>/fixtures/ruview_ld2450_6s.bin``
(ESP32-C3 node on COM9, 256000 UART, USB CDC output); the fixture tests skip if
it is absent.
"""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

from ruview_vitals.ruview_proto import (
    FLAG_FALL,
    FLAG_MMWAVE,
    FLAG_MOTION,
    FLAG_PRESENCE,
    MAGIC_FEATURE,
    MAGIC_FUSED,
    MAGIC_VITALS,
    PACKET_SIZES,
    FeaturePacket,
    FusedPacket,
    RuViewParser,
    VitalsPacket,
    decode_packet,
    looks_like_ruview,
)

# <repo>/fixtures — resolved relative to this test file.
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures"
CAPTURE = FIXTURE_DIR / "ruview_ld2450_6s.bin"


def vitals_bytes(
    node: int = 1,
    flags: int = FLAG_PRESENCE | FLAG_MOTION,
    breath_bpm: float = 12.34,
    heart_bpm: float = 72.5,
    rssi: int = -50,
    n_persons: int = 1,
    motion: float = 1.5,
    presence: float = 0.33,
    ts_ms: int = 1234,
) -> bytes:
    return struct.pack(
        "<IBBHIbB2xffII",
        MAGIC_VITALS,
        node,
        flags,
        int(round(breath_bpm * 100)),
        int(round(heart_bpm * 10000)),
        rssi,
        n_persons,
        motion,
        presence,
        ts_ms,
        0,
    )


def fused_bytes(
    node: int = 1,
    flags: int = FLAG_PRESENCE | FLAG_MMWAVE,
    breath_bpm: float = 0.0,
    heart_bpm: float = 0.0,
    rssi: int = -50,
    n_persons: int = 1,
    mmwave_type: int = 2,
    fusion_confidence: int = 100,
    motion: float = 0.0,
    presence: float = 0.33,
    ts_ms: int = 1234,
    mm_hr: float = 0.0,
    mm_br: float = 0.0,
    distance_cm: float = 39.9,
    targets: int = 1,
    mm_conf: int = 100,
) -> bytes:
    return struct.pack(
        "<IBBHIbBBBffIfffBBHI",
        MAGIC_FUSED,
        node,
        flags,
        int(round(breath_bpm * 100)),
        int(round(heart_bpm * 10000)),
        rssi,
        n_persons,
        mmwave_type,
        fusion_confidence,
        motion,
        presence,
        ts_ms,
        mm_hr,
        mm_br,
        distance_cm,
        targets,
        mm_conf,
        0,
        0,
    )


def feature_bytes(
    node: int = 1,
    seq: int = 7,
    ts_us: int = 31_210_948,
    features: tuple[float, ...] = (226.0, 329.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0),
) -> bytes:
    assert len(features) == 8
    return struct.pack("<IBBHq", MAGIC_FEATURE, node, 0, seq, ts_us) + struct.pack(
        "<8f", *features
    )


class TestSizes(unittest.TestCase):
    def test_declared_sizes_match_structs(self) -> None:
        self.assertEqual(PACKET_SIZES[MAGIC_VITALS], 32)
        self.assertEqual(PACKET_SIZES[MAGIC_FEATURE], 48)
        self.assertEqual(PACKET_SIZES[MAGIC_FUSED], 48)
        self.assertEqual(len(vitals_bytes()), 32)
        self.assertEqual(len(feature_bytes()), 48)
        self.assertEqual(len(fused_bytes()), 48)


class TestDecode(unittest.TestCase):
    def test_vitals_roundtrip(self) -> None:
        pkt = decode_packet(vitals_bytes())
        self.assertIsInstance(pkt, VitalsPacket)
        assert isinstance(pkt, VitalsPacket)
        self.assertEqual(pkt.node, 1)
        self.assertAlmostEqual(pkt.breath_bpm, 12.34, places=2)
        self.assertAlmostEqual(pkt.heart_bpm, 72.5, places=3)
        self.assertEqual(pkt.rssi, -50)
        self.assertEqual(pkt.n_persons, 1)
        self.assertTrue(pkt.present)
        self.assertTrue(pkt.moving)

    def test_vitals_flags(self) -> None:
        pkt = decode_packet(vitals_bytes(flags=FLAG_FALL, n_persons=0))
        assert isinstance(pkt, VitalsPacket)
        self.assertTrue(pkt.fall)
        self.assertFalse(pkt.present)
        self.assertFalse(pkt.moving)

    def test_fused_roundtrip(self) -> None:
        pkt = decode_packet(fused_bytes(distance_cm=38.75, targets=2, n_persons=2))
        self.assertIsInstance(pkt, FusedPacket)
        assert isinstance(pkt, FusedPacket)
        self.assertAlmostEqual(pkt.distance_cm, 38.75, places=3)
        self.assertEqual(pkt.mmwave_targets, 2)
        self.assertEqual(pkt.sensor_name, "LD2410")
        self.assertTrue(pkt.mmwave_present)
        self.assertEqual(pkt.fusion_confidence, 100)

    def test_feature_targets_filter_empty_slots(self) -> None:
        pkt = decode_packet(
            feature_bytes(
                features=(226.0, 329.0, -100.0, 500.0, 0.0, 0.0, 2.0, 12.5)
            )
        )
        assert isinstance(pkt, FeaturePacket)
        self.assertEqual(pkt.targets, ((226.0, 329.0), (-100.0, 500.0)))
        self.assertEqual(pkt.n_targets, 2)
        self.assertAlmostEqual(pkt.mean_speed_cms, 12.5)
        self.assertAlmostEqual(pkt.nearest_mm, (226.0**2 + 329.0**2) ** 0.5, places=3)

    def test_short_or_unknown_packet_rejected(self) -> None:
        self.assertIsNone(decode_packet(b""))
        self.assertIsNone(decode_packet(vitals_bytes()[:20]))
        self.assertIsNone(decode_packet(b"\x00\x00\x00\x00" * 12))

    def test_looks_like_ruview(self) -> None:
        self.assertTrue(looks_like_ruview(feature_bytes()))
        self.assertFalse(looks_like_ruview(b"\xaa\xff\x03\x00" + bytes(24) + b"\x55\xcc"))


class TestParser(unittest.TestCase):
    def test_whole_chunk(self) -> None:
        stream = vitals_bytes() + feature_bytes(seq=1) + fused_bytes() + feature_bytes(seq=2)
        parser = RuViewParser()
        packets = parser.feed(stream)
        self.assertEqual(len(packets), 4)
        self.assertEqual(parser.frames_bad, 0)
        self.assertEqual(parser.bytes_skipped, 0)
        self.assertEqual(parser.resyncs, 0)

    def test_byte_at_a_time_matches_whole_chunk(self) -> None:
        stream = vitals_bytes() + feature_bytes(seq=3) + fused_bytes() + feature_bytes(seq=4)
        whole = RuViewParser().feed(stream)

        parser = RuViewParser()
        split: list = []
        for i in range(len(stream)):
            parser.feed(stream[i : i + 1], split)

        self.assertEqual(len(split), len(whole))
        self.assertEqual([type(p) for p in split], [type(p) for p in whole])
        self.assertEqual(parser.bytes_skipped, 0)

    def test_resync_after_garbage(self) -> None:
        parser = RuViewParser()
        packets = parser.feed(b"\x00\x01garbage" + feature_bytes(seq=9) + b"\xde\xad\xbe\xef")
        self.assertEqual(len(packets), 1)
        self.assertGreater(parser.resyncs, 0)
        self.assertGreater(parser.bytes_skipped, 0)

        # The trailing garbage must not poison the next packet.
        packets = parser.feed(feature_bytes(seq=10))
        self.assertEqual(len(packets), 1)

    def test_partial_packet_waits_for_rest(self) -> None:
        data = fused_bytes()
        parser = RuViewParser()
        self.assertEqual(parser.feed(data[:20]), [])
        self.assertEqual(parser.buffered, 20)
        packets = parser.feed(data[20:])
        self.assertEqual(len(packets), 1)
        self.assertEqual(parser.buffered, 0)

    def test_buffer_is_bounded(self) -> None:
        parser = RuViewParser(max_buffer=256)
        parser.feed(b"\x00" * 10_000)
        self.assertLessEqual(parser.buffered, 256)
        self.assertGreater(parser.bytes_skipped, 9_000)


class _LiveCaptureBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.data = CAPTURE.read_bytes()
        cls.parser = RuViewParser()
        cls.packets = cls.parser.feed(cls.data)

    def test_capture_parses_cleanly(self) -> None:
        self.assertEqual(self.parser.frames_bad, 0)
        self.assertGreater(len(self.packets), 30)

    def test_all_three_types_present(self) -> None:
        kinds = {type(p) for p in self.packets}
        self.assertEqual(kinds, {VitalsPacket, FusedPacket, FeaturePacket})

    def test_node_id_and_targets(self) -> None:
        features = [p for p in self.packets if isinstance(p, FeaturePacket)]
        self.assertTrue(all(p.node == 1 for p in self.packets))
        self.assertTrue(all(p.n_targets >= 0 for p in features))
        self.assertTrue(any(p.n_targets >= 1 for p in features))

    def test_positions_are_plausible(self) -> None:
        features = [p for p in self.packets if isinstance(p, FeaturePacket)]
        for pkt in features:
            for x, y in pkt.targets:
                self.assertLess(abs(x), 8000.0)
                self.assertLess(abs(y), 8000.0)
        self.assertTrue(any(y > 0 for p in features for _x, y in p.targets))

    def test_frame_rate_is_about_ten_hz(self) -> None:
        features = [p for p in self.packets if isinstance(p, FeaturePacket)]
        first, last = features[0], features[-1]
        dt = (last.timestamp_us - first.timestamp_us) / 1e6
        self.assertGreater(dt, 0.0)
        fps = (len(features) - 1) / dt
        self.assertGreater(fps, 4.0)
        self.assertLess(fps, 40.0)

    def test_fused_distance_matches_nearest_feature_target(self) -> None:
        fused = [p for p in self.packets if isinstance(p, FusedPacket)][-1]
        features = [p for p in self.packets if isinstance(p, FeaturePacket)][-1]
        self.assertGreater(fused.distance_cm, 0.0)
        self.assertLess(abs(fused.distance_cm - features.nearest_mm / 10.0), 10.0)


@unittest.skipUnless(CAPTURE.is_file(), f"live capture missing: {CAPTURE}")
class TestLiveCapture(_LiveCaptureBase):
    """Guard so a missing fixture shows up as a skip rather than an error."""


if __name__ == "__main__":
    unittest.main()
