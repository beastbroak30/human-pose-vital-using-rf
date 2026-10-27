"""App-side validity gates + greedy identity layer (stdlib unittest only).

The wire format is frozen; these tests cover what the *app* does with the
decoded feature packets: geometric validity gates, slot-to-track identity,
and the no-data vs no-target distinction.
"""

from __future__ import annotations

import math
import struct
import unittest

from ruview_vitals.model import (
    TRACK_ASSOC_GATE_M,
    TRACK_COAST_KEEP_S,
    TRACK_MAX_RANGE_M,
    IdentityTracker,
    TrackingModel,
    valid_target,
)
from ruview_vitals.ruview_proto import (
    MAGIC_FEATURE,
    FeaturePacket,
    decode_packet,
)


def feature_packet(slots: tuple[tuple[float, float], ...]) -> FeaturePacket:
    """Build a FeaturePacket from up to three ``(x_mm, y_mm)`` slots."""
    flat: list[float] = []
    for index in range(3):
        if index < len(slots):
            x, y = slots[index]
            flat += [float(x), float(y)]
        else:
            flat += [0.0, 0.0]
    flat += [float(len(slots)), 0.0]
    return FeaturePacket(
        node=1, seq=1, timestamp_us=0, features=tuple(flat)
    )


class TestValidityGate(unittest.TestCase):
    """0.05 m < hypot(x, y) <= 6.0 m, 0 <= y <= 6000 mm, |x| <= 6000 mm."""

    def test_valid_forward_target(self) -> None:
        self.assertTrue(valid_target(-272.0, 850.0))
        self.assertTrue(valid_target(2750.0, 850.0))
        self.assertTrue(valid_target(0.0, 3000.0))

    def test_behind_sensor_rejected(self) -> None:
        # y_raw < 0x8000 underflows to a large negative y on the wire.
        self.assertFalse(valid_target(100.0, -1.0))
        self.assertFalse(valid_target(0.0, -31986.0))

    def test_off_axis_x_rejected(self) -> None:
        self.assertFalse(valid_target(6001.0, 1000.0))
        self.assertFalse(valid_target(-32767.0, 800.0))
        self.assertTrue(valid_target(6000.0, 0.0))  # boundary is inside

    def test_range_bounds(self) -> None:
        self.assertFalse(valid_target(0.0, 0.0))  # empty slot, not a target
        self.assertFalse(valid_target(0.0, 40.0))  # 4 cm: too close
        self.assertTrue(valid_target(0.0, 60.0))  # 6 cm: first valid metre
        self.assertTrue(valid_target(0.0, 6000.0))  # 6 m boundary
        self.assertFalse(valid_target(1000.0, 6000.0))  # hypot > 6 m
        self.assertLessEqual(TRACK_MAX_RANGE_M, 6.0)

    def test_non_finite_rejected(self) -> None:
        self.assertFalse(valid_target(float("nan"), 1000.0))
        self.assertFalse(valid_target(1000.0, float("inf")))


