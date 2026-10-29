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

# <repo>/fixtures — resolved relative to this test file.
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures"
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
        self.assertEqual(window._sources, {})  # noqa: SLF001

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
        settings = QSettings("RuView", "RuViewVitals")
        old_range = settings.value("radar_range_m")
        old_trails = settings.value("radar_trails")
        settings.remove("radar_range_m")
        settings.remove("radar_trails")
        window = MainWindow()
        texts = {action.text() for action in window.findChildren(QAction)}
        self.assertNotIn("&Auto-scale charts", texts)
        self.assertEqual(window.radar_range(), 6.0)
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
        # closeEvent persists the settings; restore the user's values.
        if old_range is None:
            settings.remove("radar_range_m")
        else:
            settings.setValue("radar_range_m", old_range)
        if old_trails is None:
            settings.remove("radar_trails")
        else:
            settings.setValue("radar_trails", old_trails)
        app.processEvents()


class TestRadarView(unittest.TestCase):
    """The radar widget: tracked dots, fixed console, range + trail options."""

    @staticmethod
    def _target(tid: int, x_mm: float, y_mm: float):
        from ruview_vitals.model import TrackedTarget

        import math as _math

        r = _math.hypot(x_mm, y_mm) / 1000.0
        return TrackedTarget(
            track_id=tid,
            x_mm=x_mm,
            y_mm=y_mm,
            range_m=r,
            bearing_deg=_math.degrees(_math.atan2(x_mm, y_mm)) if r else 0.0,
            age_s=0.0,
            coasting=False,
        )

    def test_targets_drive_dots_and_readout(self) -> None:
        _application()
        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView(8.0)
        targets = (
            self._target(1, 1000.0, 2000.0),
            self._target(2, -500.0, 500.0),
            self._target(3, 0.0, 3000.0),
        )
        radar.set_targets(targets, fps=12.5)
        self.assertEqual(radar.point_count(), 3)
        first = radar.readout_text(0)
        self.assertIn("#1", first)
        self.assertIn("+1.00", first)
        self.assertIn("+2.00", first)
        self.assertIn("2.24", first)
        self.assertIn("live", first)
        self.assertIn("3 targets", radar.info_label.text())
        self.assertIn("12.5 frames/s (ingest)", radar.info_label.text())

        # Same frame again: no change, still 3 dots.
        radar.set_targets(targets, fps=12.5)
        self.assertEqual(radar.point_count(), 3)

        # No data: the last targets are DIMMED, never cleared, and the
        # console keeps its values (no blank rows next to populated KPIs).
        radar.set_targets(targets, stale=True, age_s=1.2)
        self.assertEqual(radar.point_count(), 3)
        self.assertIn("no data", radar.info_label.text())
        self.assertIn("1.2 s", radar.info_label.text())
        self.assertIn("+1.00", radar.readout_text(0))
        self.assertIn("no data", radar.readout_text(0))

        # Genuinely nothing to show: rows go blank.
        radar.set_targets((), stale=True)
        self.assertEqual(radar.point_count(), 0)
        self.assertIn("—", radar.readout_text(0))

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
        radar.set_targets((self._target(1, 1000.0, 2000.0),))
        self.assertTrue(  # noqa: SLF001
            any(item.isVisible() for item in radar._trail_items.values())
        )

    def test_default_range_is_six_metres_and_eight_is_wide(self) -> None:
        _application()
        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView()
        self.assertEqual(radar.range_m(), 6.0)
        labels = {
            radar.range_combo.itemData(i): radar.range_combo.itemText(i)
            for i in range(radar.range_combo.count())
        }
        self.assertEqual(labels[8.0], "8 m  (wide)")
        self.assertNotIn("wide", labels[6.0])


