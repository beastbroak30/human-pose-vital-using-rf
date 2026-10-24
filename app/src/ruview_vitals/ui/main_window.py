"""The RuView Vitals main window.

Layout
------
* **Connection bar** -- port, baud, connect/disconnect, link-state pill.
* **KPI row** -- heart, breath, distance, target status.
* **Charts** -- three stacked 60 s plots (heart / breath / distance).
* **Diagnostics** -- byte and frame rates, checksum errors, last frame type,
  the last 64 bytes and the module text log.

Threading
---------
The window owns no I/O. A :class:`~ruview_vitals.serial_worker.StreamSource`
(a live port or a fixture replay) runs in its own thread and delivers frames
through queued Qt signals. Everything the GUI draws is refreshed by a single
100 ms timer, so a burst of frames can never stall the event loop.
"""

from __future__ import annotations

import time
from enum import Enum
from pathlib import Path
from typing import Final

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ruview_vitals import detect
from ruview_vitals.model import STALE_AFTER_S, WINDOW_S, StatusModel, TrackingModel
from ruview_vitals.replay import RuViewReplayWorker, make_replay_worker
from ruview_vitals.serial_worker import (
    BaudProbeThread,
    FrameBatch,
    RuViewBatch,
    RuViewWorker,
    SerialWorker,
    StreamSource,
    WorkerStats,
)
from ruview_vitals.ui.theme import (
    BREATH_COLOR,
    DISTANCE_COLOR,
    HEART_COLOR,
)
from ruview_vitals.ui.widgets import ChartPanel, KpiTile, RadarView, StatePill

__all__ = ["LinkState", "SourceKind", "MainWindow"]

#: Reconnect backoff in seconds; the last entry is the cap.
BACKOFF_S: Final[tuple[float, ...]] = (0.5, 1.0, 2.0, 4.0, 5.0)

#: Baud rates offered in the dropdown.
BAUD_CHOICES: Final[tuple[int, ...]] = (115200, 1382400, 460800, 921600)

#: Refresh interval of the port list (ms).
PORT_REFRESH_MS: Final[int] = 2500

#: Ports whose chip family can actually carry the radar stream. Bluetooth and
#: other virtual COM ports are listed but never auto-selected: probing baud on
#: them just times out and confuses the user.
RADAR_PORT_TAGS: Final[frozenset[str]] = frozenset(
    {"FTDI", "CP210x", "CH340", "Espressif", "USB"}
)

#: Interval of the single GUI redraw timer (ms).
REDRAW_MS: Final[int] = 100

#: Maximum number of lines kept in the module text log.
LOG_LINES: Final[int] = 400

#: A screenshot is only taken once this much stream time has been replayed,
#: so the charts show a real trace instead of a single sample.
CAPTURE_MIN_STREAM_S: Final[float] = 15.0

#: The link is declared DEGRADED when no valid frame arrived for this long
#: after the port was opened (a wrong baud rate produces exactly that).
NO_DATA_TIMEOUT_S: Final[float] = 5.0


class LinkState(str, Enum):
    """The link state machine."""

    DISCONNECTED = "DISCONNECTED"
    SCANNING = "SCANNING"
    CONNECTING = "CONNECTING"
    PROBING_BAUD = "PROBING_BAUD"
    STREAMING = "STREAMING"
    DEGRADED = "DEGRADED"
    RECONNECTING = "RECONNECTING"


class SourceKind(str, Enum):
    """Which sensor/transport the connection bar should use."""

    AUTO = "auto"
    LD6002 = "ld6002"
    RUVIEW = "ruview"


