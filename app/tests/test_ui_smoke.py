"""Off-screen UI smoke test.

Builds the real :class:`~ruview_vitals.ui.main_window.MainWindow`, replays a
slice of a real HLK-LD6002 capture through the real worker thread and checks
that the KPI tiles and the three charts actually fill up.

The whole test has to stay below 10 s, so the replay runs as fast as the CPU
allows (``speed=0``).
"""

from __future__ import annotations

import os
import time
import unittest
from pathlib import Path

# The platform plugin must be selected before QApplication is created.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ruview_vitals import detect  # noqa: E402
from ruview_vitals.model import StatusModel  # noqa: E402
from ruview_vitals.ui.main_window import MainWindow  # noqa: E402
from ruview_vitals.ui.theme import apply_theme  # noqa: E402

FIXTURE_DIR = Path(r"C:\Users\akant\AppData\Local\Temp\opencode")
BREATH_FIXTURE = FIXTURE_DIR / "com11_breath.bin"

#: Frames replayed in the test.
REPLAY_FRAMES = 200

#: Hard deadline for the whole test (seconds).
TIME_BUDGET_S = 8.0


def _application() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
        apply_theme(app)
    return app


@unittest.skipUnless(
    BREATH_FIXTURE.is_file(), f"capture fixture not found: {BREATH_FIXTURE}"
)
class TestUiSmoke(unittest.TestCase):
    """The window must show real numbers after a short replay."""

    def test_replay_populates_tiles_and_charts(self) -> None:
        app = _application()
        window = MainWindow()
        window.resize(1280, 800)
        window.show()

        window.start_replay(BREATH_FIXTURE, speed=0.0, limit_frames=REPLAY_FRAMES)
        deadline = time.monotonic() + TIME_BUDGET_S
        while time.monotonic() < deadline:
            app.processEvents()
            if window.model.populated() and window.heart_tile.value() != "—":
                break
            time.sleep(0.01)

        try:
            self.assertGreater(window.model.heart.count(), 0, "no heart samples")
            self.assertGreater(window.model.breath.count(), 0, "no breath samples")
            self.assertGreater(window.model.distance.count(), 0, "no distance samples")

            for name, tile in (
                ("heart", window.heart_tile),
                ("breath", window.breath_tile),
                ("distance", window.distance_tile),
            ):
                with self.subTest(tile=name):
                    self.assertNotEqual(tile.value(), "—")
                    self.assertNotEqual(tile.value(), "")

            for name, chart in zip(
                ("heart", "breath", "distance"), window.charts, strict=True
            ):
                with self.subTest(chart=name):
                    self.assertGreater(chart.point_count(), 0)
        finally:
            window.close()
            app.processEvents()

    def test_window_closes_without_a_dangling_thread(self) -> None:
        app = _application()
        window = MainWindow()
        window.show()
        window.start_replay(BREATH_FIXTURE, speed=0.0, limit_frames=50)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            app.processEvents()
            if window.model.heart.count() > 0:
                break
            time.sleep(0.01)
        window.close()
        app.processEvents()
        self.assertIsNone(window._source)  # noqa: SLF001

    def test_help_menu_is_wired(self) -> None:
        app = _application()
        window = MainWindow()
        texts = {action.text() for action in window.findChildren(QAction)}
        self.assertIn("&Quick Start", texts)
        self.assertIn("&Troubleshooting", texts)
        self.assertIn("&About", texts)
        self.assertIn("2 m range", texts)
        self.assertIn("Show target &trails", texts)
        window.close()
        app.processEvents()

    def test_radar_options_replace_autoscale(self) -> None:
        app = _application()
        window = MainWindow()
        texts = {action.text() for action in window.findChildren(QAction)}
        self.assertNotIn("&Auto-scale charts", texts)
        self.assertEqual(window.radar_range(), 8.0)
        window.set_radar_range(4.0)
        self.assertEqual(window.target_map.range_m(), 4.0)
        self.assertEqual(window.target_map.range_combo.currentData(), 4.0)
        window.set_radar_range(99.0)
        self.assertEqual(window.target_map.range_m(), 8.0)
        window.set_radar_trails(True)
        self.assertTrue(window.target_map.trails_enabled())
        window.set_radar_trails(False)  # keep QSettings clean for the user
        window.close()
        app.processEvents()