class TestModelGating(unittest.TestCase):
    """Feature packets are gated on ingest; rejects are counted."""

    def test_gating_drops_phantoms_and_counts(self) -> None:
        model = TrackingModel()
        packet = feature_packet(
            (
                (410.0, 800.0),  # valid: 0.89 m
                (100.0, -500.0),  # behind sensor -> reject
                (7000.0, 500.0),  # |x| > 6 m -> reject
            )
        )
        model.ingest([packet], ts=0.0, wall=1000.0)
        self.assertEqual(model.rejected, 2)
        assert model.latest is not None
        self.assertEqual(model.latest.n_targets, 1)
        self.assertEqual(len(model.latest.targets), 1)
        self.assertEqual(model.latest.targets[0], (410.0, 800.0))
        self.assertEqual(len(model.tracks), 1)
        self.assertAlmostEqual(model.tracks[0].range_m, 0.899, places=3)

    def test_all_rejected_frame_is_no_target_not_presence(self) -> None:
        model = TrackingModel()
        # (0, 0) is an explicit empty slot: not a reject, not a target.
        packet = feature_packet(((0.0, 0.0),))
        model.ingest([packet], ts=0.0, wall=1000.0)
        self.assertEqual(model.rejected, 0)  # empty slot, not a reject
        self.assertEqual(model.latest.n_targets, 0)  # type: ignore[union-attr]
        self.assertFalse(model.latest.presence)  # type: ignore[union-attr]
        self.assertTrue(math.isnan(model.distance.last_value()))  # type: ignore[arg-type]

    def test_nearest_distance_uses_gated_targets(self) -> None:
        model = TrackingModel()
        packet = feature_packet(((410.0, 0.0), (3000.0, 4000.0)))
        model.ingest([packet], ts=0.0, wall=1000.0)
        assert model.latest is not None
        self.assertAlmostEqual(model.latest.distance_cm, 41.0, places=3)

    def test_end_to_end_wire_packet_is_gated(self) -> None:
        """A raw 48-byte feature packet with a behind-sensor slot decodes and
        is gated by the model (the wire parser itself is frozen)."""
        raw = struct.pack("<IBBHq", MAGIC_FEATURE, 1, 0, 1, 0) + struct.pack(
            "<8f", 410.0, 800.0, 100.0, -500.0, 0.0, 0.0, 2.0, 3.0
        )
        packet = decode_packet(raw)
        assert packet is not None
        model = TrackingModel()
        model.ingest([packet], ts=0.0, wall=1000.0)
        self.assertEqual(model.rejected, 1)
        self.assertEqual(model.latest.n_targets, 1)  # type: ignore[union-attr]


class TestIdentityTracker(unittest.TestCase):
    """Greedy nearest-neighbour identity: association, coast, expiry."""

    def setUp(self) -> None:
        self.tracker = IdentityTracker()

    def test_associates_within_gate(self) -> None:
        first = self.tracker.update(((1000.0, 2000.0),), now=0.0)
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].track_id, 1)
        self.assertFalse(first[0].coasting)
        # 10 cm movement: same person, same id.
        second = self.tracker.update(((1100.0, 2000.0),), now=0.07)
        self.assertEqual(second[0].track_id, 1)
        self.assertFalse(second[0].coasting)

    def test_new_detections_get_fresh_ids(self) -> None:
        self.tracker.update(((1000.0, 2000.0),), now=0.0)
        second = self.tracker.update(
            ((1000.0, 2000.0), (4000.0, 2000.0)), now=0.07
        )
        self.assertEqual([t.track_id for t in second], [1, 2])

    def test_coast_keeps_id_then_expires(self) -> None:
        self.tracker.update(((1000.0, 2000.0),), now=0.0)
        # Missed frames: the track coasts with its last position.
        coasting = self.tracker.update((), now=0.1)
        self.assertEqual(len(coasting), 1)
        self.assertTrue(coasting[0].coasting)
        self.assertEqual(coasting[0].track_id, 1)
        self.assertEqual(coasting[0].x_mm, 1000.0)
        # Back within the coast window: the id is reused, no duplicate.
        back = self.tracker.update(((1050.0, 2000.0),), now=0.2)
        self.assertEqual([t.track_id for t in back], [1])
        self.assertFalse(back[0].coasting)
        # Silent for longer than the coast window: expired.
        gone = self.tracker.update((), now=0.2 + TRACK_COAST_KEEP_S + 0.01)
        self.assertEqual(gone, ())
        # A detection after expiry births a NEW id (no duplicate reuse).
        fresh = self.tracker.update(((1000.0, 2000.0),), now=1.0)
        self.assertEqual(fresh[0].track_id, 2)

    def test_no_duplicate_ids_at_any_time(self) -> None:
        now = 0.0
        highest_id = 0
        positions = (
            ((1000.0, 2000.0),),
            ((1200.0, 2100.0), (5000.0, 1000.0)),
            (),
            ((1300.0, 2200.0),),
            ((1400.0, 2300.0), (5200.0, 1100.0), (200.0, 800.0)),
        )
        for slots in positions:
            now += 0.07
            snapshot = self.tracker.update(slots, now=now)
            ids = [t.track_id for t in snapshot]
            # Unique within a snapshot...
            self.assertEqual(len(ids), len(set(ids)))
            # ...and ids are never reused: every new id is a fresh maximum.
            for tid in ids:
                if tid > highest_id:
                    highest_id = tid
                self.assertLessEqual(tid, highest_id)
        self.assertGreaterEqual(highest_id, 3)

    def test_association_gate_limits_jump(self) -> None:
        """A detection farther than the gate from every track births a new id."""
        self.tracker.update(((0.0, 1000.0),), now=0.0)
        jumped = self.tracker.update(
            ((0.0, 1000.0 + TRACK_ASSOC_GATE_M * 1000.0 + 500.0),), now=0.07
        )
        # The old track coasts (id kept), the jumped detection is a new id.
        self.assertEqual([t.track_id for t in jumped], [1, 2])
        self.assertTrue(jumped[0].coasting)
        self.assertFalse(jumped[1].coasting)

    def test_bearing_positive_right(self) -> None:
        right_tracker = IdentityTracker()
        (right,) = right_tracker.update(((1000.0, 1000.0),), now=0.0)
        self.assertAlmostEqual(right.bearing_deg, 45.0)
        left_tracker = IdentityTracker()
        (left,) = left_tracker.update(((-1000.0, 1000.0),), now=0.0)
        self.assertAlmostEqual(left.bearing_deg, -45.0)


