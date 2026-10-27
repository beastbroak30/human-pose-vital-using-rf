"""The RuView Vitals main window.

Layout
------
* **Connection bar** -- port, baud, connect/disconnect, link-state pill and
  (in Fusion view) a compact per-source indicator.
* **KPI row** -- heart, breath, distance, target status.
* **Charts** -- three stacked 60 s plots (heart / breath / distance).
* **Diagnostics** -- byte and frame rates, checksum errors, last frame type,
  the last 64 bytes and the module text log, selectable per source.

Three exclusive view modes (View menu): **LD6002 vitals**, **LD2450
tracking** and **Fusion** (both sources at once, Kalman-fused tracks).

Threading
---------
The window owns no I/O. One :class:`~ruview_vitals.serial_worker.StreamSource`
per sensor kind (a live port or a fixture replay) runs in its own thread and
delivers frames through queued Qt signals. Everything the GUI draws is
refreshed by a single 100 ms timer, so a burst of frames can never stall the
event loop.

Disconnect semantics
--------------------
``_user_stopped`` is set at the very start of a user disconnect and guards
every re-entry point (STREAMING resurrection, error/finished handlers, link
health, retry scheduling), so an already-queued batch from a dying worker can
never resurrect the link or trigger a reconnect. A per-worker generation
token makes every signal slot ignore events from a stale worker.
"""

from __future__ import annotations

import time
from enum import Enum
from functools import partial
from pathlib import Path
from typing import Final

from PySide6.QtCore import QByteArray, QSettings, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QCloseEvent, QKeySequence
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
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
from ruview_vitals.fusion import FusionEngine
from ruview_vitals.model import (
    STALE_AFTER_S,
    WINDOW_S,
    StatusModel,
    TrackingModel,
    TrackedTarget,
)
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
    MUTED,
)
from ruview_vitals.ui.widgets import ChartPanel, KpiTile, RadarView, StatePill

__all__ = ["LinkState", "SourceKind", "ViewMode", "MainWindow"]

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

#: Adapter families the LD6002 is expected to sit behind (fusion auto-pick).
LD6002_PORT_TAGS: Final[frozenset[str]] = frozenset({"FTDI", "CP210x", "CH340"})

#: USB vendor id of an ESP32 RuView node (fusion auto-pick).
RUVIEW_VID: Final[int] = 0x303A

#: Interval of the single GUI redraw timer (ms).
REDRAW_MS: Final[int] = 100

#: A rate measurement older than this is shown with an "idle" marker instead
#: of being presented as current (stats arrive every ~0.1 s while a source
#: streams, so 0.6 s cleanly separates live from stopped).
RATE_IDLE_S: Final[float] = 0.6

#: Maximum number of lines kept in the module text log.
LOG_LINES: Final[int] = 400

#: A screenshot is only taken once this much stream time has been replayed,
#: so the charts show a real trace instead of a single sample.
CAPTURE_MIN_STREAM_S: Final[float] = 15.0

#: The link is declared DEGRADED when no valid frame arrived for this long
#: after the port was opened (a wrong baud rate produces exactly that).
NO_DATA_TIMEOUT_S: Final[float] = 5.0

#: How long capture_ready waits for a missing sensor before shooting anyway.
CAPTURE_MISSING_TIMEOUT_S: Final[float] = 5.0
#: How long a fusion screenshot waits for a linked (FUSED) vitals snapshot
#: once both sources are populated, before accepting whatever it has.
CAPTURE_LINK_GRACE_S: Final[float] = 2.0

#: Severity used to aggregate the per-source states into one pill colour.
#: (Defined after the enums below.)
_STATE_SEVERITY: Final[dict[LinkState, int]] = {}

#: Page index per view mode.
_VIEW_PAGE: Final[dict["ViewMode", int]] = {}

#: View mode that matches each transport kind.
_VIEW_FOR_KIND: Final[dict[SourceKind, "ViewMode"]] = {}


class LinkState(str, Enum):
    """The link state machine.

    ``REPLAY`` is the streaming-equivalent state for fixture replays: the
    pill must never fall back to ``DISCONNECTED`` while a replay feeds the
    models (or while its data is still on screen after the file ended).
    """

    DISCONNECTED = "DISCONNECTED"
    SCANNING = "SCANNING"
    CONNECTING = "CONNECTING"
    PROBING_BAUD = "PROBING_BAUD"
    STREAMING = "STREAMING"
    REPLAY = "REPLAY"
    DEGRADED = "DEGRADED"
    RECONNECTING = "RECONNECTING"


class SourceKind(str, Enum):
    """Which sensor/transport a worker speaks (connection bar + registry key)."""

    AUTO = "auto"
    LD6002 = "ld6002"
    RUVIEW = "ruview"


class ViewMode(str, Enum):
    """Which page is visible (exclusive View menu choice)."""

    LD6002 = "ld6002"
    LD2450 = "ld2450"
    FUSION = "fusion"


_VIEW_PAGE.update({ViewMode.LD6002: 0, ViewMode.LD2450: 1, ViewMode.FUSION: 2})
_VIEW_FOR_KIND.update(
    {SourceKind.LD6002: ViewMode.LD6002, SourceKind.RUVIEW: ViewMode.LD2450}
)
_STATE_SEVERITY.update(
    {
        LinkState.DISCONNECTED: 0,
        LinkState.SCANNING: 1,
        LinkState.CONNECTING: 2,
        LinkState.PROBING_BAUD: 3,
        LinkState.STREAMING: 4,
        LinkState.REPLAY: 4,
        LinkState.DEGRADED: 5,
        LinkState.RECONNECTING: 6,
    }
)

#: Provenance badge colour per fusion provenance value.
_PROV_COLORS: Final[dict[str, str]] = {
    "FUSED": "#00d878",
    "RANGE-ONLY": "#ffb020",
    "UNASSIGNED": "#2090ff",
    "NO VITALS": "#8d8d8d",
}

