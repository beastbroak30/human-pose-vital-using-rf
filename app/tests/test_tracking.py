"""Tracking model + replay format detection, stdlib unittest only."""

from __future__ import annotations

import math
import unittest
from pathlib import Path

from ruview_vitals.model import TrackingModel
from ruview_vitals.replay import (
    FORMAT_LD6002,
    FORMAT_RUVIEW,
    RuViewReplayWorker,
    detect_stream_format,
    make_replay_worker,
)
import struct

from ruview_vitals.ruview_proto import (
    MAGIC_FEATURE,
    FeaturePacket,
    FusedPacket,
    RuViewParser,
    decode_packet,
)

# <repo>/fixtures — resolved relative to this test file.
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures"
CAPTURE = FIXTURE_DIR / "ruview_ld2450_6s.bin"
LD6002_CAPTURE = FIXTURE_DIR / "com11_person.bin"


def ingest_capture(model: TrackingModel, chunk: int = 512) -> RuViewParser:
    parser = RuViewParser()
    data = CAPTURE.read_bytes()
    ts = 0.0
    for start in range(0, len(data), chunk):
        packets = parser.feed(data[start : start + chunk])
        if packets:
            model.ingest(packets, ts, 1000.0 + ts)
        ts += 0.02
    return parser


@unittest.skipUnless(CAPTURE.is_file(), f"live capture missing: {CAPTURE}")
class TestTrackingModel(unittest.TestCase):
    def setUp(self) -> None:
        self.model = TrackingModel()
        self.parser = ingest_capture(self.model)

    def test_packet_counts(self) -> None:
        self.assertEqual(self.parser.frames_bad, 0)
        self.assertGreaterEqual(self.model.frames, 40)
        self.assertGreaterEqual(self.model.fused, 3)
        self.assertGreaterEqual(self.model.vitals, 3)

    def test_latest_snapshot(self) -> None:
        latest = self.model.latest
        self.assertIsNotNone(latest)
        assert latest is not None
        self.assertGreaterEqual(latest.n_targets, 0)
        self.assertLessEqual(latest.n_targets, 3)
        self.assertGreater(latest.distance_cm, 0.0)
        self.assertGreater(latest.ts, 0.0)
        for x, y in latest.targets:
            self.assertLess(abs(x), 8000.0)
            self.assertLess(abs(y), 8000.0)

    def test_distance_series_has_gaps_not_zeros(self) -> None:
        values = [s.value for s in self.model.distance.samples()]
        self.assertGreater(len(values), 20)
        finite = [v for v in values if not math.isnan(v)]
        self.assertTrue(finite)
        self.assertTrue(all(v > 0.0 for v in finite))


    def test_no_target_frame_pushes_nan(self) -> None:
        model = TrackingModel()
        raw = struct.pack("<IBBHq", MAGIC_FEATURE, 1, 0, 1, 0) + struct.pack(
            "<8f", *([0.0] * 8)
        )
        packet = decode_packet(raw)
        assert packet is not None
        model.ingest([packet], 0.0, 1000.0)
        assert model.latest is not None
        self.assertEqual(model.latest.n_targets, 0)
        self.assertFalse(model.latest.presence)
        self.assertTrue(math.isnan(model.distance.last_value()))  # type: ignore[arg-type]

    def test_staleness(self) -> None:
        self.assertFalse(self.model.stale(now=1000.5))
        self.assertTrue(self.model.stale(now=1010.0))

    def test_reset(self) -> None:
        self.model.reset()
        self.assertIsNone(self.model.latest)
        self.assertEqual(self.model.distance.count(), 0)
        self.assertEqual(self.model.frames, 0)
        self.assertTrue(self.model.stale())


@unittest.skipUnless(CAPTURE.is_file(), f"live capture missing: {CAPTURE}")
class TestReplayDetection(unittest.TestCase):
    def test_ruview_capture_detected(self) -> None:
        self.assertEqual(detect_stream_format(CAPTURE), FORMAT_RUVIEW)
        worker = make_replay_worker(CAPTURE)
        self.assertIsInstance(worker, RuViewReplayWorker)
        self.assertEqual(worker.path, CAPTURE)

    @unittest.skipUnless(LD6002_CAPTURE.is_file(), "LD6002 fixture missing")
    def test_ld6002_capture_detected(self) -> None:
        self.assertEqual(detect_stream_format(LD6002_CAPTURE), FORMAT_LD6002)
        worker = make_replay_worker(LD6002_CAPTURE)
        self.assertNotIsInstance(worker, RuViewReplayWorker)


if __name__ == "__main__":
    unittest.main()