class TestRadarGeometry(unittest.TestCase):
    """The radar view must show the 0..r sensor fan, sensor on the edge."""

    def _view(self, range_m: float):
        from ruview_vitals.ui.widgets import RadarView

        app = _application()
        radar = RadarView(range_m)
        radar.resize(560, 430)
        radar.show()
        # Two passes: the second drains the deferred (singleShot 0) refit
        # that the resize event filter schedules.
        app.processEvents()
        app.processEvents()
        return app, radar

    def test_fan_fits_from_zero_to_range(self) -> None:
        app, radar = self._view(6.0)
        try:
            x0, x1 = radar.plot.viewRange()[0]
            y0, y1 = radar.plot.viewRange()[1]
            # The sensor sits exactly on the bottom edge: no phantom space
            # behind it (the old view drifted to y = -1..7).
            self.assertAlmostEqual(y0, 0.0, places=6)
            # The whole 0..6 m fan is inside the view.
            self.assertGreaterEqual(y1 + 1e-6, 6.0)
            # The +/-60 deg arc tips (x = +/- sin(60)*6 = +/-5.196) fit.
            self.assertLessEqual(abs(x0), 6.0 + 1e-6)
            self.assertLessEqual(abs(x1), 6.0 + 1e-6)
            self.assertGreaterEqual(abs(x0) + 1e-6, 5.196)
            self.assertGreaterEqual(abs(x1) + 1e-6, 5.196)
        finally:
            radar.close()
            app.processEvents()

    def test_range_change_refits_the_view(self) -> None:
        app, radar = self._view(6.0)
        try:
            radar.set_range_m(4.0)
            app.processEvents()
            app.processEvents()
            y0, y1 = radar.plot.viewRange()[1]
            self.assertAlmostEqual(y0, 0.0, places=6)
            self.assertGreaterEqual(y1 + 1e-6, 4.0)
            x0, x1 = radar.plot.viewRange()[0]
            # Arc tips at +/- sin(60)*4 = +/-3.464 must fit.
            self.assertGreaterEqual(abs(x0) + 1e-6, 3.464)
            self.assertLessEqual(abs(x1), 4.0 + 1e-6)
        finally:
            radar.close()
            app.processEvents()

    def test_resize_keeps_the_bottom_edge_at_zero(self) -> None:
        app, radar = self._view(6.0)
        try:
            radar.resize(760, 360)
            app.processEvents()
            app.processEvents()
            y0, _y1 = radar.plot.viewRange()[1]
            self.assertAlmostEqual(y0, 0.0, places=6)
        finally:
            radar.close()
            app.processEvents()