class MainWindow(QMainWindow):
    """The application window."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("RuView — LD6002 vitals / LD2450 tracking radar console")
        self.resize(1280, 800)
        self.setMinimumSize(1024, 640)

        self._settings = QSettings("RuView", "RuViewVitals")
        self._model = StatusModel()
        self._tracking = TrackingModel()
        self._mode = SourceKind.LD6002
        self._state = LinkState.DISCONNECTED
        self._source: StreamSource | RuViewWorker | None = None
        self._probe: BaudProbeThread | None = None
        self._stats = WorkerStats.empty()
        self._hex_tail = bytearray()
        self._hex_text = ""
        self._closing = False
        self._retry_attempt = 0
        self._replay_mode = False
        self._populated_since: float | None = None
        self._last_frame_wall = time.monotonic()
        self._last_port = ""

        self._build_ui()
        self._build_menus()
        self.target_map.range_changed.connect(self._on_radar_range_changed)
        self.target_map.trails_changed.connect(self._on_radar_trails_changed)
        self._restore_settings()
        self._refresh_ports()

        self._redraw_timer = QTimer(self)
        self._redraw_timer.setInterval(REDRAW_MS)
        self._redraw_timer.timeout.connect(self._refresh)
        self._redraw_timer.start()

        self._port_timer = QTimer(self)
        self._port_timer.setInterval(PORT_REFRESH_MS)
        self._port_timer.timeout.connect(self._refresh_ports)
        self._port_timer.start()

        self._retry_timer = QTimer(self)
        self._retry_timer.setSingleShot(True)
        self._retry_timer.timeout.connect(self._on_retry_timeout)

        self._set_state(LinkState.DISCONNECTED, "idle")

    # ------------------------------------------------------------------ #
    # Construction
    # ------------------------------------------------------------------ #

    def _build_ui(self) -> None:
        central = QWidget(self)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(10, 10, 10, 10)
        outer.setSpacing(8)

        outer.addWidget(self._build_connection_bar())

        splitter = QSplitter(Qt.Horizontal, central)
        splitter.setChildrenCollapsible(False)
        splitter.addWidget(self._build_left_column())
        splitter.addWidget(self._build_diagnostics())
        splitter.setStretchFactor(0, 4)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([940, 340])
        outer.addWidget(splitter, 1)

        self.setCentralWidget(central)

    def _build_connection_bar(self) -> QFrame:
        bar = QFrame()
        bar.setObjectName("ConnectionBar")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        layout.addWidget(QLabel("Port"))
        self._port_combo = QComboBox()
        self._port_combo.setMinimumWidth(260)
        self._port_combo.setToolTip("Serial port of the HLK-LD6002")
        layout.addWidget(self._port_combo)

        refresh_button = QPushButton("Refresh")
        refresh_button.setToolTip("Re-scan the serial ports")
        refresh_button.clicked.connect(self._refresh_ports)
        layout.addWidget(refresh_button)

        layout.addSpacing(12)
        layout.addWidget(QLabel("Baud"))
        self._baud_combo = QComboBox()
        for baud in BAUD_CHOICES:
            self._baud_combo.addItem(str(baud), baud)
        self._baud_combo.setCurrentIndex(self._baud_combo.findData(115200))
        self._baud_combo.setToolTip("UART speed — the LD6002 runs at 115200 8N1")
        layout.addWidget(self._baud_combo)

        self._autodetect = QCheckBox("Auto-detect baud")
        self._autodetect.setToolTip(
            "Probe 115200 and 1382400 and keep the one that yields valid frames"
        )
        layout.addWidget(self._autodetect)

        layout.addSpacing(12)
        layout.addWidget(QLabel("Source"))
        self._kind_combo = QComboBox()
        self._kind_combo.addItem("Auto", SourceKind.AUTO.value)
        self._kind_combo.addItem("LD6002 (vitals)", SourceKind.LD6002.value)
        self._kind_combo.addItem("RuView node (LD2450)", SourceKind.RUVIEW.value)
        self._kind_combo.setToolTip(
            "Auto: Espressif USB (303A) is a RuView node, anything else is LD6002"
        )
        layout.addWidget(self._kind_combo)

        layout.addStretch(1)

        self._connect_button = QPushButton("Connect")
        self._connect_button.setObjectName("Primary")
        self._connect_button.clicked.connect(self._on_connect_clicked)
        layout.addWidget(self._connect_button)

        self._disconnect_button = QPushButton("Disconnect")
        self._disconnect_button.clicked.connect(self._on_disconnect_clicked)
        layout.addWidget(self._disconnect_button)

        self._pill = StatePill(LinkState.DISCONNECTED.value)
        layout.addWidget(self._pill)

        self._status_label = QLabel("idle")
        self._status_label.setObjectName("StatusText")
        self._status_label.setMinimumWidth(180)
        layout.addWidget(self._status_label)
        return bar

    def _build_left_column(self) -> QWidget:
        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_vitals_page())
        self._pages.addWidget(self._build_tracking_page())
        return self._pages

    def _build_vitals_page(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self.heart_tile = KpiTile("Heart", "bpm")
        self.breath_tile = KpiTile("Breath", "rpm")
        self.distance_tile = KpiTile("Distance", "cm")
        self.status_tile = KpiTile("Status", "")
        for tile in (self.heart_tile, self.breath_tile, self.distance_tile, self.status_tile):
            kpi_row.addWidget(tile)
        layout.addLayout(kpi_row)

        self.heart_chart = ChartPanel(
            "Heart rate", "bpm", (40.0, 180.0), HEART_COLOR, WINDOW_S
        )
        self.breath_chart = ChartPanel(
            "Breath rate", "rpm", (0.0, 40.0), BREATH_COLOR, WINDOW_S
        )
        self.distance_chart = ChartPanel(
            "Distance", "cm", (0.0, 150.0), DISTANCE_COLOR, WINDOW_S
        )
        for chart in (self.heart_chart, self.breath_chart, self.distance_chart):
            chart.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
            layout.addWidget(chart, 1)
        return column

    def _build_tracking_page(self) -> QWidget:
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self.targets_tile = KpiTile("Targets", "")
        self.nearest_tile = KpiTile("Nearest", "cm")
        self.presence_tile = KpiTile("Presence", "")
        self.motion_tile = KpiTile("Motion", "")
        for tile in (
            self.targets_tile,
            self.nearest_tile,
            self.presence_tile,
            self.motion_tile,
        ):
            kpi_row.addWidget(tile)
        layout.addLayout(kpi_row)

        self.tracking_distance_chart = ChartPanel(
            "Nearest distance", "cm", (0.0, 800.0), DISTANCE_COLOR, WINDOW_S
        )
        self.tracking_distance_chart.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )
        layout.addWidget(self.tracking_distance_chart, 1)

        self.target_map = RadarView(8.0, DISTANCE_COLOR)
        self.target_map.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.target_map, 2)
        return column

    def _build_diagnostics(self) -> QWidget:
        panel = QWidget()
        panel.setMinimumWidth(300)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        stats_box = QGroupBox("Link diagnostics")
        stats_form = QFormLayout(stats_box)
        stats_form.setLabelAlignment(Qt.AlignLeft)
        stats_form.setSpacing(4)
        self._stat_labels: dict[str, QLabel] = {}

        def add_row(key: str, caption: str) -> None:
            value = QLabel("—")
            value.setObjectName("DiagValue")
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            stats_form.addRow(caption, value)
            self._stat_labels[key] = value

        add_row("rate_bytes", "Bytes/s")
        add_row("rate_frames", "Frames/s")
        add_row("bad", "Bad checksums")
        add_row("dropped", "Dropped bytes")
        add_row("type", "Last TYPE")
        add_row("frames", "Total frames")
        add_row("bytes", "Total bytes")
        layout.addWidget(stats_box)

        hex_box = QGroupBox("Last 64 bytes")
        hex_layout = QVBoxLayout(hex_box)
        self._hex_view = QPlainTextEdit()
        self._hex_view.setReadOnly(True)
        self._hex_view.setMaximumBlockCount(8)
        self._hex_view.setFixedHeight(104)
        hex_layout.addWidget(self._hex_view)
        layout.addWidget(hex_box)

        log_box = QGroupBox("Module text log")
        log_layout = QVBoxLayout(log_box)
        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setMaximumBlockCount(LOG_LINES)
        log_layout.addWidget(self._log_view, 1)

        buttons = QHBoxLayout()
        copy_button = QPushButton("Copy diagnostics")
        copy_button.setToolTip("Copy the counters, the hex tail and the module log")
        copy_button.clicked.connect(self._copy_diagnostics)
        buttons.addWidget(copy_button)
        clear_button = QPushButton("Clear log")
        clear_button.clicked.connect(self._log_view.clear)
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        log_layout.addLayout(buttons)
        layout.addWidget(log_box, 1)
        return panel

    def _build_menus(self) -> None:
        menubar = self.menuBar()

        file_menu = menubar.addMenu("&File")
        connect_action = QAction("&Connect", self)
        connect_action.setShortcut(QKeySequence("Ctrl+O"))
        connect_action.triggered.connect(self._on_connect_clicked)
        file_menu.addAction(connect_action)

        disconnect_action = QAction("&Disconnect", self)
        disconnect_action.setShortcut(QKeySequence("Ctrl+D"))
        disconnect_action.triggered.connect(self._on_disconnect_clicked)
        file_menu.addAction(disconnect_action)
        file_menu.addSeparator()
        quit_action = QAction("E&xit", self)
        quit_action.setShortcut(QKeySequence("Ctrl+Q"))
        quit_action.triggered.connect(self.close)
        file_menu.addAction(quit_action)

        view_menu = menubar.addMenu("&View")
        clear_action = QAction("Clear &module log", self)
        clear_action.triggered.connect(self._log_view.clear)
        view_menu.addAction(clear_action)

        radar_menu = menubar.addMenu("&Radar")
        self._range_actions = QActionGroup(self)
        self._range_actions.setExclusive(True)
        for metres in (2.0, 4.0, 6.0, 8.0):
            action = QAction(f"{metres:g} m range", self)
            action.setCheckable(True)
            action.setData(metres)
            action.triggered.connect(self._on_range_action)
            self._range_actions.addAction(action)
            radar_menu.addAction(action)
        radar_menu.addSeparator()
        self._trails_action = QAction("Show target &trails", self)
        self._trails_action.setCheckable(True)
        self._trails_action.setToolTip(
            "Draw a short track behind each target so movement is easier to read"
        )
        self._trails_action.toggled.connect(self._on_trails_action)
        radar_menu.addAction(self._trails_action)

        help_menu = menubar.addMenu("&Help")
        quick = QAction("&Quick Start", self)
        quick.triggered.connect(self._show_quick_start)
        help_menu.addAction(quick)
        trouble = QAction("&Troubleshooting", self)
        trouble.triggered.connect(self._show_troubleshooting)
        help_menu.addAction(trouble)
        about = QAction("&About", self)
        about.triggered.connect(self._show_about)
        help_menu.addAction(about)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    @property
    def model(self) -> StatusModel:
        """The live model (samples, status, module messages)."""
        return self._model

    @property
    def state(self) -> LinkState:
        """The current link state."""
        return self._state

    @property
    def charts(self) -> tuple[ChartPanel, ChartPanel, ChartPanel]:
        """The three vitals chart panels (heart, breath, distance)."""
        return (self.heart_chart, self.breath_chart, self.distance_chart)

    @property
    def tracking(self) -> TrackingModel:
        """The LD2450 tracking model (distance, targets, presence)."""
        return self._tracking

    @property
    def mode(self) -> SourceKind:
        """Which page/source is active."""
        return self._mode

    def select_port(self, device: str) -> bool:
        """Select ``device`` in the port dropdown (``False`` when unknown)."""
        index = self._port_combo.findData(device)
        if index < 0:
            return False
        self._port_combo.setCurrentIndex(index)
        return True

    def select_baud(self, baud: int) -> bool:
        """Select ``baud`` in the baud dropdown (``False`` when unknown)."""
        index = self._baud_combo.findData(int(baud))
        if index < 0:
            return False
        self._baud_combo.setCurrentIndex(index)
        return True

    def set_radar_range(self, metres: float) -> None:
        """Set the radar display radius in metres (clamped to 2-8 m)."""
        self.target_map.set_range_m(metres)
        self._sync_radar_actions()

    def radar_range(self) -> float:
        """The current radar display radius in metres."""
        return self.target_map.range_m()

    def set_radar_trails(self, enabled: bool) -> None:
        """Enable or disable the short target trails on the radar."""
        self.target_map.set_trails(enabled)
        self._trails_action.setChecked(self.target_map.trails_enabled())

    def start_replay(
        self, path: str | Path, speed: float = 1.0, limit_frames: int | None = None
    ) -> None:
        """Replay a capture file instead of opening a serial port."""
        self._stop_source()
        self._stop_probe()
        self._retry_timer.stop()
        self._model.reset()
        self._tracking.reset()
        self._hex_tail.clear()
        self._replay_mode = True
        self._retry_attempt = 0
        self._set_state(LinkState.CONNECTING, f"replay {Path(path).name}")
        worker = make_replay_worker(path, speed=speed, limit_frames=limit_frames)
        self._apply_mode(
            SourceKind.RUVIEW
            if isinstance(worker, RuViewReplayWorker)
            else SourceKind.LD6002
        )
        self._attach_source(worker)

    def start_serial(self, port: str, baud: int) -> None:
        """Open a live serial port."""
        self._stop_source()
        self._stop_probe()
        self._retry_timer.stop()
        self._model.reset()
        self._tracking.reset()
        self._hex_tail.clear()
        self._replay_mode = False
        self._retry_attempt = 0
        self._set_state(LinkState.CONNECTING, f"opening {port}")
        self._spawn_serial(port, baud)

    def capture_ready(self) -> bool:
        """``True`` when the window holds enough data for a screenshot.

        While a capture is still replaying the shot is postponed until a
        target is actually present (all three values non-zero) and enough of
        the capture has been replayed -- a capture whose last seconds show an
        empty room would otherwise print three greyed-out tiles.
        """
        if self._mode is SourceKind.RUVIEW:
            return self._capture_ready_tracking()
        model = self._model
        if not model.populated():
            return False
        values = []
        for series in (model.heart, model.breath, model.distance):
            sample = series.latest()
            if sample is None:
                return False
            values.append(sample.value)
        source = self._source
        if self._replay_mode:
            if source is None or not source.isRunning():
                # The replay is over -- shoot whatever is on screen.
                return True
            if any(value <= 0.0 for value in values):
                return False
            return (model.last_ts() or 0.0) >= CAPTURE_MIN_STREAM_S
        if self._populated_since is None:
            return False
        # Live: wait for the same amount of stream time as a replay, otherwise
        # the PNG shows three single-pixel dashes instead of a trace.
        return (model.last_ts() or 0.0) >= CAPTURE_MIN_STREAM_S

    def _capture_ready_tracking(self) -> bool:
        latest = self._tracking.latest
        if latest is None:
            return False
        samples = self._tracking.distance.count()
        source = self._source
        if self._replay_mode and (source is None or not source.isRunning()):
            return samples >= 5
        if latest.n_targets == 0:
            return False
        # ``latest.ts`` is a monotonic clock in live mode, so age the data by
        # wall clock instead -- a two-second trace is not worth a screenshot.
        if self._populated_since is None:
            return False
        return (
            time.monotonic() - self._populated_since >= 5.0
            and samples >= 20
        )

    def stop_source(self) -> None:
        """Stop the running source and the probe (public wrapper)."""
        self._stop_source()
        self._stop_probe()

    # ------------------------------------------------------------------ #
    # Link control
    # ------------------------------------------------------------------ #

    def _selected_port(self) -> str:
        device = self._port_combo.currentData()
        if device:
            return str(device)
        return self._port_combo.currentText().strip()

    def _selected_baud(self) -> int:
        data = self._baud_combo.currentData()
        try:
            return int(data)
        except (TypeError, ValueError):
            return 115200

    def _on_connect_clicked(self) -> None:
        if self._state in (
            LinkState.CONNECTING,
            LinkState.PROBING_BAUD,
            LinkState.STREAMING,
            LinkState.RECONNECTING,
        ):
            return
        self._retry_timer.stop()
        self._retry_attempt = 0
        self._model.reset()
        self._hex_tail.clear()
        self._replay_mode = False
        self._set_state(LinkState.SCANNING, "scanning ports")
        self._refresh_ports()
        port = self._selected_port()
        if not port:
            self._set_state(LinkState.DISCONNECTED, "no serial port selected")
            self._append_log("no serial port selected")
            return
        self._start_link(port)

    def _on_disconnect_clicked(self) -> None:
        self._retry_timer.stop()
        self._stop_source()
        self._stop_probe()
        self._set_state(LinkState.DISCONNECTED, "disconnected")

    def _start_link(self, port: str) -> None:
        """Open (or re-open) the link to ``port``."""
        self._set_state(LinkState.CONNECTING, f"opening {port}")
        if self._autodetect.isChecked():
            self._set_state(LinkState.PROBING_BAUD, f"probing {port}")
            probe = BaudProbeThread(port)
            self._probe = probe
            probe.result.connect(self._on_probe_result)
            probe.failed.connect(self._on_probe_failed)
            probe.finished.connect(self._on_probe_finished)
            probe.start()
            return
        self._spawn_serial(port, self._selected_baud())

    def _resolve_mode(self, port: str) -> SourceKind:
        """Which source the selected port speaks (combo, then USB VID)."""
        data = self._kind_combo.currentData()
        if data == SourceKind.RUVIEW.value:
            return SourceKind.RUVIEW
        if data == SourceKind.LD6002.value:
            return SourceKind.LD6002
        try:
            for info in detect.list_ports():
                if info.device == port and info.vid == 0x303A:
                    return SourceKind.RUVIEW
        except Exception:  # pragma: no cover - enumeration must not break a link
            pass
        return SourceKind.LD6002

    def _apply_mode(self, mode: SourceKind) -> None:
        """Swap the visible page and reset the per-source timers."""
        self._mode = mode
        self._pages.setCurrentIndex(1 if mode is SourceKind.RUVIEW else 0)
        self._last_frame_wall = time.monotonic()
        self._populated_since = None

    def _spawn_serial(self, port: str, baud: int) -> None:
        self._stop_source()
        mode = self._resolve_mode(port)
        self._apply_mode(mode)
        if mode is SourceKind.RUVIEW:
            worker: StreamSource | RuViewWorker = RuViewWorker(port)
        else:
            worker = SerialWorker(port, baud)
        self._attach_source(worker)

    def _attach_source(self, worker: StreamSource | RuViewWorker) -> None:
        self._source = worker
        self._last_frame_wall = time.monotonic()
        worker.frames.connect(self._on_frames)
        worker.error.connect(self._on_source_error)
        worker.stats.connect(self._on_stats)
        worker.opened.connect(self._on_source_opened)
        worker.finished.connect(self._on_source_finished)
        worker.start()

    def _stop_source(self) -> None:
        """Stop the running source deterministically (no dangling QThread)."""
        source = self._source
        self._source = None
        if source is None:
            return
        source.shutdown()
        source.deleteLater()

    def _stop_probe(self) -> None:
        probe = self._probe
        self._probe = None
        if probe is None:
            return
        probe.requestInterruption()
        if probe.isRunning():
            probe.wait(2000)
        probe.deleteLater()

    # -- source signals ---------------------------------------------------- #

    def _on_source_opened(self, text: str) -> None:
        self._append_log(f"opened {text}")

    def _on_frames(self, batch: object) -> None:
        if isinstance(batch, RuViewBatch):
            self._on_ruview_frames(batch)
            return
        if isinstance(batch, FrameBatch):
            self._on_ld6002_frames(batch)

    def _on_ruview_frames(self, batch: RuViewBatch) -> None:
        if self._closing:
            return
        wall = time.monotonic()
        self._last_frame_wall = wall
        self._tracking.ingest(batch.packets, ts=batch.ts, wall=wall)
        if batch.raw:
            self._hex_tail.extend(batch.raw)
            if len(self._hex_tail) > 64:
                del self._hex_tail[:-64]
        if self._state is not LinkState.STREAMING and batch.packets:
            self._retry_attempt = 0
            self._retry_timer.stop()
            self._set_state(LinkState.STREAMING, "tracking live")
        if self._tracking.latest is not None and self._populated_since is None:
            self._populated_since = wall

    def _on_ld6002_frames(self, batch: FrameBatch) -> None:
        if self._closing:
            return
        wall = time.monotonic()
        self._last_frame_wall = wall
        self._model.ingest(batch.frames, ts=batch.ts, wall=wall)
        if batch.raw:
            self._hex_tail.extend(batch.raw)
            if len(self._hex_tail) > 64:
                del self._hex_tail[:-64]
        for _wall, text in self._model.drain_messages():
            self._append_log(text)
        if self._state is not LinkState.STREAMING and self._model.frames_seen:
            self._retry_attempt = 0
            self._retry_timer.stop()
            self._set_state(LinkState.STREAMING, "live data")
        if self._model.populated() and self._populated_since is None:
            self._populated_since = wall

    def _on_stats(self, stats: WorkerStats) -> None:
        self._stats = stats

    def _on_source_error(self, message: str) -> None:
        self._append_log(message)
        if self._closing:
            return
        if self._replay_mode:
            # A capture file cannot be retried -- there is nothing to reconnect.
            self._set_state(LinkState.DISCONNECTED, message)
            return
        self._set_state(LinkState.DEGRADED, message)
        self._schedule_retry()

    def _on_source_finished(self) -> None:
        source = self._source
        if source is not None and source is self.sender():
            self._source = None
            source.deleteLater()
        if self._closing:
            return
        if self._replay_mode:
            # The capture ended normally -- keep the last data on screen.
            self._append_log("replay finished")
            return
        if self._state in (LinkState.DEGRADED, LinkState.DISCONNECTED):
            return
        self._set_state(LinkState.DEGRADED, "stream ended")
        self._schedule_retry()

    # -- baud probe -------------------------------------------------------- #

    def _on_probe_result(self, baud: int) -> None:
        index = self._baud_combo.findData(int(baud))
        if index >= 0:
            self._baud_combo.setCurrentIndex(index)
        self._append_log(f"baud probe: {baud} baud works")
        self._set_state(LinkState.CONNECTING, f"{self._selected_port()} @ {baud}")
        self._spawn_serial(self._selected_port(), int(baud))

    def _on_probe_failed(self, message: str) -> None:
        self._append_log(message)
        if self._closing:
            return
        if self._replay_mode:
            self._set_state(LinkState.DISCONNECTED, message)
            return
        self._set_state(LinkState.DEGRADED, message)
        self._schedule_retry()

    def _on_probe_finished(self) -> None:
        probe = self._probe
        if probe is not None and probe is self.sender():
            self._probe = None
            probe.deleteLater()

    # -- reconnect --------------------------------------------------------- #

    def _schedule_retry(self) -> None:
        if self._closing or self._replay_mode:
            return
        if self._state is LinkState.DISCONNECTED:
            return
        delay = BACKOFF_S[min(self._retry_attempt, len(BACKOFF_S) - 1)]
        self._retry_attempt += 1
        self._retry_timer.start(int(delay * 1000))
        self._set_state(LinkState.DEGRADED, f"retry in {delay:.1f} s")

    def _on_retry_timeout(self) -> None:
        port = self._selected_port()
        if not port:
            self._set_state(LinkState.DISCONNECTED, "no serial port selected")
            return
        self._set_state(LinkState.RECONNECTING, f"reconnecting to {port}")
        self._start_link(port)

    # ------------------------------------------------------------------ #
    # Refresh (100 ms timer)
    # ------------------------------------------------------------------ #

    def _refresh(self) -> None:
        now = time.monotonic()
        self._model.prune()
        self._tracking.distance.prune()
        self._check_link_health(now)
        if self._mode is SourceKind.RUVIEW:
            self._update_tracking_tiles(now)
            self._update_tracking_views()
        else:
            self._update_tiles(now)
            self._update_charts()
        self._update_diagnostics()

    def _check_link_health(self, now: float) -> None:
        """Declare the link DEGRADED when the port stays silent."""
        if self._state is not LinkState.CONNECTING:
            return
        if (now - self._last_frame_wall) < NO_DATA_TIMEOUT_S:
            return
        message = f"no valid frames for {NO_DATA_TIMEOUT_S:.0f} s"
        self._append_log(message)
        self._set_state(LinkState.DEGRADED, message)
        self._schedule_retry()

    def _series_state(
        self, series, now: float, empty: bool, decimals: int
    ) -> tuple[str, bool, float | None]:
        """``(text, dimmed, age)`` for one KPI series."""
        sample = series.latest()
        if sample is None:
            return "—", True, None
        age = now - sample.wall
        if age > STALE_AFTER_S:
            return "—", True, age
        if empty and sample.value == 0:
            return "—", True, age
        return f"{sample.value:.{decimals}f}", False, age

    def _update_tiles(self, now: float) -> None:
        empty = self._model.is_empty()

        text, dim, age = self._series_state(self._model.heart, now, empty, 1)
        self.heart_tile.set_value(text, "bpm")
        self.heart_tile.set_dimmed(dim)
        self.heart_tile.set_subtitle(self._age_text(age))

        text, dim, age = self._series_state(self._model.breath, now, empty, 1)
        self.breath_tile.set_value(text, "rpm")
        self.breath_tile.set_dimmed(dim)
        self.breath_tile.set_subtitle(self._age_text(age))

        text, dim, age = self._series_state(self._model.distance, now, empty, 1)
        self.distance_tile.set_value(text, "cm")
        self.distance_tile.set_dimmed(dim)
        self.distance_tile.set_subtitle(self._age_text(age))

        status_age = None
        if self._model.status_wall is not None:
            status_age = now - self._model.status_wall
        status_stale = status_age is None or status_age > STALE_AFTER_S
        self.status_tile.set_value(
            "—" if status_stale else self._model.status_label(), ""
        )
        self.status_tile.set_dimmed(status_stale)
        self.status_tile.set_subtitle(self._age_text(status_age))

    def _age_text(self, age: float | None) -> str:
        if age is None:
            return "no data"
        if age > STALE_AFTER_S:
            return f"stale ({age:.1f} s)"
        return f"{age:.1f} s ago"

    def _update_charts(self) -> None:
        t_max = self._model.last_ts()
        if t_max is None:
            t_max = 0.0
        for chart, series in (
            (self.heart_chart, self._model.heart),
            (self.breath_chart, self._model.breath),
            (self.distance_chart, self._model.distance),
        ):
            xs, ys = series.arrays()
            chart.set_data(xs, ys, t_max)
            chart.set_window(t_max)

    def _update_tracking_tiles(self, now: float) -> None:
        latest = self._tracking.latest
        age = self._tracking.age(now)
        dim = self._tracking.stale(now) or latest is None
        age_text = self._age_text(age)

        if latest is None:
            values = ("—", "—", "—", "—")
        else:
            values = (
                str(latest.n_targets),
                f"{latest.distance_cm:.1f}" if latest.n_targets else "—",
                "yes" if latest.presence else "no",
                "yes" if latest.motion else "no",
            )

        for tile, text, unit in (
            (self.targets_tile, values[0], ""),
            (self.nearest_tile, values[1], "cm"),
            (self.presence_tile, values[2], ""),
            (self.motion_tile, values[3], ""),
        ):
            tile.set_value(text, unit)
            tile.set_dimmed(dim)
            tile.set_subtitle(age_text)

    def _update_tracking_views(self) -> None:
        latest = self._tracking.latest
        t_max = latest.ts if latest is not None else 0.0
        xs, ys = self._tracking.distance.arrays()
        self.tracking_distance_chart.set_data(xs, ys, t_max)
        self.tracking_distance_chart.set_window(t_max)
        self.target_map.set_targets(
            latest.targets if latest is not None else (),
            stale=self._tracking.stale(),
        )

    def _update_diagnostics(self) -> None:
        stats = self._stats
        values = {
            "rate_bytes": f"{stats.bytes_per_sec:.1f}",
            "rate_frames": f"{stats.frames_per_sec:.1f}",
            "bad": str(stats.bad_checksums),
            "dropped": str(stats.dropped_bytes),
            "type": stats.last_type_hex or "—",
            "frames": str(stats.frames_total),
            "bytes": str(stats.bytes_total),
        }
        for key, label in self._stat_labels.items():
            text = values[key]
            if label.text() != text:
                label.setText(text)
        # Re-formatting the hex dump 10x/s is pure waste when no bytes arrived.
        hex_text = self._format_hex(bytes(self._hex_tail))
        if hex_text != self._hex_text:
            self._hex_text = hex_text
            self._hex_view.setPlainText(hex_text)

    @staticmethod
    def _format_hex(data: bytes) -> str:
        lines = []
        for offset in range(0, len(data), 16):
            chunk = data[offset : offset + 16]
            hex_part = " ".join(f"{byte:02X}" for byte in chunk)
            text_part = "".join(
                chr(byte) if 32 <= byte < 127 else "." for byte in chunk
            )
            lines.append(f"{offset:04X}  {hex_part:<47}  {text_part}")
        return "\n".join(lines)

    def _append_log(self, text: str) -> None:
        stamp = time.strftime("%H:%M:%S")
        self._log_view.appendPlainText(f"{stamp}  {text}")

    def _copy_diagnostics(self) -> None:
        from PySide6.QtWidgets import QApplication

        clipboard = QApplication.clipboard()
        if clipboard is not None:
            clipboard.setText(self._diagnostics_text())
        self._append_log("diagnostics copied to the clipboard")

    def _diagnostics_text(self) -> str:
        stats = self._stats
        lines = [
            "RuView Vitals diagnostics",
            f"generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"state: {self._state.value}",
            f"port: {self._selected_port()} @ {self._selected_baud()}",
            f"bytes/s: {stats.bytes_per_sec:.1f}",
            f"frames/s: {stats.frames_per_sec:.1f}",
            f"bad checksums: {stats.bad_checksums}",
            f"dropped bytes: {stats.dropped_bytes}",
            f"buffered bytes: {stats.buffered_bytes}",
            f"last type: {stats.last_type_hex or '-'}",
            f"total bytes: {stats.bytes_total}",
            f"total frames: {stats.frames_total}",
            "",
            "--- last 64 bytes ---",
            self._format_hex(bytes(self._hex_tail)),
            "",
            "--- module log ---",
            self._log_view.toPlainText(),
        ]
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Settings, state and teardown
    # ------------------------------------------------------------------ #

    def _set_state(self, state: LinkState, detail: str = "") -> None:
        self._state = state
        self._pill.set_state(state.value)
        if detail:
            self._status_label.setText(detail)
        busy = state in (
            LinkState.CONNECTING,
            LinkState.PROBING_BAUD,
            LinkState.STREAMING,
            LinkState.RECONNECTING,
        )
        self._connect_button.setEnabled(not busy)
        self._disconnect_button.setEnabled(busy or state is LinkState.DEGRADED)
        editable = state in (
            LinkState.DISCONNECTED,
            LinkState.DEGRADED,
            LinkState.SCANNING,
        )
        self._port_combo.setEnabled(editable)
        self._baud_combo.setEnabled(editable)
        self._autodetect.setEnabled(editable)
        self._kind_combo.setEnabled(editable)

    def _on_range_action(self, checked: bool) -> None:
        action = self.sender()
        if not checked or action is None:
            return
        self.target_map.set_range_m(float(action.data()))

    def _on_trails_action(self, checked: bool) -> None:
        self.target_map.set_trails(checked)

    def _on_radar_range_changed(self, _metres: float) -> None:
        self._sync_radar_actions()

    def _on_radar_trails_changed(self, enabled: bool) -> None:
        self._trails_action.setChecked(bool(enabled))

    def _sync_radar_actions(self) -> None:
        current = self.target_map.range_m()
        for action in self._range_actions.actions():
            action.setChecked(float(action.data()) == current)
        self._trails_action.setChecked(self.target_map.trails_enabled())

    def _refresh_ports(self) -> None:
        if self._closing:
            return
        if self._state not in (
            LinkState.DISCONNECTED,
            LinkState.SCANNING,
            LinkState.DEGRADED,
            LinkState.RECONNECTING,
        ):
            return
        try:
            ports = detect.list_ports()
        except Exception as exc:  # pragma: no cover - defensive
            self._append_log(f"port enumeration failed: {exc}")
            return
        current = self._port_combo.currentData() or self._last_port
        self._port_combo.blockSignals(True)
        self._port_combo.clear()
        for port in ports:
            self._port_combo.addItem(port.label, port.device)
        index = self._port_combo.findData(current)
        if 0 <= index < len(ports) and ports[index].tag not in RADAR_PORT_TAGS:
            # A remembered Bluetooth/virtual port is never restored silently:
            # it cannot carry the radar stream, so fall through to the
            # USB-UART preference below.
            index = -1
        if index < 0:
            # First run, or the remembered port is gone: prefer a real USB-UART
            # bridge over the Bluetooth/virtual ports that Windows enumerates
            # first. They never carry the radar stream.
            index = next(
                (i for i, port in enumerate(ports) if port.tag in RADAR_PORT_TAGS),
                -1,
            )
        if index >= 0:
            self._port_combo.setCurrentIndex(index)
        self._port_combo.blockSignals(False)

    def _restore_settings(self) -> None:
        geometry = self._settings.value("geometry")
        if isinstance(geometry, (QByteArray, bytes, bytearray)):
            self.restoreGeometry(geometry)
        baud = self._settings.value("baud", 115200, type=int)
        index = self._baud_combo.findData(int(baud))
        if index >= 0:
            self._baud_combo.setCurrentIndex(index)
        self._autodetect.setChecked(self._settings.value("autodetect", False, type=bool))
        kind = str(self._settings.value("source", SourceKind.AUTO.value, type=str))
        kind_index = self._kind_combo.findData(kind)
        if kind_index >= 0:
            self._kind_combo.setCurrentIndex(kind_index)
        self._last_port = str(self._settings.value("port", "", type=str))
        if self._last_port:
            index = self._port_combo.findData(self._last_port)
            if index >= 0:
                self._port_combo.setCurrentIndex(index)
        self.target_map.set_range_m(
            self._settings.value("radar_range_m", 8.0, type=float)
        )
        self.target_map.set_trails(
            self._settings.value("radar_trails", False, type=bool)
        )
        self._sync_radar_actions()

    def _save_settings(self) -> None:
        self._settings.setValue("geometry", self.saveGeometry())
        self._settings.setValue("port", self._selected_port())
        self._settings.setValue("baud", self._selected_baud())
        self._settings.setValue("autodetect", self._autodetect.isChecked())
        self._settings.setValue("source", self._kind_combo.currentData())
        self._settings.setValue("radar_range_m", self.target_map.range_m())
        self._settings.setValue("radar_trails", self.target_map.trails_enabled())

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        """Deterministic teardown: stop the threads before the window dies."""
        self._closing = True
        self._retry_timer.stop()
        self._redraw_timer.stop()
        self._port_timer.stop()
        self._stop_source()
        self._stop_probe()
        self._save_settings()
        super().closeEvent(event)

    # ------------------------------------------------------------------ #
    # Help
    # ------------------------------------------------------------------ #

    def _show_quick_start(self) -> None:
        self._show_help(
            "Quick Start",
            """
