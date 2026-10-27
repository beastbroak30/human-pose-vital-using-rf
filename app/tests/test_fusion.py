"""Fusion engine tests: CV Kalman convergence, gating, birth/death, M-of-N.

Pure stdlib unittest; the engine is deterministic because every public call
takes an explicit monotonic time.
"""

from __future__ import annotations

import math
import unittest

from ruview_vitals.fusion import (
    MAX_TRACKS,
    PROVENANCE_FUSED,
    PROVENANCE_NO_VITALS,
    PROVENANCE_RANGE_ONLY,
    PROVENANCE_UNASSIGNED,
    FusionEngine,
)

T0 = 1000.0
DT = 0.1


class TestConvergence(unittest.TestCase):
    """A constant-velocity target must be tracked well inside the gates."""

    def test_straight_line_convergence(self) -> None:
        engine = FusionEngine()
        x, y = 1.0, 1.5
        vx, vy = 0.2, 0.1
        for i in range(60):
            t = T0 + i * DT
            noise = 0.02 if i % 2 == 0 else -0.02
            engine.ingest_ld2450([(x + noise, y - noise)], t)
            x += vx * DT
            y += vy * DT
        snap = engine.snapshot(T0 + 60 * DT)
        self.assertEqual(len(snap.tracks), 1)
        track = snap.tracks[0]
        self.assertTrue(track.confirmed)
        # True position after 6 s of travel from (1.0, 1.5).
        self.assertLess(math.hypot(track.x - 2.2, track.y - 2.1), 0.1)
        self.assertLess(math.hypot(track.vx - vx, track.vy - vy), 0.2)


class TestGating(unittest.TestCase):
    """Outliers and ambiguous associations must not corrupt the tracks."""

    def test_outlier_is_rejected(self) -> None:
        engine = FusionEngine()
        for i in range(10):
            engine.ingest_ld2450([(2.0, 2.0)], T0 + i * DT)
        # One wild detection in the same frame: far outside both gates.
        engine.ingest_ld2450([(2.0, 2.0), (6.0, 6.0)], T0 + 10 * DT)
        snap = engine.snapshot(T0 + 10 * DT)
        main = [
            track
            for track in snap.tracks
            if abs(track.x - 2.0) < 0.3 and abs(track.y - 2.0) < 0.3
        ]
        self.assertEqual(len(main), 1)
        self.assertLess(math.hypot(main[0].x - 2.0, main[0].y - 2.0), 0.3)
        # The outlier was gated out (or, at most, born its own track).
        self.assertLessEqual(len(snap.tracks), 2)

    def test_range_only_update_moves_track_toward_the_ring(self) -> None:
        engine = FusionEngine()
        for i in range(3):
            engine.ingest_ld2450([(0.5, 1.5)], T0 + i * DT)
        before = engine.snapshot(T0 + 3 * DT).tracks[0]
        r0 = math.hypot(before.x, before.y)
        engine.ingest_ld6002(
            hr=75.0, br=12.0, dist_m=2.0, status=2, t_mono=T0 + 3 * DT + 0.05
        )
        snap = engine.snapshot(T0 + 3 * DT + 0.05)
        track = snap.tracks[0]
        r1 = math.hypot(track.x, track.y)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_FUSED)
        self.assertEqual(snap.vitals.assigned_track_id, track.track_id)
        self.assertGreater(r1, r0)
        self.assertLess(abs(r1 - 2.0), abs(r0 - 2.0))

    def test_range_update_skipped_with_two_plausible_targets(self) -> None:
        engine = FusionEngine()
        for i in range(3):
            engine.ingest_ld2450([(0.3, 1.5), (-0.3, 1.5)], T0 + i * DT)
        engine.ingest_ld6002(
            hr=75.0, br=12.0, dist_m=1.6, status=2, t_mono=T0 + 3 * DT
        )
        snap = engine.snapshot(T0 + 3 * DT)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_UNASSIGNED)
        self.assertIsNone(snap.vitals.assigned_track_id)
        # Neither track was pulled toward the 1.6 m ring.
        for track in snap.tracks:
            self.assertLess(abs(track.x), 0.35)
            self.assertLess(abs(track.y - 1.5), 0.1)
            self.assertLess(abs(math.hypot(track.x, track.y) - 1.53), 0.05)

    def test_vitals_without_tracks_are_unassigned(self) -> None:
        engine = FusionEngine()
        engine.ingest_ld6002(
            hr=75.0, br=12.0, dist_m=1.2, status=2, t_mono=T0
        )
        snap = engine.snapshot(T0)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_UNASSIGNED)
        self.assertIsNone(snap.vitals.assigned_track_id)

    def test_coasting_track_gives_range_only_provenance(self) -> None:
        engine = FusionEngine()
        for i in range(5):
            engine.ingest_ld2450([(0.0, 1.5)], T0 + i * DT)
        engine.ingest_ld6002(
            hr=75.0, br=12.0, dist_m=1.5, status=2, t_mono=T0 + 1.2
        )
        snap = engine.snapshot(T0 + 1.2)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_RANGE_ONLY)
        self.assertIsNotNone(snap.vitals.assigned_track_id)