class TestRadarStaleAndConsole(unittest.TestCase):
    """Per-age dimming and the fixed, aligned target console."""

    @staticmethod
    def _target(tid: int, age_s: float = 0.0, coasting: bool = False):
        from ruview_vitals.model import TrackedTarget

        return TrackedTarget(
            track_id=tid,
            x_mm=360.0,
            y_mm=210.0,
            range_m=0.417,
            bearing_deg=59.7,
            age_s=age_s,
            coasting=coasting,
        )

    def test_stale_dim_triggers_on_age(self) -> None:
        _application()
        from PySide6.QtGui import QColor

        from ruview_vitals.ui.theme import MUTED
        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView(6.0)
        # Fresh fix: bright dot, "live" row.
        radar.set_targets((self._target(1, age_s=0.0),))
        brush = radar._scatter.data[0]["brush"]  # noqa: SLF001
        self.assertEqual(brush.color().alpha(), 255)
        self.assertIn("live", radar.readout_text(0))
        # Frozen dot: 0.6 s without a fix (> TRACK_STALE_S = 0.5) dims the
        # dot and the console row even though the stream is not "no data".
        radar.set_targets((self._target(1, age_s=0.6, coasting=True),))
        brush = radar._scatter.data[0]["brush"]  # noqa: SLF001
        self.assertLess(brush.color().alpha(), 255)
        self.assertIn("coast 0.6s", radar.readout_text(0))
        row_colour = radar._target_table.item(0, 5).foreground().color()  # noqa: SLF001
        self.assertEqual(row_colour, QColor(MUTED))
        # Back under the threshold: bright again.
        radar.set_targets((self._target(1, age_s=0.2),))
        brush = radar._scatter.data[0]["brush"]  # noqa: SLF001
        self.assertEqual(brush.color().alpha(), 255)

    def test_console_is_aligned_ascii_and_unclipped(self) -> None:
        _application()
        from PySide6.QtCore import Qt
        from PySide6.QtWidgets import QTableWidget

        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView(6.0)
        table = radar.findChild(QTableWidget, "TargetTable")
        self.assertIsNotNone(table)
        headers = [
            table.horizontalHeaderItem(c).text() for c in range(table.columnCount())
        ]
        # ASCII-only header text (the old "Brg (°)" carried a non-ASCII glyph).
        for text in headers:
            text.encode("ascii")
        self.assertEqual(
            headers, ["ID", "x (m)", "y (m)", "r (m)", "Brg", "State"]
        )
        # Data cells right-aligned (ID stays left, like its values).
        for column in range(1, 6):
            cell = table.item(0, column)
            self.assertTrue(cell.textAlignment() & Qt.AlignRight)
        self.assertTrue(table.item(0, 0).textAlignment() & Qt.AlignLeft)
        # Fixed widths that fit the 332 px console column and hold
        # "coast 0.3s" (10 chars at 11 px mono) without clipping.
        widths = [table.columnWidth(c) for c in range(table.columnCount())]
        self.assertLessEqual(sum(widths) + 2, 332)
        self.assertGreaterEqual(widths[5], 80)
        radar.set_targets((self._target(1, age_s=0.3, coasting=True),))
        self.assertIn("coast 0.3s", radar.readout_text(0))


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
            self.assertEqual(window._pages.count(), 3)  # noqa: SLF001
            self.assertEqual(window._pages.currentIndex(), 1)  # noqa: SLF001
            self.assertGreater(window.tracking.distance.count(), 0)
            self.assertGreater(window.tracking_distance_chart.point_count(), 0)
            self.assertGreater(window.target_map.point_count(), 0)
            self.assertNotEqual(window.nearest_tile.value(), "—")
            self.assertIn(window.presence_tile.value(), ("yes", "no"))
        finally:
            window.close()
            app.processEvents()

    def test_tracking_page_shows_ids_and_bearing_convention(self) -> None:
        """Track ids in the console, the bearing convention label, and the
        diagnostics panel actually being a styled QFrame."""
        from PySide6.QtWidgets import QFrame

        app = _application()
        window = MainWindow()
        window.resize(1280, 800)
        window.show()

        window.start_replay(RUVIEW_FIXTURE, speed=0.0, limit_frames=40)
        deadline = time.monotonic() + TIME_BUDGET_S
        while time.monotonic() < deadline:
            app.processEvents()
            if window.target_map.point_count() > 0:
                break
            time.sleep(0.01)

        try:
            self.assertGreater(window.target_map.point_count(), 0)
            radar = window.target_map
            # Bearing convention is labelled, not implied.
            self.assertIn("positive right", radar._console_note.text())  # noqa: SLF001
            # The console shows stable track ids, not sensor slots.
            self.assertTrue(radar.readout_text(0).startswith("#"))
            self.assertIn("#", radar.readout_text(0))
            # The diagnostics pane is a QFrame, so the QSS border applies.
            panel = window.findChild(QFrame, "DiagPanel")
            self.assertIsNotNone(panel)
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
            self.assertEqual(window._pages.count(), 3)  # noqa: SLF001
            self.assertEqual(window._pages.currentIndex(), 0)  # noqa: SLF001
        finally:
            window.close()
            app.processEvents()


# --------------------------------------------------------------------------- #
# View modes, disconnect regression and the fusion page
# --------------------------------------------------------------------------- #

from PySide6.QtCore import QSettings  # noqa: E402

from ruview_vitals.ui.main_window import (  # noqa: E402
    LinkState,
    SourceKind,
    ViewMode,
)


def _snapshot_view_setting() -> str | None:
    settings = QSettings("RuView", "RuViewVitals")
    value = settings.value("view")
    return None if value is None else str(value)


def _restore_view_setting(value: str | None) -> None:
    settings = QSettings("RuView", "RuViewVitals")
    if value is None:
        settings.remove("view")
    else:
        settings.setValue("view", value)