class TestRadarView(unittest.TestCase):
    """The radar widget: dots, fixed coordinate readout, range + trail options."""

    def test_targets_drive_dots_and_readout(self) -> None:
        _application()
        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView(8.0)
        radar.set_targets(((1000.0, 2000.0), (-500.0, 500.0), (0.0, 3000.0)))
        self.assertEqual(radar.point_count(), 3)
        first = radar._readout_labels[0].text()  # noqa: SLF001
        self.assertIn("P1", first)
        self.assertIn("+1.00", first)
        self.assertIn("+2.00", first)
        self.assertIn("2.24 m", first)
        self.assertIn("3 targets", radar.info_label.text())

        radar.set_targets(((1000.0, 2000.0), (-500.0, 500.0), (0.0, 3000.0)))
        self.assertEqual(radar.point_count(), 3)

        radar.set_targets((), stale=True)
        self.assertEqual(radar.point_count(), 0)
        self.assertEqual(radar.info_label.text(), "stale")
        self.assertIn("—", radar._readout_labels[0].text())  # noqa: SLF001

    def test_range_is_clamped_and_trails_toggle(self) -> None:
        _application()
        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView(8.0)
        radar.set_range_m(4.0)
        self.assertEqual(radar.range_m(), 4.0)
        self.assertEqual(radar.range_combo.currentData(), 4.0)
        radar.set_range_m(0.5)
        self.assertEqual(radar.range_m(), 2.0)
        radar.set_range_m(42.0)
        self.assertEqual(radar.range_m(), 8.0)
        radar.set_trails(True)
        self.assertTrue(radar.trails_enabled())
        radar.set_targets(((1000.0, 2000.0),))
        self.assertTrue(any(item.isVisible() for item in radar._trail_items))  # noqa: SLF001


class TestLinkHelpers(unittest.TestCase):
    """Port discovery and the model helpers the window relies on."""

    def test_list_ports_never_raises(self) -> None:
        ports = detect.list_ports()
        self.assertIsInstance(ports, list)
        for port in ports:
            self.assertTrue(port.device)
            self.assertIsInstance(port.tag, str)

    def test_probe_baud_on_a_missing_port_returns_none(self) -> None:
        started = time.monotonic()
        self.assertIsNone(detect.probe_baud("COM99"))
        self.assertLess(time.monotonic() - started, 5.0)

    def test_model_marks_values_stale_after_three_seconds(self) -> None:
        model = StatusModel()
        model.heart.push(0.0, 100.0, 80.0)
        self.assertFalse(model.heart.stale(101.0))
        self.assertTrue(model.heart.stale(104.0))
        self.assertAlmostEqual(model.heart.age(101.0), 1.0)

    def test_model_breaks_the_line_across_gaps(self) -> None:
        model = StatusModel()
        model.heart.push(0.0, 0.0, 80.0)
        model.heart.push(1.0, 1.0, 81.0)
        model.heart.push(10.0, 10.0, 82.0)
        xs, ys = model.heart.arrays()
        self.assertEqual(len(xs), len(ys))
        self.assertEqual(sum(1 for x in xs if x != x), 1)  # one NaN separator


if __name__ == "__main__":
    unittest.main()

RUVIEW_FIXTURE = FIXTURE_DIR / "ruview_ld2450_6s.bin"


@unittest.skipUnless(
    RUVIEW_FIXTURE.is_file(), f"RuView capture missing: {RUVIEW_FIXTURE}"
)
class TestTrackingUi(unittest.TestCase):
    """The tracking page must fill from a RuView node capture."""

    def test_ruview_replay_populates_tracking_page(self) -> None:
        from ruview_vitals.ui.main_window import SourceKind

        app = _application()
        window = MainWindow()
        window.resize(1280, 800)
        window.show()

        window.start_replay(RUVIEW_FIXTURE, speed=0.0, limit_frames=40)
        deadline = time.monotonic() + TIME_BUDGET_S
        while time.monotonic() < deadline:
            app.processEvents()
            if window.tracking.distance.count() > 0 and window.targets_tile.value() != "—":
                break
            time.sleep(0.01)

        try:
            self.assertIs(window.mode, SourceKind.RUVIEW)
            self.assertEqual(window._pages.currentIndex(), 1)  # noqa: SLF001
            self.assertGreater(window.tracking.distance.count(), 0)
            self.assertGreater(window.tracking_distance_chart.point_count(), 0)
            self.assertGreater(window.target_map.point_count(), 0)
            self.assertNotEqual(window.nearest_tile.value(), "—")
            self.assertIn(window.presence_tile.value(), ("yes", "no"))
        finally:
            window.close()
            app.processEvents()

    def test_vitals_replay_keeps_vitals_page(self) -> None:
        from ruview_vitals.ui.main_window import SourceKind

        app = _application()
        window = MainWindow()
        window.show()
        window.start_replay(BREATH_FIXTURE, speed=0.0, limit_frames=50)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            app.processEvents()
            if window.model.heart.count() > 0:
                break
            time.sleep(0.01)
        try:
            self.assertIs(window.mode, SourceKind.LD6002)
            self.assertEqual(window._pages.currentIndex(), 0)  # noqa: SLF001
        finally:
            window.close()
            app.processEvents()
