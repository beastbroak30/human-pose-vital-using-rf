"""Host bridge tests: packet rewrites and the LD6002 -> fused-vitals path.

Everything here is pure (no serial, no sockets) so it runs in CI and on the
bench alike. The wire layouts are the upstream ones -- see
``docs/ruview-integration.md``.
"""

from __future__ import annotations

import struct
import unittest

from ruview_vitals import protocol
from ruview_vitals.bridge import (
    BRIDGE_NODE_LD6002,
    BridgeStats,
    LD6002State,
    build_fused,
    build_vitals,
    forward_packet,
    normalize_motion,
    plausible_rssi,
    rewrite_fused,
    rewrite_vitals,
    stream_packets,
)
from ruview_vitals.ruview_proto import (
    FLAG_MMWAVE,
    FLAG_PRESENCE,
    MAGIC_FEATURE,
    MAGIC_FUSED,
    MAGIC_VITALS,
    FusedPacket,
    VitalsPacket,
    decode_packet,
)


def tiny_frame(frame_id: int, frame_type: int, payload: bytes) -> bytes:
    header = bytes([0x01]) + frame_id.to_bytes(2, "big")
    header += len(payload).to_bytes(2, "big")
    header += frame_type.to_bytes(2, "big")
    hck = 0xFF
    for byte in header:
        hck ^= byte
    pck = 0xFF
    for byte in payload:
        pck ^= byte
    return header + bytes([hck]) + payload + bytes([pck])


class TestMotionAndRssi(unittest.TestCase):
    def test_normalize_motion_is_bounded(self) -> None:
        self.assertEqual(normalize_motion(0.0), 0.0)
        self.assertAlmostEqual(normalize_motion(50.0), 0.5)
        self.assertEqual(normalize_motion(400.0), 1.0)
        self.assertEqual(normalize_motion(-30.0), 0.3)

    def test_implausible_rssi_is_replaced(self) -> None:
        self.assertEqual(plausible_rssi(0), -100)
        self.assertEqual(plausible_rssi(-1), -100)
        self.assertEqual(plausible_rssi(-10), -10)
        self.assertEqual(plausible_rssi(-62), -62)


class TestVitalsPacket(unittest.TestCase):
    def test_build_round_trips(self) -> None:
        raw = build_vitals(
            node=8,
            flags=0x05,
            breath_bpm=16.5,
            heart_bpm=72.25,
            rssi=-55,
            n_persons=1,
            motion_energy=0.4,
            presence_score=0.9,
            ts_ms=12345,
        )
        self.assertEqual(len(raw), 32)
        pkt = decode_packet(raw)
        self.assertIsInstance(pkt, VitalsPacket)
        assert isinstance(pkt, VitalsPacket)
        self.assertEqual(pkt.magic, MAGIC_VITALS)
        self.assertEqual(pkt.node, 8)
        self.assertEqual(pkt.n_persons, 1)
        self.assertAlmostEqual(pkt.breath_bpm, 16.5, places=2)
        self.assertAlmostEqual(pkt.heart_bpm, 72.25, places=4)
        self.assertEqual(pkt.rssi, -55)
        self.assertAlmostEqual(pkt.motion_energy, 0.4, places=6)

    def test_rewrite_fixes_speed_and_rssi(self) -> None:
        pkt = VitalsPacket(
            node=7,
            flags=0x05,
            breath_bpm=0.0,
            heart_bpm=0.0,
            rssi=0,
            n_persons=2,
            motion_energy=240.0,
            presence_score=0.67,
            ts_ms=1,
        )
        out = decode_packet(rewrite_vitals(pkt))
        assert isinstance(out, VitalsPacket)
        self.assertEqual(out.motion_energy, 1.0)
        self.assertEqual(out.rssi, -100)
        self.assertEqual(out.n_persons, 2)
        self.assertAlmostEqual(out.presence_score, 0.67, places=6)


class TestFusedPacket(unittest.TestCase):
    def test_build_round_trips(self) -> None:
        raw = build_fused(
            node=BRIDGE_NODE_LD6002,
            flags=FLAG_PRESENCE | FLAG_MMWAVE,
            heart_bpm=71.0,
            breath_bpm=13.5,
            n_persons=1,
            mmwave_type=1,
            fusion_confidence=100,
            motion_energy=0.2,
            presence_score=1.0,
            ts_ms=99,
            mmwave_hr_bpm=71.0,
            mmwave_br_bpm=13.5,
            distance_cm=68.9,
            mmwave_targets=1,
            mmwave_confidence=100,
        )
        self.assertEqual(len(raw), 48)
        pkt = decode_packet(raw)
        assert isinstance(pkt, FusedPacket)
        self.assertEqual(pkt.magic, MAGIC_FUSED)
        self.assertEqual(pkt.mmwave_type, 1)
        self.assertEqual(pkt.mmwave_targets, 1)
        self.assertAlmostEqual(pkt.distance_cm, 68.9, places=4)
        self.assertAlmostEqual(pkt.mmwave_hr_bpm, 71.0, places=4)
        self.assertTrue(pkt.mmwave_present)

    def test_rewrite_retypes_and_clamps(self) -> None:
        pkt = FusedPacket(
            node=7,
            flags=FLAG_MMWAVE,
            n_persons=1,
            mmwave_type=2,
            fusion_confidence=100,
            motion_energy=180.0,
            presence_score=0.33,
            ts_ms=5,
            mmwave_hr_bpm=0.0,
            mmwave_br_bpm=0.0,
            distance_cm=42.0,
            mmwave_targets=1,
            mmwave_confidence=100,
        )
        raw = rewrite_fused(pkt, mmwave_type=3)
        out = decode_packet(raw)
        assert isinstance(out, FusedPacket)
        self.assertEqual(out.mmwave_type, 3)
        self.assertEqual(out.motion_energy, 1.0)
        self.assertEqual(struct.unpack_from("<b", raw, 12)[0], -100)