class TestProvenanceFreshness(unittest.TestCase):
    """Provenance is recomputed at snapshot time from the live track set.

    Regression for the "FUSED · track #1 while both console rows coast"
    contradiction: the badge must never outlive its track, and FUSED must
    imply the assigned track is not coasting (one freshness constant).
    """

    def test_fused_implies_assigned_track_is_not_coasting(self) -> None:
        engine = FusionEngine()
        for i in range(5):
            engine.ingest_ld2450([(0.5, 1.5)], T0 + i * DT)
        t_vitals = T0 + 5 * DT
        engine.ingest_ld6002(
            hr=75.0, br=12.0, dist_m=1.58, status=2, t_mono=t_vitals
        )
        snap = engine.snapshot(t_vitals)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_FUSED)
        self.assertIsNotNone(snap.vitals.assigned_track_id)
        track = next(
            t
            for t in snap.tracks
            if t.track_id == snap.vitals.assigned_track_id
        )
        self.assertFalse(track.coasting)
        self.assertLessEqual(track.age_s, 0.5)

    def test_provenance_falls_back_when_assigned_track_expires(self) -> None:
        engine = FusionEngine()
        for i in range(5):
            engine.ingest_ld2450([(0.5, 1.5)], T0 + i * DT)
        engine.ingest_ld6002(75.0, 12.0, 1.58, 2, T0 + 5 * DT)
        # Coasting (age in (0.5, 1.0] s): still assigned, but RANGE-ONLY.
        t_coast = T0 + 5 * DT + 0.8
        snap = engine.snapshot(t_coast)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_RANGE_ONLY)
        self.assertIsNotNone(snap.vitals.assigned_track_id)
        self.assertTrue(snap.tracks[0].coasting)
        # Deleted (age > 1.0 s): the assignment is cleared, provenance
        # falls back to UNASSIGNED while the vitals themselves stay valid.
        t_gone = T0 + 5 * DT + 1.2
        snap = engine.snapshot(t_gone)
        self.assertEqual(snap.tracks, ())
        self.assertEqual(snap.vitals.provenance, PROVENANCE_UNASSIGNED)
        self.assertIsNone(snap.vitals.assigned_track_id)

    def test_per_track_age_is_exposed(self) -> None:
        engine = FusionEngine()
        engine.ingest_ld2450([(1.0, 1.0)], T0)
        snap = engine.snapshot(T0 + 0.3)
        self.assertEqual(len(snap.tracks), 1)
        self.assertAlmostEqual(snap.tracks[0].age_s, 0.3, places=6)
        self.assertFalse(snap.tracks[0].coasting)
        snap = engine.snapshot(T0 + 0.8)
        self.assertAlmostEqual(snap.tracks[0].age_s, 0.8, places=6)
        self.assertTrue(snap.tracks[0].coasting)

    def test_fresh_provenance_survives_until_the_next_snapshot(self) -> None:
        """Between LD6002 ingests (1 s apart) the badge tracks freshness."""
        engine = FusionEngine()
        for i in range(5):
            engine.ingest_ld2450([(0.5, 1.5)], T0 + i * DT)
        engine.ingest_ld6002(75.0, 12.0, 1.58, 2, T0 + 5 * DT)
        # 0.3 s after the vitals ingest the track is still fresh -> FUSED.
        snap = engine.snapshot(T0 + 5 * DT + 0.3)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_FUSED)
        # 0.7 s later the same track coasts -> the badge must degrade too.
        snap = engine.snapshot(T0 + 5 * DT + 0.7)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_RANGE_ONLY)