class TestViewModes(unittest.TestCase):
    """Three exclusive view modes; the choice is sticky and persisted."""

    def setUp(self) -> None:
        self._old_view = _snapshot_view_setting()
        # Every test starts from a clean, known view setting.
        QSettings("RuView", "RuViewVitals").remove("view")

    def tearDown(self) -> None:
        _restore_view_setting(self._old_view)

    def _window(self) -> tuple[QApplication, MainWindow]:
        app = _application()
        window = MainWindow()
        window.show()
        return app, window

    def test_three_exclusive_view_actions(self) -> None:
        app, window = self._window()
        try:
            actions = window._view_actions.actions()  # noqa: SLF001
            self.assertEqual(len(actions), 3)
            self.assertTrue(window._view_actions.isExclusive())  # noqa: SLF001
            self.assertEqual(
                {action.text() for action in actions},
                {"&LD6002 vitals", "LD&2450 tracking", "&Fusion"},
            )
            window.set_view_mode(ViewMode.FUSION)
            checked = [action for action in actions if action.isChecked()]
            self.assertEqual(len(checked), 1)
            self.assertEqual(str(checked[0].data()), ViewMode.FUSION.value)
        finally:
            window.close()
            app.processEvents()

    def test_switching_views_changes_pages(self) -> None:
        app, window = self._window()
        try:
            self.assertEqual(window._pages.count(), 3)  # noqa: SLF001
            for mode, index in (
                (ViewMode.LD6002, 0),
                (ViewMode.LD2450, 1),
                (ViewMode.FUSION, 2),
            ):
                window.set_view_mode(mode)
                self.assertIs(window.view, mode)
                self.assertEqual(window._pages.currentIndex(), index)
        finally:
            window.close()
            app.processEvents()

    def test_view_persists_in_qsettings(self) -> None:
        app, window = self._window()
        try:
            window.set_view_mode(ViewMode.FUSION)
        finally:
            window.close()
            app.processEvents()
        settings = QSettings("RuView", "RuViewVitals")
        self.assertEqual(str(settings.value("view")), ViewMode.FUSION.value)
        # A fresh window restores the persisted view.
        window2 = MainWindow()
        try:
            self.assertIs(window2.view, ViewMode.FUSION)
            self.assertEqual(window2._pages.currentIndex(), 2)  # noqa: SLF001
        finally:
            window2.close()
            app.processEvents()

    def test_disconnect_does_not_resurrect_or_reconnect(self) -> None:
        """Regression: a queued batch after Disconnect must not restart the link."""
        app, window = self._window()
        try:
            window.start_replay(BREATH_FIXTURE, speed=0.0, limit_frames=100)
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                app.processEvents()
                if window.model.heart.count() > 0:
                    break
                time.sleep(0.01)
            self.assertGreater(window.model.heart.count(), 0)

            window._on_disconnect_clicked()  # noqa: SLF001
            # Pump past the first backoff tick (0.5 s) plus margin.
            deadline = time.monotonic() + 1.5
            while time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)

            self.assertIs(window.state, LinkState.DISCONNECTED)
            self.assertTrue(window._user_stopped)  # noqa: SLF001
            self.assertEqual(window._sources, {})  # noqa: SLF001
            self.assertEqual(window._probes, {})  # noqa: SLF001
            for kind in (SourceKind.LD6002, SourceKind.RUVIEW):
                self.assertFalse(  # noqa: SLF001
                    window._retry_timers[kind].isActive()  # noqa: SLF001
                )
        finally:
            window.close()
            app.processEvents()

    def test_fusion_page_with_one_source_absent(self) -> None:
        """Fusion stays usable when only the LD2450 side has data."""
        app, window = self._window()
        try:
            window.set_view_mode(ViewMode.FUSION)
            self.assertEqual(window._pages.currentIndex(), 2)
            # speed=8 streams the 6 s capture in ~0.75 s of wall time, so the
            # fusion engine sees several distinct timestamps and its M-of-N
            # logic can confirm a track (a speed=0 replay yields one).
            window.start_replay(RUVIEW_FIXTURE, speed=8.0)
            deadline = time.monotonic() + TIME_BUDGET_S
            while time.monotonic() < deadline:
                app.processEvents()
                if window._fusion_map.point_count() >= 1:  # noqa: SLF001
                    break
                time.sleep(0.01)
            # A few more refresh ticks so the tiles/provenance labels settle.
            deadline = time.monotonic() + 0.3
            while time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            self.assertGreater(window.tracking.distance.count(), 0)
            # The vitals side is absent: its tiles stay dimmed.
            self.assertEqual(window._fusion_heart_tile.value(), "—")  # noqa: SLF001
            # The per-source indicator names both sensors.
            self.assertIn("LD2450", window._fusion_sources_label.text())  # noqa: SLF001
            self.assertIn("LD6002", window._fusion_sources_label.text())  # noqa: SLF001
            # LD2450 detections birth tracks on the fusion radar.
            self.assertGreaterEqual(window._fusion_map.point_count(), 1)  # noqa: SLF001
        finally:
            window.close()
            app.processEvents()

    def test_fusion_page_with_only_vitals(self) -> None:
        """Fusion stays usable when only the LD6002 side has data."""
        app, window = self._window()
        try:
            window.set_view_mode(ViewMode.FUSION)
            window.start_replay(BREATH_FIXTURE, speed=0.0, limit_frames=100)
            deadline = time.monotonic() + TIME_BUDGET_S
            while time.monotonic() < deadline:
                app.processEvents()
                if window.model.populated():
                    break
                time.sleep(0.01)
            # Let a few 100 ms refresh ticks run so the fusion tiles repaint.
            deadline = time.monotonic() + 0.3
            while time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            self.assertTrue(window.model.populated())
            self.assertNotEqual(window._fusion_heart_tile.value(), "—")  # noqa: SLF001
            # No LD2450 data: the radar stays empty and the vitals are UNASSIGNED.
            self.assertEqual(window._fusion_map.point_count(), 0)  # noqa: SLF001
            self.assertIn(  # noqa: SLF001
                "UNASSIGNED", window._fusion_prov_label.text()  # noqa: SLF001
            )
        finally:
            window.close()
            app.processEvents()


