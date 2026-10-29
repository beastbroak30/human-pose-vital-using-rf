"""Efficiency and data-quality regressions.

Covers three things the GUI depends on:

* the parser is fast enough that a 10 Hz stream costs ~0.01 % of a core;
* invalid values (0 bpm / 0 rpm / no-target distance) never enter the series,
  so charts show gaps instead of fake drops to zero;
* ``RollingSeries.arrays()`` is cached between redraws.
"""

from __future__ import annotations

import time
import unittest
from pathlib import Path

from ruview_vitals.model import RollingSeries, StatusModel
from ruview_vitals.protocol import (
    TYPE_DISTANCE,
    FrameParser,
    decode_distance,
)

# <repo>/fixtures/com11_breath.bin — resolved relative to this test file.
FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "com11_breath.bin"

#: Conservative floors: the measured rate on the dev machine is ~2x this, so
#: the test fails only on a real regression, not on a slow CI box.
MIN_FRAMES_PER_S = 150_000
MIN_MB_PER_S = 2.0


@unittest.skipUnless(FIXTURE.is_file(), "com11_breath.bin fixture missing")
class TestParserThroughput(unittest.TestCase):
    """Throughput floors for the hot path."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.data = FIXTURE.read_bytes()

    def _best(self, chunk: int, reps: int = 3) -> tuple[float, int]:
        parser = FrameParser()
        best_dt = float("inf")
        frames = 0
        for _ in range(reps):
            parser.reset()
            t0 = time.perf_counter()
            for start in range(0, len(self.data), chunk):
                frames = len(parser.feed(self.data[start:start + chunk])) + frames
            best_dt = min(best_dt, time.perf_counter() - t0)
        return best_dt, frames

    def test_whole_file_throughput(self) -> None:
        dt, frames = self._best(len(self.data))
        self.assertGreater(frames, 5000)
        rate = frames / dt
        mb_s = len(self.data) / dt / 1e6
        self.assertGreater(rate, MIN_FRAMES_PER_S, f"{rate:.0f} frames/s")
        self.assertGreater(mb_s, MIN_MB_PER_S, f"{mb_s:.2f} MB/s")

    def test_windowed_chunk_throughput(self) -> None:
        dt, frames = self._best(4096)
        self.assertGreater(frames / dt, MIN_FRAMES_PER_S)


@unittest.skipUnless(FIXTURE.is_file(), "com11_breath.bin fixture missing")
class TestNoFakeMeasurements(unittest.TestCase):
    """0 is 'not measuring' and must never be stored as a sample."""

    @classmethod
    def setUpClass(cls) -> None:
        data = FIXTURE.read_bytes()
        parser = FrameParser()
        frames = parser.feed(data)
        n_target = sum(
            1
            for frame in frames
            if frame.type == TYPE_DISTANCE
            and (decoded := decode_distance(frame)) is not None
            and decoded[0] != 0
            and decoded[1] > 0.0
        )
        cls.n_target = n_target
        cls.model = StatusModel()
        cls.model.ingest(frames, ts=0.0, wall=0.0)

    def test_series_hold_no_zeros(self) -> None:
        for name in ("heart", "breath", "distance"):
            series = getattr(self.model, name)
            values = [sample.value for sample in series.samples()]
            self.assertGreater(len(values), 0, name)
            self.assertGreater(min(values), 0.0, f"{name} contains an invalid 0")
            self.assertTrue(all(value > 0.0 for value in values), name)

    def test_distance_count_matches_valid_frames(self) -> None:
        self.assertGreater(self.n_target, 300)
        self.assertEqual(self.model.distance.count(), self.n_target)

    def test_ranges_survive_filtering(self) -> None:
        heart = [s.value for s in self.model.heart.samples()]
        breath = [s.value for s in self.model.breath.samples()]
        dist = [s.value for s in self.model.distance.samples()]
        self.assertGreaterEqual(min(heart), 40.0)
        self.assertLessEqual(max(heart), 180.0)
        self.assertLessEqual(max(breath), 40.0)
        self.assertGreaterEqual(min(dist), 10.0)
        self.assertLessEqual(max(dist), 300.0)


class TestArraysCache(unittest.TestCase):
    """A redraw with no new data must not rebuild the arrays."""

    def test_cache_returns_same_lists(self) -> None:
        series = RollingSeries(window_s=60.0, clock=lambda: 0.0)
        series.push(0.0, 0.0, 60.0)
        first_x, first_y = series.arrays()
        second_x, second_y = series.arrays()
        self.assertIs(first_x, second_x)
        self.assertIs(first_y, second_y)

    def test_cache_invalidated_by_push_and_clear(self) -> None:
        series = RollingSeries(window_s=60.0, clock=lambda: 0.0)
        series.push(0.0, 0.0, 60.0)
        before = series.arrays()
        series.push(0.1, 0.1, 61.0)
        after = series.arrays()
        self.assertIsNot(before[1], after[1])
        self.assertEqual(after[1][-1], 61.0)
        series.clear()
        empty = series.arrays()
        self.assertEqual(empty, ([], []))

    def test_gap_marker_is_not_cached_stale(self) -> None:
        series = RollingSeries(window_s=60.0, clock=lambda: 0.0)
        series.push(0.0, 0.0, 60.0)
        series.push(5.0, 5.0, 61.0)
        xs, _ys = series.arrays(max_gap=1.0)
        # NaN != NaN, so ``assertIn`` cannot be used here.
        self.assertTrue(any(value != value for value in xs), xs)


if __name__ == "__main__":
    unittest.main()