class TestGuards(unittest.TestCase):
    """NaN/inf inputs must be dropped, never crash or poison the state."""

    def test_nan_and_inf_inputs_are_dropped(self) -> None:
        engine = FusionEngine()
        nan = float("nan")
        engine.ingest_ld2450([(nan, 1.0), (1.0, float("inf"))], T0)
        self.assertEqual(len(engine.snapshot(T0).tracks), 0)
        engine.ingest_ld6002(
            hr=75.0, br=12.0, dist_m=nan, status=2, t_mono=T0 + DT
        )
        snap = engine.snapshot(T0 + DT)
        self.assertIsNone(snap.vitals.distance_m)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_UNASSIGNED)
        # The engine still works normally afterwards.
        engine.ingest_ld2450([(1.0, 1.0)], T0 + 2 * DT)
        self.assertEqual(len(engine.snapshot(T0 + 2 * DT).tracks), 1)

    def test_reset_clears_everything(self) -> None:
        engine = FusionEngine()
        engine.ingest_ld2450([(1.0, 1.0)], T0)
        engine.ingest_ld6002(75.0, 12.0, 1.5, 2, T0 + DT)
        engine.reset()
        snap = engine.snapshot(T0 + 2 * DT)
        self.assertEqual(snap.tracks, ())
        self.assertIsNone(snap.vitals.hr)
        self.assertIsNone(snap.vitals.distance_m)
        self.assertEqual(snap.vitals.provenance, PROVENANCE_NO_VITALS)


class TestLifecycle(unittest.TestCase):
    """Birth, M-of-N confirmation, coasting and deletion."""

    def test_birth_confirm_coast_delete(self) -> None:
        engine = FusionEngine()
        for i in range(5):
            engine.ingest_ld2450([(1.0, 1.0)], T0 + i * DT)
        snap = engine.snapshot(T0 + 4 * DT)
        self.assertEqual(len(snap.tracks), 1)
        self.assertTrue(snap.tracks[0].confirmed)

        # No hits for > 0.5 s (COAST_FLAG_S): the track coasts (predicted,
        # flagged). The same constant drives provenance, so FUSED and
        # "not coasting" can never disagree.
        engine.ingest_ld2450([], T0 + 4 * DT + 0.6)
        snap = engine.snapshot(T0 + 4 * DT + 0.6)
        self.assertEqual(len(snap.tracks), 1)
        self.assertTrue(snap.tracks[0].coasting)

        # No hits for > 1 s: the track is deleted.
        engine.ingest_ld2450([], T0 + 4 * DT + 1.2)
        self.assertEqual(len(engine.snapshot(T0 + 4 * DT + 1.2).tracks), 0)

    def test_snapshot_expires_tracks_when_radar_stream_stops(self) -> None:
        engine = FusionEngine()
        for i in range(5):
            engine.ingest_ld2450([(1.0, 1.0)], T0 + i * DT)
        self.assertEqual(len(engine.snapshot(T0 + 4 * DT).tracks), 1)
        # No further LD2450 packets at all: the stale track must not linger.
        self.assertEqual(len(engine.snapshot(T0 + 4 * DT + 1.2).tracks), 0)

    def test_m_of_n_needs_three_hits(self) -> None:
        engine = FusionEngine()
        engine.ingest_ld2450([(1.0, 1.0)], T0)
        engine.ingest_ld2450([(1.0, 1.0)], T0 + DT)
        for i in range(2, 5):
            engine.ingest_ld2450([], T0 + i * DT)
        snap = engine.snapshot(T0 + 4 * DT)
        self.assertEqual(len(snap.tracks), 1)
        self.assertFalse(snap.tracks[0].confirmed)

    def test_max_three_tracks(self) -> None:
        engine = FusionEngine()
        points = [(1.0, 1.0), (2.0, 2.0), (3.0, 3.0), (4.0, 4.0), (5.0, 5.0)]
        engine.ingest_ld2450(points, T0)
        self.assertEqual(len(engine.snapshot(T0).tracks), MAX_TRACKS)


if __name__ == "__main__":
    unittest.main()