# --------------------------------------------------------------------------- #
# Replay link state and diagnostics auto-follow (regression coverage)
# --------------------------------------------------------------------------- #


class TestReplayLinkState(unittest.TestCase):
    """Regression: the pill must show a replay state, never DISCONNECTED."""

    def setUp(self) -> None:
        self._old_view = _snapshot_view_setting()
        QSettings("RuView", "RuViewVitals").remove("view")

    def tearDown(self) -> None:
        _restore_view_setting(self._old_view)

    @unittest.skipUnless(
        BREATH_FIXTURE.is_file(), f"capture fixture not found: {BREATH_FIXTURE}"
    )
    def test_replay_pill_stays_replay_until_disconnect(self) -> None:
        app = _application()
        window = MainWindow()
        window.show()
        try:
            window.start_replay(BREATH_FIXTURE, speed=0.0, limit_frames=100)
            deadline = time.monotonic() + TIME_BUDGET_S
            while time.monotonic() < deadline:
                app.processEvents()
                if window.model.heart.count() > 0:
                    break
                time.sleep(0.01)
            self.assertGreater(window.model.heart.count(), 0)
            # While the replay streams (and right after start) the pill must
            # never read DISCONNECTED.
            self.assertIs(window.state, LinkState.REPLAY)

            # Wait for the capture to finish (its worker removes itself).
            deadline = time.monotonic() + TIME_BUDGET_S
            while time.monotonic() < deadline:
                app.processEvents()
                if not window._sources:  # noqa: SLF001
                    break
                time.sleep(0.01)
            self.assertEqual(window._sources, {})  # noqa: SLF001
            # Data is still on screen: the pill stays in a replay state.
            self.assertIs(window.state, LinkState.REPLAY)

            # Disconnect is the way out of a replay.
            window._on_disconnect_clicked()  # noqa: SLF001
            app.processEvents()
            self.assertIs(window.state, LinkState.DISCONNECTED)
        finally:
            window.close()
            app.processEvents()


class TestDiagnosticsAutoFollow(unittest.TestCase):
    """Regression: diagnostics follow the source that actually has data."""

    def setUp(self) -> None:
        self._old_view = _snapshot_view_setting()
        QSettings("RuView", "RuViewVitals").remove("view")

    def tearDown(self) -> None:
        _restore_view_setting(self._old_view)

    @unittest.skipUnless(
        RUVIEW_FIXTURE.is_file(), f"RuView capture missing: {RUVIEW_FIXTURE}"
    )
    def test_diagnostics_follow_the_streaming_source(self) -> None:
        app = _application()
        window = MainWindow()
        window.show()
        try:
            window.start_replay(RUVIEW_FIXTURE, speed=0.0, limit_frames=40)
            deadline = time.monotonic() + TIME_BUDGET_S
            while time.monotonic() < deadline:
                app.processEvents()
                if window.tracking.distance.count() > 0:
                    break
                time.sleep(0.01)
            self.assertGreater(window.tracking.distance.count(), 0)
            # A few refresh ticks so the auto-follow and the combo sync run.
            deadline = time.monotonic() + 0.5
            while time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.01)
            self.assertIs(window._diag_kind, SourceKind.RUVIEW)  # noqa: SLF001
            self.assertEqual(  # noqa: SLF001
                window._diag_combo.currentData(), SourceKind.RUVIEW.value  # noqa: SLF001
            )
            # The pane shows the streaming source's bytes, not an empty LD6002.
            self.assertGreater(  # noqa: SLF001
                window._stats[SourceKind.RUVIEW].bytes_total, 0  # noqa: SLF001
            )
        finally:
            window.close()
            app.processEvents()
