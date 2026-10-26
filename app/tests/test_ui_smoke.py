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
    """The radar widget: dots, fixed coordinate readout, range + trail options."""

    def test_targets_drive_dots_and_readout(self) -> None:
        _application()
        from ruview_vitals.ui.widgets import RadarView

        radar = RadarView(8.0)
        radar.set_targets(((1000.0, 2000.0), (-500.0, 500.0), (0.0, 3000.0)))
        self.assertEqual(radar.point_count(), 3)
        first = radar.readout_text(0)
        self.assertIn("P1", first)
        self.assertIn("+1.00", first)
        self.assertIn("+2.00", first)
        self.assertIn("2.24", first)
        self.assertIn("3 targets", radar.info_label.text())

        radar.set_targets(((1000.0, 2000.0), (-500.0, 500.0), (0.0, 3000.0)))
        self.assertEqual(radar.point_count(), 3)

        radar.set_targets((), stale=True)
        self.assertEqual(radar.point_count(), 0)
        self.assertEqual(radar.info_label.text(), "stale")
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
            # No LD2450 data: the radar stays empty and the vitals are RANGE-ONLY.
            self.assertEqual(window._fusion_map.point_count(), 0)  # noqa: SLF001
            self.assertIn(  # noqa: SLF001
                "RANGE-ONLY", window._fusion_prov_label.text()  # noqa: SLF001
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