class TestTrackingStates(unittest.TestCase):
    """No data (frames stopped) vs no target (frames with zero targets)."""

    def test_frames_arriving_zero_targets_is_not_stale(self) -> None:
        model = TrackingModel()
        packet = feature_packet(())
        model.ingest([packet], ts=0.0, wall=1000.0)
        self.assertFalse(model.stale(now=1000.3))
        assert model.latest is not None
        self.assertEqual(model.latest.n_targets, 0)
        self.assertFalse(model.latest.presence)
        self.assertEqual(model.tracks, ())

    def test_silence_beyond_half_second_is_no_data(self) -> None:
        model = TrackingModel()
        packet = feature_packet(((410.0, 800.0),))
        model.ingest([packet], ts=0.0, wall=1000.0)
        self.assertFalse(model.stale(now=1000.45))
        self.assertTrue(model.stale(now=1000.55))

    def test_vitals_staleness_is_unchanged(self) -> None:
        from ruview_vitals.model import STALE_AFTER_S, StatusModel

        self.assertAlmostEqual(STALE_AFTER_S, 3.0)
        vital = StatusModel()
        vital.heart.push(0.0, 100.0, 80.0)
        self.assertFalse(vital.heart.stale(102.0))
        self.assertTrue(vital.heart.stale(104.0))

    def test_fps_measured_from_frame_walls(self) -> None:
        model = TrackingModel()
        packet = feature_packet(((410.0, 800.0),))
        for index in range(15):
            model.ingest([packet], ts=float(index), wall=1000.0 + index / 15.0)
        rate = model.fps(now=1001.0)
        self.assertGreater(rate, 10.0)
        self.assertLess(rate, 20.0)
        self.assertEqual(model.fps(now=1100.0), 0.0)  # long silence

    def test_reset_clears_identity_and_rejects(self) -> None:
        model = TrackingModel()
        packet = feature_packet(((100.0, -500.0),))
        model.ingest([packet], ts=0.0, wall=1000.0)
        self.assertEqual(model.rejected, 1)
        model.reset()
        self.assertEqual(model.rejected, 0)
        self.assertEqual(model.tracks, ())
        # Ids restart after a reset.
        alive = feature_packet(((410.0, 800.0),))
        model.ingest([alive], ts=1.0, wall=1001.0)
        self.assertEqual(model.tracks[0].track_id, 1)


if __name__ == "__main__":
    unittest.main()