#: The two concrete source kinds (AUTO is resolved into one of these).
_CONCRETE_KINDS: Final[tuple[SourceKind, SourceKind]] = (
    SourceKind.LD6002,
    SourceKind.RUVIEW,
)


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
        self._fusion = FusionEngine()
        self._mode = SourceKind.LD6002
        self._view = ViewMode.LD6002
        self._view_pinned = False
        self._state = LinkState.DISCONNECTED
        self._user_stopped = False
        self._closing = False
        self._last_port = ""

        # -- per-kind registries (one worker/probe/state per sensor) -------- #
        self._sources: dict[SourceKind, StreamSource | RuViewWorker] = {}
        self._probes: dict[SourceKind, BaudProbeThread] = {}
        self._source_gen: dict[SourceKind, int] = {}
        self._slot_state: dict[SourceKind, LinkState] = {}
        self._slot_detail: dict[SourceKind, str] = {}
        self._retry_attempts: dict[SourceKind, int] = {}
        self._retry_timers: dict[SourceKind, QTimer] = {}
        self._kind_ports: dict[SourceKind, str] = {}
        self._kind_bauds: dict[SourceKind, int] = {}
        self._last_frame_walls: dict[SourceKind, float] = {}
        self._populated_since: dict[SourceKind, float | None] = {}
        self._stats: dict[SourceKind, WorkerStats] = {}
        # Last *nonzero* rate measurement per kind as (B/s, frames/s, mono):
        # a stopped source publishes zeros, and a false 0.0 kB/s next to a
        # live header is a lie -- the last measured rate is shown with an
        # idle marker instead.
        self._last_rates: dict[SourceKind, tuple[float, float, float]] = {}
        # Replay speed per kind, shown next to the ingest rate (an 8x replay
        # inflates frames/s by ~8x; the label must say so). ``None`` = as fast
        # as the CPU allows (speed 0).
        self._replay_speed: dict[SourceKind, float | None] = {}
        self._hex_tails: dict[SourceKind, bytearray] = {}
        self._hex_texts: dict[SourceKind, str] = {}
        self._kind_replay: set[SourceKind] = set()
        self._replay_finished: set[SourceKind] = set()
        self._diag_kind = SourceKind.LD6002
        # ``False`` until the user picks a source in the diagnostics combo;
        # while False the pane auto-follows the streaming/busiest source.
        self._diag_manual = False

        for kind in _CONCRETE_KINDS:
            self._source_gen[kind] = 0
            self._slot_state[kind] = LinkState.DISCONNECTED
            self._slot_detail[kind] = ""
            self._retry_attempts[kind] = 0
            self._last_frame_walls[kind] = time.monotonic()
            self._populated_since[kind] = None
            self._stats[kind] = WorkerStats.empty()
            self._hex_tails[kind] = bytearray()
            self._hex_texts[kind] = ""
            timer = QTimer(self)
            timer.setSingleShot(True)
            timer.timeout.connect(partial(self._on_retry_timeout, kind))
            self._retry_timers[kind] = timer

        # Fusion page bookkeeping (what the engine has already been fed).
        self._fusion_last_track_ts: float | None = None
        self._fusion_last_vitals_key: tuple | None = None
        self._tracking_ready_since: float | None = None
        self._vitals_ready_since: float | None = None
        self._fusion_link_since: float | None = None
        self._last_fusion_snap: object | None = None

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

        self._set_state(LinkState.DISCONNECTED, "idle")
        self._update_fusion_indicator()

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

        self._build_status_bar()
        self.setCentralWidget(central)

    def _build_status_bar(self) -> None:
        """Bottom CAD-style status bar: provenance, units, rates, tracks."""
        status_bar = self.statusBar()
        status_bar.setSizeGripEnabled(False)
        self._sb_sources = QLabel("")
        self._sb_units = QLabel("bpm · rpm · cm · m")
        self._sb_tracks = QLabel("")
        for label in (self._sb_sources, self._sb_units, self._sb_tracks):
            status_bar.addPermanentWidget(label)

    def _rate_display(self, kind: SourceKind) -> tuple[float, float, bool]:
        """Rates for ``kind`` as ``(bytes_per_sec, frames_per_sec, idle)``.

        A fresh measurement (seen within :data:`RATE_IDLE_S`) is reported as
        is; once a source stops publishing nonzero rates, the *last measured*
        values are returned flagged ``idle`` -- never a fabricated 0.0.
        """
        stats = self._stats[kind]
        last = self._last_rates.get(kind)
        if last is not None and (time.monotonic() - last[2]) <= RATE_IDLE_S:
            return last[0], last[1], False
        if last is not None and stats.bytes_total > 0:
            return last[0], last[1], True
        return 0.0, 0.0, True

    def _update_status_bar(self) -> None:
        """Refresh the bottom status bar (called from the 100 ms timer)."""
        parts = []
        for kind, name in (
            (SourceKind.LD6002, "LD6002"),
            (SourceKind.RUVIEW, "LD2450"),
        ):
            stats = self._stats[kind]
            if stats.bytes_total == 0:
                state = self._slot_state.get(kind, LinkState.DISCONNECTED)
                parts.append(
                    f"{name} idle"
                    if state is LinkState.DISCONNECTED
                    else f"{name} {state.value.lower()}"
                )
                continue
            bps, fps, idle = self._rate_display(kind)
            speed = self._replay_speed.get(kind)
            ingest = (
                f" (ingest ×{speed:g})" if speed else " (ingest)"
            )
            if idle:
                parts.append(
                    f"{name} idle · last {bps / 1000.0:.1f} kB/s · "
                    f"{fps:.1f} frames/s{ingest}"
                )
            else:
                parts.append(
                    f"{name} {bps / 1000.0:.1f} kB/s · "
                    f"{fps:.1f} frames/s{ingest}"
                )
        self._sb_sources.setText("  ·  ".join(parts))
        if self._view is ViewMode.FUSION and self._last_fusion_snap is not None:
            snap = self._last_fusion_snap
            ages = []
            for name, age in (
                ("LD6002", snap.ld6002_age_s),
                ("LD2450", snap.ld2450_age_s),
            ):
                ages.append(f"{name} {age:.1f} s" if age is not None else f"{name} —")
            self._sb_tracks.setText(
                f"KF tracks {len(snap.tracks)}  ·  {' · '.join(ages)}"
            )
        else:
            latest = self._tracking.latest
            count = str(latest.n_targets) if latest is not None else "—"
            self._sb_tracks.setText(f"targets {count}")

    def _build_connection_bar(self) -> QFrame:
        """Two compact rows so nothing clips at 1280 px.

        Row 1: port + baud + refresh + auto-detect + source. Row 2: connect /
        disconnect + state badge + per-source indicators + detail text.
        """
        bar = QFrame()
        bar.setObjectName("ConnectionBar")
        outer = QVBoxLayout(bar)
        outer.setContentsMargins(12, 6, 12, 6)
        outer.setSpacing(4)

        row1 = QHBoxLayout()
        row1.setSpacing(8)

        port_caption = QLabel("Port")
        port_caption.setObjectName("FieldLabel")
        row1.addWidget(port_caption)
        self._port_combo = QComboBox()
        self._port_combo.setMinimumWidth(180)
        self._port_combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._port_combo.setToolTip("Serial port of the HLK-LD6002")
        row1.addWidget(self._port_combo)

        refresh_button = QPushButton("Refresh")
        refresh_button.setToolTip("Re-scan the serial ports")
        refresh_button.clicked.connect(self._refresh_ports)
        row1.addWidget(refresh_button)

        row1.addSpacing(8)
        baud_caption = QLabel("Baud")
        baud_caption.setObjectName("FieldLabel")
        row1.addWidget(baud_caption)
        self._baud_combo = QComboBox()
        for baud in BAUD_CHOICES:
            self._baud_combo.addItem(str(baud), baud)
        self._baud_combo.setCurrentIndex(self._baud_combo.findData(115200))
        self._baud_combo.setMinimumWidth(88)
        self._baud_combo.setToolTip("UART speed — the LD6002 runs at 115200 8N1")
        row1.addWidget(self._baud_combo)

        self._autodetect = QCheckBox("Auto-detect baud")
        self._autodetect.setToolTip(
            "Probe 115200 and 1382400 and keep the one that yields valid frames"
        )
        row1.addWidget(self._autodetect)

        row1.addSpacing(8)
        source_caption = QLabel("Source")
        source_caption.setObjectName("FieldLabel")
        row1.addWidget(source_caption)
        self._kind_combo = QComboBox()
        self._kind_combo.addItem("Auto", SourceKind.AUTO.value)
        self._kind_combo.addItem("LD6002 (vitals)", SourceKind.LD6002.value)
        self._kind_combo.addItem("RuView node (LD2450)", SourceKind.RUVIEW.value)
        self._kind_combo.setMinimumWidth(150)
        self._kind_combo.setToolTip(
            "Auto: Espressif USB (303A) is a RuView node, anything else is LD6002"
        )
        row1.addWidget(self._kind_combo)
        row1.addStretch(1)

        row2 = QHBoxLayout()
        row2.setSpacing(8)

        self._connect_button = QPushButton("Connect")
        self._connect_button.setObjectName("Primary")
        self._connect_button.clicked.connect(self._on_connect_clicked)
        row2.addWidget(self._connect_button)

        self._disconnect_button = QPushButton("Disconnect")
        self._disconnect_button.clicked.connect(self._on_disconnect_clicked)
        row2.addWidget(self._disconnect_button)

        self._pill = StatePill(LinkState.DISCONNECTED.value)
        row2.addWidget(self._pill)

        # Compact per-source indicator, visible in Fusion view only.
        self._fusion_sources_label = QLabel("")
        self._fusion_sources_label.setObjectName("StatusText")
        self._fusion_sources_label.hide()
        row2.addWidget(self._fusion_sources_label)

        row2.addStretch(1)

        self._status_label = QLabel("idle")
        self._status_label.setObjectName("StatusText")
        self._status_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self._status_label.setMinimumWidth(160)
        row2.addWidget(self._status_label)

        outer.addLayout(row1)
        outer.addLayout(row2)
        return bar

    def _build_left_column(self) -> QWidget:
        self._pages = QStackedWidget()
        self._pages.addWidget(self._build_vitals_page())
        self._pages.addWidget(self._build_tracking_page())
        self._pages.addWidget(self._build_fusion_page())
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
            "Nearest distance", "cm", (0.0, 200.0), DISTANCE_COLOR, WINDOW_S,
            auto_y=True,
        )
        self.tracking_distance_chart.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Expanding
        )
        layout.addWidget(self.tracking_distance_chart, 1)

        self.target_map = RadarView(6.0, DISTANCE_COLOR)
        self.target_map.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self.target_map, 2)
        return column

    def _build_fusion_page(self) -> QWidget:
        """Fusion view: vitals strip + provenance + Kalman-fused radar."""
        column = QWidget()
        layout = QVBoxLayout(column)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        kpi_row = QHBoxLayout()
        kpi_row.setSpacing(8)
        self._fusion_heart_tile = KpiTile("Heart", "bpm")
        self._fusion_breath_tile = KpiTile("Breath", "rpm")
        self._fusion_distance_tile = KpiTile("Distance", "cm")
        self._fusion_link_tile = KpiTile("Vitals link", "")
        for tile in (
            self._fusion_heart_tile,
            self._fusion_breath_tile,
            self._fusion_distance_tile,
            self._fusion_link_tile,
        ):
            kpi_row.addWidget(tile)
        layout.addLayout(kpi_row)

        self._fusion_prov_label = QLabel("NO VITALS")
        self._fusion_prov_label.setObjectName("ProvBadge")
        layout.addWidget(self._fusion_prov_label)

        self._fusion_map = RadarView(6.0, DISTANCE_COLOR)
        self._fusion_map.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        layout.addWidget(self._fusion_map, 1)
        return column

    def _build_diagnostics(self) -> QWidget:
        """Flat CAD-style diagnostics: label→value rows, hex tail, module log."""
        # QFrame (not QWidget): the QSS selector is ``QFrame#DiagPanel``, so a
        # plain QWidget silently missed the border/background rule.
        panel = QFrame()
        panel.setObjectName("DiagPanel")
        panel.setMinimumWidth(300)
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        source_row = QHBoxLayout()
        source_row.setContentsMargins(0, 0, 0, 0)
        source_row.setSpacing(8)
        source_caption = QLabel("SOURCE")
        source_caption.setObjectName("DiagCaption")
        source_row.addWidget(source_caption)
        self._diag_combo = QComboBox()
        self._diag_combo.addItem("LD6002", SourceKind.LD6002.value)
        self._diag_combo.addItem("RuView node", SourceKind.RUVIEW.value)
        self._diag_combo.currentIndexChanged.connect(self._on_diag_kind_changed)
        source_row.addWidget(self._diag_combo, 1)
        layout.addLayout(source_row)

        stats_grid = QGridLayout()
        stats_grid.setContentsMargins(0, 0, 0, 0)
        stats_grid.setSpacing(0)
        self._stat_labels: dict[str, QLabel] = {}
        stat_rows: tuple[tuple[str, str], ...] = (
            ("rate_bytes", "Bytes/s"),
            # The rate is the app's ingest rate, not the sensor's frame rate:
            # an 8x replay inflates it ~8x, so the label must say "ingest".
            ("rate_frames", "Frames/s (ingest)"),
            ("bad", "Bad checksums"),
            ("dropped", "Dropped bytes"),
            ("type", "Last TYPE"),
            ("frames", "Total frames"),
            ("bytes", "Total bytes"),
        )
        for index, (key, caption) in enumerate(stat_rows):
            row = QFrame()
            row.setObjectName("DiagRow")
            row.setProperty("alt", "true" if index % 2 else "false")
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(8, 3, 8, 3)
            row_layout.setSpacing(8)
            cap = QLabel(caption)
            cap.setObjectName("DiagCaption")
            value = QLabel("—")
            value.setObjectName("DiagValue")
            value.setTextInteractionFlags(Qt.TextSelectableByMouse)
            row_layout.addWidget(cap)
            row_layout.addStretch(1)
            row_layout.addWidget(value)
            stats_grid.addWidget(row, index, 0)
            self._stat_labels[key] = value
        layout.addLayout(stats_grid)

        hex_caption = QLabel("LAST 64 BYTES")
        hex_caption.setObjectName("DiagCaption")
        layout.addWidget(hex_caption)
        self._hex_view = QPlainTextEdit()
        self._hex_view.setReadOnly(True)
        self._hex_view.setMaximumBlockCount(8)
        # 8 bytes per line keeps every line inside the ~300 px pane; wrapping
        # or a horizontal scrollbar would clip the tail instead.
        self._hex_view.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self._hex_view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._hex_view.setFixedHeight(140)
        layout.addWidget(self._hex_view)

        log_caption = QLabel("MODULE LOG")
        log_caption.setObjectName("DiagCaption")
        layout.addWidget(log_caption)
        self._log_view = QPlainTextEdit()
        self._log_view.setReadOnly(True)
        self._log_view.setMaximumBlockCount(LOG_LINES)
        layout.addWidget(self._log_view, 1)

        buttons = QHBoxLayout()
        buttons.setContentsMargins(0, 0, 0, 0)
        buttons.setSpacing(8)
        copy_button = QPushButton("Copy diagnostics")
        copy_button.setToolTip("Copy the counters, the hex tail and the module log")
        copy_button.clicked.connect(self._copy_diagnostics)
        buttons.addWidget(copy_button)
        clear_button = QPushButton("Clear log")
        clear_button.clicked.connect(self._log_view.clear)
        buttons.addWidget(clear_button)
        buttons.addStretch(1)
        layout.addLayout(buttons)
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
        self._view_actions = QActionGroup(self)
        self._view_actions.setExclusive(True)
        for label, shortcut, mode in (
            ("&LD6002 vitals", "Ctrl+1", ViewMode.LD6002),
            ("LD&2450 tracking", "Ctrl+2", ViewMode.LD2450),
            ("&Fusion", "Ctrl+3", ViewMode.FUSION),
        ):
            action = QAction(label, self)
            action.setCheckable(True)
            action.setShortcut(QKeySequence(shortcut))
            action.setData(mode.value)
            action.triggered.connect(self._on_view_action)
            self._view_actions.addAction(action)
            view_menu.addAction(action)
        view_menu.addSeparator()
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
        """The live vitals model (samples, status, module messages)."""
        return self._model

    @property
    def state(self) -> LinkState:
        """The current aggregate link state (worst of the per-source states)."""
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
    def fusion(self) -> FusionEngine:
        """The Kalman fusion engine (fusion view only)."""
        return self._fusion

    @property
    def mode(self) -> SourceKind:
        """Which transport the most recently started source uses."""
        return self._mode

    @property
    def view(self) -> ViewMode:
        """Which page is currently visible."""
        return self._view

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

    def set_view_mode(self, mode: ViewMode) -> None:
        """Switch to ``mode`` and pin it (manual choice beats auto-switching)."""
        self._view_pinned = True
        self._set_view(mode)

    def start_replay(
        self, path: str | Path, speed: float = 1.0, limit_frames: int | None = None
    ) -> None:
        """Replay a capture file instead of opening a serial port.

        The capture format decides which source kind is (re)started; the other
        kind keeps running, so two replays can feed the fusion view.
        """
        worker = make_replay_worker(path, speed=speed, limit_frames=limit_frames)
        kind = (
            SourceKind.RUVIEW
            if isinstance(worker, RuViewReplayWorker)
            else SourceKind.LD6002
        )
        self._user_stopped = False
        self._reset_kind(kind)
        # Shown next to the ingest rate: frames/s scales with playback speed.
        self._replay_speed[kind] = float(speed) if speed > 0 else None
        self._set_slot(kind, LinkState.REPLAY, f"replay {Path(path).name}")
        self._apply_mode(kind)
        self._attach_source(worker, kind)
        # Mark the kind as a replay only after _attach_source: its defensive
        # _stop_source() discards the flag, and the worker cannot deliver
        # anything before this line runs (its events queue behind us).
        self._kind_replay.add(kind)

    def start_serial(self, port: str, baud: int, kind: SourceKind | None = None) -> None:
        """Open a live serial port (``kind=None`` resolves it from the device)."""
        if kind is None:
            kind = self._resolve_mode(port)
        self._user_stopped = False
        self._reset_kind(kind)
        # A live port has no playback speed: drop any stale replay marker.
        self._replay_speed.pop(kind, None)
        self._start_kind(kind, port, baud)

    def _vitals_present(self) -> bool:
        """``True`` when heart and distance carry samples.

        Breath is deliberately excluded: the module legitimately reports 0 rpm
        for the first 30-60 s of stillness (verified on hardware and in
        ``com11_still.bin``), and the model drops zero samples, so a perfectly
        healthy still capture would otherwise never count as populated.
        """
        return self._model.heart.count() > 0 and self._model.distance.count() > 0

    def capture_ready(self) -> bool:
        """``True`` when the window holds enough data for a screenshot.

        While a capture is still replaying the shot is postponed until a
        target is actually present (heart and distance non-zero; breath may
        legitimately be 0) and enough of the capture has been replayed -- a
        capture whose last seconds show an empty room would otherwise print
        three greyed-out tiles.
        """
        if self._view is ViewMode.FUSION:
            return self._capture_ready_fusion()
        if (
            SourceKind.LD6002 in self._replay_finished
            and self._vitals_present()
        ):
            return True
        if self._mode is SourceKind.RUVIEW:
            return self._capture_ready_tracking()
        model = self._model
        if not self._vitals_present():
            return False
        # Breath is not required: a still capture can legitimately hold zeros
        # from start to end, and its series then has no latest sample at all.
        samples = []
        for series in (model.heart, model.distance):
            sample = series.latest()
            if sample is None:
                return False
            samples.append(sample.value)
        values = samples
        source = self._sources.get(SourceKind.LD6002)
        if self._is_replay(SourceKind.LD6002):
            if source is None or not source.isRunning():
                # The replay is over -- shoot whatever is on screen.
                return True
            # Breath legitimately reads 0 until 30-60 s of stillness (verified
            # on hardware and in com11_still.bin), so only heart and distance
            # gate the shot; a zero breath must not stall the capture.
            # samples is (heart, distance) -- breath was excluded above, so
            # distance is index 1 (indexing [2] here raised IndexError on
            # every readiness tick and stalled LD6002 captures until the
            # replay-finished branch fired).
            if values[0] <= 0.0 or values[1] <= 0.0:
                return False
            return (model.last_ts() or 0.0) >= CAPTURE_MIN_STREAM_S
        populated = self._populated_since.get(SourceKind.LD6002)
        if populated is None:
            return False
        # Live: wait for the same amount of stream time as a replay, otherwise
        # the PNG shows three single-pixel dashes instead of a trace.
        return (model.last_ts() or 0.0) >= CAPTURE_MIN_STREAM_S

    def _capture_ready_tracking(self) -> bool:
        latest = self._tracking.latest
        if latest is None:
            return False
        samples = self._tracking.distance.count()
        source = self._sources.get(SourceKind.RUVIEW)
        if self._is_replay(SourceKind.RUVIEW) and (
            source is None or not source.isRunning()
        ):
            return samples >= 5
        if latest.n_targets == 0:
            return False
        # ``latest.ts`` is a monotonic clock in live mode, so age the data by
        # wall clock instead -- a two-second trace is not worth a screenshot.
        populated = self._populated_since.get(SourceKind.RUVIEW)
        if populated is None:
            return False
        return (
            time.monotonic() - populated >= 5.0
            and samples >= 20
        )

    def _capture_ready_fusion(self) -> bool:
        """Fusion capture: wait for both models, but tolerate one missing.

        A side counts as ready once its model has data or its replay has
        finished. When one side is ready but the other never produces data,
        the shot happens anyway after :data:`CAPTURE_MISSING_TIMEOUT_S`.
        """
        now = time.monotonic()
        vitals_ok = (
            self._vitals_present() or SourceKind.LD6002 in self._replay_finished
        )
        tracking_ok = (
            self._tracking.distance.count() >= 5
            or SourceKind.RUVIEW in self._replay_finished
        )
        if vitals_ok and tracking_ok:
            # Prefer a shot where the vitals are actually linked to a track,
            # but never hang if they cannot be (two people, no measurement).
            snap = self._last_fusion_snap
            if snap is not None and snap.vitals.provenance == "FUSED":
                return True
            if self._fusion_link_since is None:
                self._fusion_link_since = now
            return now - self._fusion_link_since >= CAPTURE_LINK_GRACE_S
        if tracking_ok:
            if self._tracking_ready_since is None:
                self._tracking_ready_since = now
            if now - self._tracking_ready_since >= CAPTURE_MISSING_TIMEOUT_S:
                return True
        if vitals_ok:
            if self._vitals_ready_since is None:
                self._vitals_ready_since = now
            if now - self._vitals_ready_since >= CAPTURE_MISSING_TIMEOUT_S:
                return True
        return False

    def stop_source(self) -> None:
        """Stop every running source and probe (public wrapper).

        This is a *programmatic* stop, not a user disconnect: it clears the
        user-stop flag so a later automatic retry is allowed again.
        """
        self._user_stopped = False
        self._stop_source()
        self._stop_probe()

    def finish_capture_source(self) -> None:
        """Stop a replay mid-file and keep its data on screen.

        Used by ``--capture-at`` so a screenshot lands on the interesting part
        of a capture instead of its (possibly empty) tail. The stopped kinds
        are marked as finished replays, which is what :meth:`capture_ready`
        treats as "shoot now".
        """
        self._user_stopped = False
        stopped = list(self._sources)
        replays = [
            kind
            for kind in stopped
            if kind in self._kind_replay or kind in self._replay_finished
        ]
        self._stop_source()
        for kind in replays:
            self._replay_finished.add(kind)
            self._slot_state[kind] = LinkState.REPLAY
            self._slot_detail[kind] = "capture complete"
        if stopped:
            self._update_aggregate_state()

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
            LinkState.REPLAY,
            LinkState.RECONNECTING,
        ):
            return
        self._user_stopped = False
        for kind in _CONCRETE_KINDS:
            self._retry_timers[kind].stop()
            self._retry_attempts[kind] = 0
        # A new session follows the active stream again by default.
        self._diag_manual = False
        self._model.reset()
        self._tracking.reset()
        self._fusion.reset()
        self._fusion_last_track_ts = None
        self._fusion_last_vitals_key = None
        self._replay_finished.clear()
        self._kind_replay.clear()
        for kind in _CONCRETE_KINDS:
            self._hex_tails[kind].clear()
        self._set_state(LinkState.SCANNING, "scanning ports")
        self._refresh_ports()
        if self._view is ViewMode.FUSION:
            self._connect_fusion()
            return
        port = self._selected_port()
        if not port:
            self._set_state(LinkState.DISCONNECTED, "no serial port selected")
            self._append_log("no serial port selected")
            return
        kind = self._resolve_mode(port)
        self._start_kind(kind, port, self._selected_baud())

    def _on_disconnect_clicked(self) -> None:
        # The flag goes up BEFORE anything is stopped, so every queued batch,
        # error or finished signal from the dying worker is treated as a
        # user stop instead of resurrecting the link.
        self._user_stopped = True
        for timer in self._retry_timers.values():
            timer.stop()
        self._stop_source()
        self._stop_probe()
        self._set_state(LinkState.DISCONNECTED, "disconnected")
        self._update_fusion_indicator()

    def _connect_fusion(self) -> None:
        """Start both sensors for the fusion view (either may be missing)."""
        # A restored-but-not-pinned fusion view must survive the auto page
        # switch that _start_kind performs for each source.
        self._view_pinned = True
        ld_port, rv_port = self._fusion_ports()
        if ld_port and rv_port and ld_port == rv_port:
            self._append_log(
                f"fusion: {ld_port} resolved for both sensors; "
                "using it for the LD6002 only"
            )
            rv_port = None
        started = False
        if ld_port:
            started = self._start_kind(
                SourceKind.LD6002, ld_port, self._selected_baud()
            ) or started
        else:
            self._append_log(
                "fusion: no LD6002 adapter (FTDI/CP210x/CH340) found"
            )
        if rv_port:
            started = self._start_kind(SourceKind.RUVIEW, rv_port, 115200) or started
        else:
            self._append_log("fusion: no RuView node (USB VID 0x303A) found")
        if not started:
            self._set_state(LinkState.DISCONNECTED, "no fusion sources")

    def _fusion_ports(self) -> tuple[str | None, str | None]:
        """Auto-resolve ``(ld6002_port, ruview_port)`` for the fusion view."""
        try:
            ports = detect.list_ports()
        except Exception:  # pragma: no cover - enumeration must not break a link
            ports = []
        rv_port: str | None = None
        for info in ports:
            if info.vid == RUVIEW_VID:
                rv_port = info.device
                break
        ld_port: str | None = None
        selected = self._selected_port()
        if selected and not any(
            info.device == selected and info.vid == RUVIEW_VID for info in ports
        ):
            ld_port = selected
        if ld_port is None:
            for info in ports:
                if info.tag in LD6002_PORT_TAGS:
                    ld_port = info.device
                    break
        return ld_port, rv_port

    def _resolve_mode(self, port: str) -> SourceKind:
        """Which source the selected port speaks (combo, then USB VID)."""
        data = self._kind_combo.currentData()
        if data == SourceKind.RUVIEW.value:
            return SourceKind.RUVIEW
        if data == SourceKind.LD6002.value:
            return SourceKind.LD6002
        try:
            for info in detect.list_ports():
                if info.device == port and info.vid == RUVIEW_VID:
                    return SourceKind.RUVIEW
        except Exception:  # pragma: no cover - enumeration must not break a link
            pass
        return SourceKind.LD6002

    def _apply_mode(self, mode: SourceKind) -> None:
        """Record the transport and (unless pinned) show its page."""
        self._mode = mode
        if not self._view_pinned:
            self._set_view(_VIEW_FOR_KIND[mode])

    def _set_view(self, mode: ViewMode) -> None:
        """Show the page for ``mode`` (does not touch the pin flag)."""
        self._view = mode
        self._pages.setCurrentIndex(_VIEW_PAGE[mode])
        self._update_fusion_indicator()
        self._sync_view_actions()

    def _sync_view_actions(self) -> None:
        """Check the View-menu action that matches the current view."""
        for action in self._view_actions.actions():
            action.setChecked(str(action.data()) == self._view.value)

    def _on_view_action(self, checked: bool) -> None:
        action = self.sender()
        if action is None or not checked:
            return
        try:
            mode = ViewMode(str(action.data()))
        except ValueError:
            return
        # A manual view choice is sticky: connect/replay must not override it.
        self._view_pinned = True
        self._set_view(mode)

    def _reset_kind(self, kind: SourceKind) -> None:
        """Reset one kind's model, counters and retry bookkeeping."""
        self._retry_timers[kind].stop()
        self._retry_attempts[kind] = 0
        self._replay_finished.discard(kind)
        self._kind_replay.discard(kind)
        self._stop_source(kind)
        self._stop_probe(kind)
        if kind is SourceKind.LD6002:
            self._model.reset()
        else:
            self._tracking.reset()
        self._hex_tails[kind].clear()
        self._hex_texts[kind] = ""
        self._populated_since[kind] = None
        self._fusion.reset()
        self._fusion_last_track_ts = None
        self._fusion_last_vitals_key = None

    def _start_kind(self, kind: SourceKind, port: str, baud: int) -> bool:
        """(Re)open one source kind; keeps the models intact (reconnect-safe)."""
        other = (
            SourceKind.RUVIEW if kind is SourceKind.LD6002 else SourceKind.LD6002
        )
        if port and self._kind_ports.get(other) == port and other in self._sources:
            self._append_log(
                f"refusing {port}: already used by the {other.value} source"
            )
            return False
        self._stop_source(kind)
        self._stop_probe(kind)
        self._kind_ports[kind] = port
        self._kind_bauds[kind] = baud
        self._hex_tails[kind].clear()
        self._last_frame_walls[kind] = time.monotonic()
        self._populated_since[kind] = None
        self._apply_mode(kind)
        if kind is SourceKind.LD6002 and self._autodetect.isChecked():
            self._set_slot(kind, LinkState.PROBING_BAUD, f"probing {port}")
            probe = BaudProbeThread(port)
            self._probes[kind] = probe
            probe.result.connect(partial(self._on_probe_result, kind))
            probe.failed.connect(partial(self._on_probe_failed, kind))
            probe.finished.connect(
                partial(self._on_probe_finished, kind=kind, probe=probe)
            )
            probe.start()
            return True
        self._spawn_serial(kind, port, baud)
        return True

    def _spawn_serial(self, kind: SourceKind, port: str, baud: int) -> None:
        self._set_slot(kind, LinkState.CONNECTING, f"opening {port}")
        if kind is SourceKind.RUVIEW:
            worker: StreamSource | RuViewWorker = RuViewWorker(port, baud)
        else:
            worker = SerialWorker(port, baud)
        self._attach_source(worker, kind)

    def _attach_source(self, worker: StreamSource | RuViewWorker, kind: SourceKind) -> None:
        """Own ``worker`` for ``kind`` and wire its signals with a generation token."""
        self._stop_source(kind)
        gen = self._source_gen.get(kind, 0) + 1
        self._source_gen[kind] = gen
        self._sources[kind] = worker
        self._last_frame_walls[kind] = time.monotonic()
        # Keyword partials: the emitted argument stays the first positional
        # parameter of each handler (a positional partial would prepend kind
        # and gen and shift the emitted argument into the last slot).
        worker.frames.connect(partial(self._on_frames, kind=kind, gen=gen))
        worker.error.connect(partial(self._on_source_error, kind=kind, gen=gen))
        worker.stats.connect(partial(self._on_stats, kind=kind, gen=gen))
        worker.opened.connect(partial(self._on_source_opened, kind=kind, gen=gen))
        # ``worker`` is baked into the partial: ``sender()`` is unreliable for
        # non-QObject receivers, and identity keeps a reconnect race from
        # popping the *new* worker when an old one finishes.
        worker.finished.connect(
            partial(self._on_source_finished, kind=kind, gen=gen, worker=worker)
        )
        worker.start()

    def _stop_source(self, kind: SourceKind | None = None) -> None:
        """Stop one kind (or all) deterministically: signals first, then wait."""
        kinds = list(self._sources) if kind is None else [kind]
        for entry in kinds:
            worker = self._sources.pop(entry, None)
            self._kind_replay.discard(entry)
            self._slot_state[entry] = LinkState.DISCONNECTED
            self._slot_detail[entry] = ""
            if worker is None:
                continue
            for signal in (
                worker.frames,
                worker.error,
                worker.stats,
                worker.opened,
                worker.finished,
            ):
                try:
                    signal.disconnect()
                except (RuntimeError, TypeError):
                    pass
            worker.shutdown()
            worker.deleteLater()
        if kinds:
            self._update_aggregate_state()

    def _stop_probe(self, kind: SourceKind | None = None) -> None:
        kinds = list(self._probes) if kind is None else [kind]
        for entry in kinds:
            probe = self._probes.pop(entry, None)
            if probe is None:
                continue
            for signal in (probe.result, probe.failed, probe.finished):
                try:
                    signal.disconnect()
                except (RuntimeError, TypeError):
                    pass
            probe.requestInterruption()
            if probe.isRunning():
                probe.wait(2000)
            probe.deleteLater()

    def _is_replay(self, kind: SourceKind) -> bool:
        """``True`` while ``kind`` is driven by (or finished) a replay."""
        return kind in self._kind_replay or kind in self._replay_finished

    # -- source signals ---------------------------------------------------- #

    def _on_source_opened(self, text: str, kind: SourceKind, gen: int) -> None:
        if self._source_gen.get(kind) != gen:
            return
        self._append_log(f"opened {text}")

    def _on_frames(self, batch: object, kind: SourceKind, gen: int) -> None:
        """Route one worker batch by kind; stale workers are ignored."""
        if self._closing or self._user_stopped:
            return
        if self._source_gen.get(kind) != gen:
            return
        if kind is SourceKind.RUVIEW:
            if isinstance(batch, RuViewBatch):
                self._on_ruview_frames(batch, kind)
            else:
                self._append_log(f"unexpected batch type for {kind.value}")
            return
        if isinstance(batch, FrameBatch):
            self._on_ld6002_frames(batch, kind)
        else:
            self._append_log(f"unexpected batch type for {kind.value}")

    def _on_ruview_frames(self, batch: RuViewBatch, kind: SourceKind) -> None:
        wall = time.monotonic()
        self._last_frame_walls[kind] = wall
        self._tracking.ingest(batch.packets, ts=batch.ts, wall=wall)
        if batch.raw:
            self._hex_tails[kind].extend(batch.raw)
            if len(self._hex_tails[kind]) > 64:
                del self._hex_tails[kind][:-64]
        if self._slot_state[kind] is not LinkState.STREAMING and batch.packets:
            self._retry_attempts[kind] = 0
            self._retry_timers[kind].stop()
            if kind in self._kind_replay:
                self._set_slot(kind, LinkState.REPLAY, "replay streaming")
            else:
                self._set_slot(kind, LinkState.STREAMING, "tracking live")
        if self._tracking.latest is not None and self._populated_since[kind] is None:
            self._populated_since[kind] = wall

    def _on_ld6002_frames(self, batch: FrameBatch, kind: SourceKind) -> None:
        wall = time.monotonic()
        self._last_frame_walls[kind] = wall
        self._model.ingest(batch.frames, ts=batch.ts, wall=wall)
        if batch.raw:
            self._hex_tails[kind].extend(batch.raw)
            if len(self._hex_tails[kind]) > 64:
                del self._hex_tails[kind][:-64]
        for _wall, text in self._model.drain_messages():
            self._append_log(text)
        if self._slot_state[kind] is not LinkState.STREAMING and self._model.frames_seen:
            self._retry_attempts[kind] = 0
            self._retry_timers[kind].stop()
            if kind in self._kind_replay:
                self._set_slot(kind, LinkState.REPLAY, "replay streaming")
            else:
                self._set_slot(kind, LinkState.STREAMING, "live data")
        if self._model.populated() and self._populated_since[kind] is None:
            self._populated_since[kind] = wall

    def _on_stats(self, stats: WorkerStats, kind: SourceKind, gen: int) -> None:
        if self._source_gen.get(kind) != gen:
            return
        self._stats[kind] = stats
        if stats.bytes_per_sec > 0.0 or stats.frames_per_sec > 0.0:
            self._last_rates[kind] = (
                stats.bytes_per_sec,
                stats.frames_per_sec,
                time.monotonic(),
            )

    def _on_source_error(self, message: str, kind: SourceKind, gen: int) -> None:
        self._append_log(message)
        if self._source_gen.get(kind) != gen:
            return
        if self._closing:
            return
        if self._user_stopped:
            self._set_slot(kind, LinkState.DISCONNECTED, message)
            return
        if self._is_replay(kind):
            # A capture file cannot be retried -- there is nothing to reconnect.
            self._set_slot(kind, LinkState.DISCONNECTED, message)
            return
        self._set_slot(kind, LinkState.DEGRADED, message)
        self._schedule_retry(kind)

    def _on_source_finished(
        self, kind: SourceKind, gen: int, worker: StreamSource | RuViewWorker
    ) -> None:
        if self._sources.get(kind) is worker:
            self._sources.pop(kind, None)
            worker.deleteLater()
        if self._closing:
            return
        if self._source_gen.get(kind) != gen:
            return
        if self._user_stopped:
            self._set_slot(kind, LinkState.DISCONNECTED, "stopped")
            return
        if kind in self._kind_replay:
            self._kind_replay.discard(kind)
            self._replay_finished.add(kind)
            # The capture ended normally -- keep the last data on screen and
            # keep the pill in a replay state: DISCONNECTED would lie about
            # the data still being displayed.
            self._append_log("replay finished")
            self._set_slot(kind, LinkState.REPLAY, "replay finished")
            return
        if self._slot_state.get(kind) in (LinkState.DEGRADED, LinkState.DISCONNECTED):
            return
        self._set_slot(kind, LinkState.DEGRADED, "stream ended")
        self._schedule_retry(kind)

    # -- baud probe -------------------------------------------------------- #

    def _on_probe_result(self, kind: SourceKind, baud: int) -> None:
        if self._closing or self._user_stopped:
            return
        index = self._baud_combo.findData(int(baud))
        if index >= 0:
            self._baud_combo.setCurrentIndex(index)
        self._append_log(f"baud probe: {baud} baud works")
        port = self._kind_ports.get(kind) or self._selected_port()
        self._spawn_serial(kind, port, int(baud))

    def _on_probe_failed(self, kind: SourceKind, message: str) -> None:
        self._append_log(message)
        if self._closing or self._user_stopped:
            return
        if self._is_replay(kind):
            self._set_slot(kind, LinkState.DISCONNECTED, message)
            return
        self._set_slot(kind, LinkState.DEGRADED, message)
        self._schedule_retry(kind)

    def _on_probe_finished(self, kind: SourceKind, probe: BaudProbeThread) -> None:
        if self._probes.get(kind) is probe:
            self._probes.pop(kind, None)
            probe.deleteLater()

    # -- reconnect --------------------------------------------------------- #

    def _schedule_retry(self, kind: SourceKind) -> None:
        if self._closing or self._user_stopped:
            return
        if self._slot_state.get(kind) is LinkState.DISCONNECTED:
            return
        if self._is_replay(kind):
            return
        delay = BACKOFF_S[min(self._retry_attempts[kind], len(BACKOFF_S) - 1)]
        self._retry_attempts[kind] += 1
        self._retry_timers[kind].start(int(delay * 1000))
        self._set_slot(kind, LinkState.DEGRADED, f"retry in {delay:.1f} s")

    def _on_retry_timeout(self, kind: SourceKind) -> None:
        if self._closing or self._user_stopped:
            return
        port = self._kind_ports.get(kind) or self._selected_port()
        if not port:
            self._set_slot(kind, LinkState.DISCONNECTED, "no serial port selected")
            return
        self._set_slot(kind, LinkState.RECONNECTING, f"reconnecting to {port}")
        self._start_kind(kind, port, self._kind_bauds.get(kind) or self._selected_baud())

    # -- aggregate state ---------------------------------------------------- #

    def _set_slot(self, kind: SourceKind, state: LinkState, detail: str = "") -> None:
        """Update one source's state and re-aggregate the pill."""
        self._slot_state[kind] = state
        if detail:
            self._slot_detail[kind] = detail
        self._update_aggregate_state()

    def _update_aggregate_state(self) -> None:
        """The pill shows the worst per-source state."""
        worst_kind = max(
            _CONCRETE_KINDS,
            key=lambda k: _STATE_SEVERITY[
                self._slot_state.get(k, LinkState.DISCONNECTED)
            ],
        )
        worst = self._slot_state[worst_kind]
        self._set_state(worst, self._slot_detail.get(worst_kind, ""))
        self._update_fusion_indicator()

    def _source_state_text(self, kind: SourceKind) -> str:
        """Compact per-source status for the fusion indicator."""
        if kind in self._kind_replay:
            return "replay"
        state = self._slot_state.get(kind, LinkState.DISCONNECTED)
        if state is LinkState.STREAMING:
            return "live"
        if state in (
            LinkState.SCANNING,
            LinkState.CONNECTING,
            LinkState.PROBING_BAUD,
            LinkState.RECONNECTING,
        ):
            return "connecting"
        if state is LinkState.DEGRADED:
            return "degraded"
        if kind in self._replay_finished:
            return "finished"
        if self._sources.get(kind) is not None:
            return "live"
        return "waiting"

    def _update_fusion_indicator(self) -> None:
        """Show "LD6002: live | LD2450: waiting" in the bar (fusion view only)."""
        if not hasattr(self, "_fusion_sources_label"):
            return
        if self._view is not ViewMode.FUSION:
            self._fusion_sources_label.setVisible(False)
            return
        self._fusion_sources_label.setVisible(True)
        parts = [
            f"{name}: {self._source_state_text(kind)}"
            for kind, name in (
                (SourceKind.LD6002, "LD6002"),
                (SourceKind.RUVIEW, "LD2450"),
            )
        ]
        self._fusion_sources_label.setText("  |  ".join(parts))

    # ------------------------------------------------------------------ #
    # Refresh (100 ms timer)
    # ------------------------------------------------------------------ #

    def _refresh(self) -> None:
        now = time.monotonic()
        self._model.prune()
        self._tracking.distance.prune()
        self._check_link_health(now)
        if self._view is ViewMode.FUSION:
            self._update_fusion(now)
        elif self._view is ViewMode.LD2450:
            self._update_tracking_tiles(now)
            self._update_tracking_views()
        else:
            self._update_tiles(now)
            self._update_charts()
        self._update_diagnostics()
        self._update_status_bar()

    def _check_link_health(self, now: float) -> None:
        """Declare a silent port DEGRADED (per source, replays excluded)."""
        if self._user_stopped:
            return
        for kind in _CONCRETE_KINDS:
            if self._is_replay(kind):
                continue
            if self._slot_state.get(kind) is not LinkState.CONNECTING:
                continue
            if (now - self._last_frame_walls.get(kind, now)) < NO_DATA_TIMEOUT_S:
                continue
            message = f"no valid frames for {NO_DATA_TIMEOUT_S:.0f} s"
            self._append_log(message)
            self._set_slot(kind, LinkState.DEGRADED, message)
            self._schedule_retry(kind)

    def _series_state(
        self, series, now: float, empty: bool, decimals: int
    ) -> tuple[str, bool, float | None, str]:
        """``(text, dimmed, age, reason)`` for one KPI series.

        ``reason`` is one of ``"no-sample"``, ``"stale"``, ``"zero"`` or
        ``"ok"`` so the caller can pick the right sub-label.
        """
        sample = series.latest()
        if sample is None:
            return "—", True, None, "no-sample"
        age = now - sample.wall
        if age > STALE_AFTER_S:
            return "—", True, age, "stale"
        if empty and sample.value == 0:
            return "—", True, age, "zero"
        return f"{sample.value:.{decimals}f}", False, age, "ok"

    def _update_series_tiles(
        self, now: float, tiles: tuple[KpiTile, KpiTile, KpiTile],
        empty_sub: str = "not measuring",
    ) -> None:
        """Heart / breath / distance tiles from the vitals model.

        ``empty_sub`` is the sub-label shown when a series has no usable
        value: ``not measuring`` on the LD6002 page, ``not linked`` in fusion.
        """
        empty = self._model.is_empty()
        for tile, series, unit, decimals in (
            (tiles[0], self._model.heart, "bpm", 1),
            (tiles[1], self._model.breath, "rpm", 1),
            (tiles[2], self._model.distance, "cm", 1),
        ):
            text, dim, age, reason = self._series_state(series, now, empty, decimals)
            tile.set_value(text, unit)
            tile.set_dimmed(dim)
            if reason == "stale":
                tile.set_subtitle(f"stale ({age:.1f} s)")
            elif reason == "ok":
                tile.set_subtitle(f"{age:.1f} s ago")
            else:
                tile.set_subtitle(empty_sub)

    def _update_tiles(self, now: float) -> None:
        self._update_series_tiles(
            now, (self.heart_tile, self.breath_tile, self.distance_tile)
        )

        status_age = None
        if self._model.status_wall is not None:
            status_age = now - self._model.status_wall
        status_stale = status_age is None or status_age > STALE_AFTER_S
        self.status_tile.set_value(
            "—" if status_stale else self._model.status_label(), ""
        )
        self.status_tile.set_dimmed(status_stale)
        self.status_tile.set_subtitle(self._age_text(status_age, "not measuring"))

    def _age_text(self, age: float | None, none_text: str = "no data") -> str:
        if age is None:
            return none_text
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
        stale = self._tracking.stale(now)
        dim = stale or latest is None
        if latest is None:
            age_text = "not linked"
        elif stale:
            # "No data" (frames stopped) is different from "no target"
            # (frames arriving with zero targets): name it explicitly.
            age_text = f"no data ({age:.1f} s)"
        else:
            age_text = f"{age:.1f} s ago"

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
            self._tracking.tracks,
            stale=self._tracking.stale(),
            fps=self._tracking.fps(),
            age_s=self._tracking.age(),
        )

    def _update_fusion(self, now: float) -> None:
        """Feed the fusion engine with anything new and redraw the page."""
        self._update_series_tiles(
            now,
            (
                self._fusion_heart_tile,
                self._fusion_breath_tile,
                self._fusion_distance_tile,
            ),
            empty_sub="not linked",
        )
        self._update_tracking_tiles(now)

        latest = self._tracking.latest
        if latest is not None and latest.ts != self._fusion_last_track_ts:
            self._fusion_last_track_ts = latest.ts
            points = [(x / 1000.0, y / 1000.0) for x, y in latest.targets]
            self._fusion.ingest_ld2450(points, now)

        model = self._model
        heart = model.heart.latest()
        breath = model.breath.latest()
        dist = model.distance.latest()
        vitals_key = (
            heart.wall if heart is not None else None,
            breath.wall if breath is not None else None,
            dist.wall if dist is not None else None,
            model.status,
        )
        if vitals_key != self._fusion_last_vitals_key:
            self._fusion_last_vitals_key = vitals_key
            self._fusion.ingest_ld6002(
                hr=heart.value if heart is not None else None,
                br=breath.value if breath is not None else None,
                dist_m=(dist.value / 100.0) if dist is not None else None,
                status=model.status,
                t_mono=now,
            )

        snap = self._fusion.snapshot(now)
        self._last_fusion_snap = snap
        # The fusion map shows the Kalman tracks with their stable ids; the
        # identity layer stays exclusive to the LD2450 page. Each target
        # carries its real age so a frozen dot dims after TRACK_STALE_S even
        # while other tracks are live.
        targets = tuple(
            TrackedTarget(
                track_id=track.track_id,
                x_mm=track.x * 1000.0,
                y_mm=track.y * 1000.0,
                range_m=track.range_m,
                bearing_deg=track.bearing_deg,
                age_s=track.age_s,
                coasting=track.coasting,
            )
            for track in snap.tracks
        )
        self._fusion_map.set_targets(
            targets,
            # "No data" is a property of the stream, not of the target list:
            # with targets present but the stream stopped, the dots dim via
            # their per-track age and the header reads "no data (X s)".
            stale=self._tracking.stale(now),
        )

        vitals = snap.vitals
        provenance = vitals.provenance
        colour = _PROV_COLORS.get(provenance, MUTED)
        self._fusion_prov_label.setStyleSheet(
            f"color: {colour}; border-left: 2px solid {colour};"
        )
        if vitals.assigned_track_id is not None:
            self._fusion_prov_label.setText(
                f"{provenance}  ·  track #{vitals.assigned_track_id}"
            )
        else:
            self._fusion_prov_label.setText(provenance)
        link_text = "—" if provenance == "NO VITALS" else provenance
        self._fusion_link_tile.set_value(link_text, "")
        self._fusion_link_tile.set_dimmed(provenance == "NO VITALS")
        self._fusion_link_tile.set_subtitle(self._age_text(vitals.age_s, "not linked"))

    def _update_diagnostics(self) -> None:
        self._auto_follow_diag()
        kind = self._diag_kind
        stats = self._stats[kind]
        bps, fps, idle = self._rate_display(kind)
        idle_mark = " (idle)" if idle else ""
        if stats.bytes_total == 0:
            rate_bytes = rate_frames = "—"
        else:
            rate_bytes = f"{bps:.1f}{idle_mark}"
            rate_frames = f"{fps:.1f}{idle_mark}"
        values = {
            "rate_bytes": rate_bytes,
            "rate_frames": rate_frames,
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
        hex_text = self._format_hex(bytes(self._hex_tails[kind]))
        if hex_text != self._hex_texts[kind]:
            self._hex_texts[kind] = hex_text
            self._hex_view.setPlainText(hex_text)

    def _auto_follow_diag(self) -> None:
        """Point the diagnostics pane at the source that actually has data.

        Without an explicit user choice the pane follows the streaming source
        (the busiest one when both stream in fusion). A manual choice sticks,
        but never shows an empty pane while the other source has data.
        """
        stats = self._stats
        if self._diag_manual:
            if stats[self._diag_kind].bytes_total == 0:
                other = (
                    SourceKind.RUVIEW
                    if self._diag_kind is SourceKind.LD6002
                    else SourceKind.LD6002
                )
                if stats[other].bytes_total > 0:
                    self._diag_manual = False
                    self._set_diag_kind(other)
            return
        candidates = [
            k
            for k in _CONCRETE_KINDS
            if stats[k].bytes_total > 0
            and self._slot_state.get(k)
            in (LinkState.STREAMING, LinkState.REPLAY)
        ]
        if not candidates:
            candidates = [k for k in _CONCRETE_KINDS if stats[k].bytes_total > 0]
        if not candidates:
            return
        if len(candidates) == 1:
            target = candidates[0]
        else:
            target = max(
                candidates,
                key=lambda k: (stats[k].bytes_per_sec, stats[k].frames_total),
            )
        self._set_diag_kind(target)

    def _set_diag_kind(self, kind: SourceKind) -> None:
        """Switch the diagnostics source (combo stays in sync, no signals)."""
        if kind is self._diag_kind:
            return
        self._diag_kind = kind
        index = self._diag_combo.findData(kind.value)
        if index >= 0:
            self._diag_combo.blockSignals(True)
            self._diag_combo.setCurrentIndex(index)
            self._diag_combo.blockSignals(False)
        # Force the hex view to repaint with the newly selected tail.
        self._hex_texts[kind] = ""

    def _on_diag_kind_changed(self, index: int) -> None:
        data = self._diag_combo.itemData(index)
        try:
            kind = SourceKind(str(data))
        except ValueError:
            return
        self._diag_manual = True
        self._set_diag_kind(kind)
        self._update_diagnostics()

    @staticmethod
    def _format_hex(data: bytes) -> str:
        # 8 bytes per line: the pane is ~300 px wide and a 16-byte line does
        # not fit at the monospace size, which clipped the tail horizontally.
        lines = []
        for offset in range(0, len(data), 8):
            chunk = data[offset : offset + 8]
            hex_part = " ".join(f"{byte:02X}" for byte in chunk)
            text_part = "".join(
                chr(byte) if 32 <= byte < 127 else "." for byte in chunk
            )
            lines.append(f"{offset:04X}  {hex_part:<23}  {text_part}")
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
        lines = [
            "RuView Vitals diagnostics",
            f"generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
            f"state: {self._state.value}",
            f"port: {self._selected_port()} @ {self._selected_baud()}",
            "",
        ]
        for kind in _CONCRETE_KINDS:
            stats = self._stats[kind]
            bps, fps, idle = self._rate_display(kind)
            idle_mark = " (idle)" if idle else ""
            if stats.bytes_total == 0:
                rate_bytes = rate_frames = "-"
            else:
                rate_bytes = f"{bps:.1f}{idle_mark}"
                rate_frames = f"{fps:.1f}{idle_mark}"
            lines += [
                f"--- {kind.value} ---",
                f"bytes/s: {rate_bytes}",
                f"frames/s (ingest): {rate_frames}",
                f"bad checksums: {stats.bad_checksums}",
                f"dropped bytes: {stats.dropped_bytes}",
                f"buffered bytes: {stats.buffered_bytes}",
                f"last type: {stats.last_type_hex or '-'}",
                f"total bytes: {stats.bytes_total}",
                f"total frames: {stats.frames_total}",
                "",
                "--- last 64 bytes ---",
                self._format_hex(bytes(self._hex_tails[kind])),
                "",
            ]
        lines += ["--- module log ---", self._log_view.toPlainText()]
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
            LinkState.REPLAY,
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
        # The persisted view is applied but NOT pinned: a manual View-menu
        # choice is sticky, a restored one still yields to auto page switching.
        view_raw = str(self._settings.value("view", ViewMode.LD6002.value, type=str))
        try:
            self._set_view(ViewMode(view_raw))
        except ValueError:
            self._set_view(ViewMode.LD6002)
        self.target_map.set_range_m(
            self._settings.value("radar_range_m", 6.0, type=float)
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
        self._settings.setValue("view", self._view.value)
        self._settings.setValue("radar_range_m", self.target_map.range_m())
        self._settings.setValue("radar_trails", self.target_map.trails_enabled())

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt API
        """Deterministic teardown: stop the threads before the window dies."""
        self._closing = True
        for timer in self._retry_timers.values():
            timer.stop()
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
<h3>Views</h3>
<p><b>Ctrl+1</b> LD6002 vitals · <b>Ctrl+2</b> LD2450 tracking ·
<b>Ctrl+3</b> Fusion.</p>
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
device as a RuView node), or replay a capture with <code>--replay</code>.
The <b>View</b> menu switches between the LD6002 vitals page, the LD2450
tracking page and the <b>Fusion</b> page, which Kalman-fuses the LD2450
tracks with the LD6002 range (<b>Ctrl+1 / Ctrl+2 / Ctrl+3</b>).</p>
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