<h3>Placement</h3>
<ul>
<li>Keep a distance of <b>0.4 m to 1.5 m</b> between the radar and the person.</li>
<li><b>One person only</b> — the LD6002 tracks a single target.</li>
<li>Sit or stand <b>still</b>: keep breathing normally and avoid large movements.</li>
<li>Point the radar at the chest, not at a wall or a ceiling.</li>
</ul>
<h3>Timing</h3>
<ul>
<li>The module streams about <b>10 message groups per second</b>.</li>
<li>Heart rate settles within roughly <b>5–10 s</b> of a steady target.</li>
<li>Breath rate needs <b>30–60 s</b> of near-stillness. Until then the module
reports 0 or a very small value — that is normal, not a fault.</li>
</ul>
<h3>Steps</h3>
<ol>
<li>Plug the radar in and pick its port in the connection bar.</li>
<li>Leave the baud at <b>115200</b>, or tick <b>Auto-detect baud</b> if the
state pill does not reach STREAMING.</li>
<li>Wait for the pill to read <b>STREAMING</b>, then stay still.</li>
<li>Watch the heart, breath and distance charts fill over the next minute.</li>
</ol>
""",
        )

    def _show_troubleshooting(self) -> None:
        self._show_help(
            "Troubleshooting",
            """
<h3>Wrong baud rate</h3>
<ul>
<li>Symptom: the pill stays <b>DEGRADED</b>, "Bad checksums" climbs and the
hex tail shows a flood of <code>00</code> bytes.</li>
<li>Fix: tick <b>Auto-detect baud</b> (probes 115200 then 1382400), or set the
baud manually. The verified hardware runs at <b>115200 8N1</b>.</li>
</ul>
<h3>Port busy</h3>
<ul>
<li>Symptom: "cannot open COM11 … Access is denied".</li>
<li>Another program holds the port (Arduino IDE, PuTTY, a previous instance of
this app). Close it — the app retries automatically with a
0.5 / 1 / 2 / 4 s backoff.</li>
</ul>
<h3>USB dropout</h3>
<ul>
<li>Symptom: the pill flips to <b>DEGRADED</b> and then back to STREAMING.</li>
<li>Unplug and replug the USB adapter; the app reconnects on its own.</li>
<li>A radar that is powered from a weak USB supply also looks exactly like a
dropout — give the radar its own <b>5 V / 1 A</b> supply.</li>
</ul>
<h3>No target</h3>
<ul>
<li>The status tile reads <b>Empty</b> and the KPIs are greyed out: nobody is
in range, or the person is outside 0.4–1.5 m.</li>
</ul>
""",
        )

    def _show_about(self) -> None:
        self._show_help(
            "About RuView Vitals",
            """