class TestLD6002State(unittest.TestCase):
    def test_frames_fold_into_state(self) -> None:
        state = LD6002State()
        parser = protocol.FrameParser()
        stream = (
            tiny_frame(1, protocol.TYPE_STATUS, bytes([2]))
            + tiny_frame(2, protocol.TYPE_HEART_RATE, struct.pack("<f", 71.5))
            + tiny_frame(3, protocol.TYPE_BREATH_RATE, struct.pack("<f", 13.0))
            + tiny_frame(4, protocol.TYPE_DISTANCE, struct.pack("<If", 1, 68.9))
            + tiny_frame(5, protocol.TYPE_QUALITY, struct.pack("<H", 90))
        )
        for frame in parser.feed(stream):
            state.feed(frame)
        self.assertTrue(state.measuring)
        self.assertAlmostEqual(state.heart_bpm, 71.5)
        self.assertAlmostEqual(state.distance_cm, 68.9, places=3)
        self.assertEqual(state.quality, 90)

    def test_measuring_state_becomes_fused_vitals(self) -> None:
        state = LD6002State(heart_bpm=71.5, breath_bpm=13.0, distance_cm=68.9, status=2)
        pkt = decode_packet(state.to_fused(node=BRIDGE_NODE_LD6002, ts_ms=7))
        assert isinstance(pkt, FusedPacket)
        self.assertEqual(pkt.node, BRIDGE_NODE_LD6002)
        self.assertTrue(pkt.present)
        self.assertTrue(pkt.mmwave_present)
        self.assertEqual(pkt.n_persons, 1)
        self.assertEqual(pkt.mmwave_targets, 1)
        self.assertEqual(pkt.fusion_confidence, 100)
        self.assertAlmostEqual(pkt.mmwave_hr_bpm, 71.5, places=3)
        self.assertAlmostEqual(pkt.mmwave_br_bpm, 13.0, places=3)
        self.assertAlmostEqual(pkt.distance_cm, 68.9, places=3)

    def test_not_measuring_reports_presence_without_vitals(self) -> None:
        state = LD6002State(heart_bpm=80.0, breath_bpm=12.0, distance_cm=50.0, status=1)
        pkt = decode_packet(state.to_fused())
        assert isinstance(pkt, FusedPacket)
        self.assertTrue(pkt.present)
        self.assertEqual(pkt.mmwave_hr_bpm, 0.0)
        self.assertEqual(pkt.n_persons, 0)
        self.assertEqual(pkt.mmwave_targets, 0)
        self.assertAlmostEqual(pkt.distance_cm, 50.0)

    def test_empty_status_clears_everything(self) -> None:
        state = LD6002State(heart_bpm=80.0, breath_bpm=12.0, distance_cm=0.0, status=0)
        pkt = decode_packet(state.to_fused())
        assert isinstance(pkt, FusedPacket)
        self.assertFalse(pkt.present)
        self.assertFalse(pkt.mmwave_present)
        self.assertEqual(pkt.distance_cm, 0.0)


class TestForwarding(unittest.TestCase):
    def test_features_are_dropped_by_default(self) -> None:
        raw = struct.pack(
            "<IBBHq8f",
            MAGIC_FEATURE,
            7,
            0,
            1,
            1000,
            100.0, 200.0, 0.0, 0.0, 0.0, 0.0, 1.0, 27.0,
        )
        pkt = decode_packet(raw)
        self.assertIsNone(forward_packet(pkt))

    def test_features_can_be_forwarded(self) -> None:
        raw = struct.pack(
            "<IBBHq8f",
            MAGIC_FEATURE,
            7,
            0,
            1,
            1000,
            100.0, 200.0, 0.0, 0.0, 0.0, 0.0, 1.0, 27.0,
        )
        out = forward_packet(decode_packet(raw), drop_features=False)
        self.assertIsNotNone(out)
        assert out is not None
        self.assertEqual(len(out), 48)
        self.assertEqual(int.from_bytes(out[:4], "little"), MAGIC_FEATURE)

    def test_stream_packets_and_stats(self) -> None:
        vitals = build_vitals(node=8, flags=1, n_persons=1, motion_energy=0.3)
        fused = build_fused(node=8, flags=FLAG_MMWAVE, distance_cm=120.0)
        stats = BridgeStats()
        pkts = list(stream_packets([vitals + fused[:10], fused[10:]], stats=stats))
        self.assertEqual(len(pkts), 2)
        self.assertEqual(stats.packets_in, 2)
        self.assertIn(MAGIC_VITALS, stats.by_type)
        self.assertIn(MAGIC_FUSED, stats.by_type)
        self.assertIn("in=2", stats.summary())


if __name__ == "__main__":
    unittest.main()