<h3>RuView Vitals</h3>
<p>Desktop viewer for two mmWave sensors behind one packet family:</p>
<ul>
<li><b>HLK-LD6002</b> 60 GHz vitals radar — heart rate, breath rate, distance.</li>
<li><b>HLK-LD2450</b> 24 GHz tracking radar on an ESP32-C3 RuView node — nearest
distance, target count and a top-down x/y map. Heart/breath are not available
on this sensor.</li>
</ul>
<p>Pick the source in the connection bar (<b>Auto</b> detects an Espressif USB
device as a RuView node), or replay a capture with <code>--replay</code>.</p>
<h3>Protocol facts (verified on hardware)</h3>
<ul>
<li>UART <b>115200 8N1</b>, no flow control.</li>
<li>TinyFrame: <code>SOF 0x01 | ID u16 BE | LEN u16 BE | TYPE u16 BE | HCK |
payload | PCK</code>.</li>
<li>Header fields are big-endian, <b>every payload scalar is little-endian</b>
(floats included).</li>
<li><code>0x0A15</code> heart rate (f32 bpm), <code>0x0A14</code> breath rate
(f32 rpm), <code>0x0A16</code> distance (u32 flag + f32 cm),
<code>0x0A38</code> status, <code>0x0A18</code> state,
<code>0x0F09</code> signal quality, <code>0x0100</code> module text.</li>
<li>About 10 message groups per second.</li>
</ul>
<p>Not a medical device. The values are for observation and debugging only.</p>
""",
        )

    def _show_help(self, title: str, body: str) -> None:
        box = QMessageBox(self)
        box.setWindowTitle(title)
        box.setTextFormat(Qt.RichText)
        box.setText(body)
        box.setTextInteractionFlags(Qt.TextSelectableByMouse)
        box.exec()
