"""Reusable widgets: KPI tile, link-state pill, chart panel and radar view."""

from __future__ import annotations

import math
from collections import deque
from typing import Final, Sequence

import pyqtgraph as pg
from PySide6.QtCore import QEvent, QPointF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPolygonF
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QGraphicsPolygonItem,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ruview_vitals.model import TRACK_STALE_S, TrackedTarget
from ruview_vitals.ui.theme import (
    BORDER,
    DIM,
    GRID,
    MUTED,
    PLOT,
    STATE_COLORS,
    TEXT,
)

__all__ = ["KpiTile", "StatePill", "ChartPanel", "RadarView"]


#: Font used for every numeric tick label (monospace per the design spec).
_TICK_FONT: Final[QFont] = QFont("Consolas", 8)


class KpiTile(QFrame):
    """A single KPI: uppercase caption, monospace value, unit and sub-label.

    Empty state: value ``—`` with the unit hidden and a reason in the
    sub-label (``not measuring`` / ``not linked``), so no stray unit ever
    floats at the tile edge.
    """

    def __init__(self, title: str, unit: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("KpiTile")
        self.setMinimumHeight(88)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

        self._title = title
        self._unit = unit

        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(2)

        self.title_label = QLabel(title.upper())
        self.title_label.setObjectName("KpiTitle")

        value_row = QHBoxLayout()
        value_row.setSpacing(6)
        value_row.setContentsMargins(0, 0, 0, 0)

        self.value_label = QLabel("—")
        self.value_label.setObjectName("KpiValue")
        self.value_label.setMinimumWidth(76)
        self.value_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        self.unit_label = QLabel(unit)
        self.unit_label.setObjectName("KpiUnit")
        self.unit_label.setAlignment(Qt.AlignLeft | Qt.AlignBottom)

        value_row.addWidget(self.value_label)
        value_row.addWidget(self.unit_label)
        value_row.addStretch(1)

        self.sub_label = QLabel("")
        self.sub_label.setObjectName("KpiSub")

        layout.addWidget(self.title_label)
        layout.addLayout(value_row)
        layout.addWidget(self.sub_label)
        layout.addStretch(1)

    # -- API ---------------------------------------------------------------- #

    @property
    def title(self) -> str:
        """The caption of the tile."""
        return self._title

    def set_value(self, text: str, unit: str | None = None) -> None:
        """Set the displayed value (already formatted).

        The unit is hidden whenever the value is the ``—`` placeholder or the
        unit text is empty, so the empty state never shows a floating unit.
        """
        if text != self.value_label.text():
            self.value_label.setText(text)
        if unit is not None and unit != self.unit_label.text():
            self.unit_label.setText(unit)
        self.unit_label.setVisible(bool(self.unit_label.text()) and text != "—")

    def set_subtitle(self, text: str) -> None:
        """Set the small line below the value."""
        if text != self.sub_label.text():
            self.sub_label.setText(text)

    def set_dimmed(self, dimmed: bool) -> None:
        """Grey the value out (stale or not applicable)."""
        dimmed = bool(dimmed)
        if dimmed == getattr(self, "_dimmed", None):
            return
        self._dimmed = dimmed
        self.value_label.setProperty("dim", "true" if dimmed else "false")
        self.value_label.style().unpolish(self.value_label)
        self.value_label.style().polish(self.value_label)
        self.sub_label.setStyleSheet(f"color: {MUTED};" if dimmed else "")

    def value(self) -> str:
        """The text currently shown as the value."""
        return self.value_label.text()


class StatePill(QLabel):
    """The link-state badge: uppercase text with a 2 px colour rule.

    Kept the historical class name (public API); it renders as a compact
    CAD-style status badge, not a filled pill.
    """

    def __init__(self, state: str = "DISCONNECTED", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("StatePill")
        self.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        self.setMinimumWidth(104)
        self.set_state(state)

    def set_state(self, state: str) -> None:
        """Update the text and the accent colour of the badge."""
        colour = STATE_COLORS.get(state, MUTED)
        self.setText(state.replace("_", " "))
        self.setStyleSheet(
            f"color: {colour};"
            f" border-left: 2px solid {colour};"
            " padding: 2px 0 2px 8px;"
            " font-size: 10px;"
            " font-weight: 600;"
            " letter-spacing: 1px;"
        )


class ChartPanel(QFrame):
    """One pyqtgraph plot with a fixed y-range and a scrolling x-window."""

    def __init__(
        self,
        title: str,
        unit: str,
        y_range: tuple[float, float],
        colour: str,
        window_s: float = 60.0,
        auto_y: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ChartPanel")
        self._y_range = (float(y_range[0]), float(y_range[1]))
        #: Grow the upper bound to fit the data instead of clipping a flat line
        #: at the bottom of a range sized for the sensor's theoretical maximum.
        self._auto_y = bool(auto_y)
        self._window_s = float(window_s)
        self._point_count = 0
        self._first_x: float | None = None
        self._last_xs: Sequence[float] | None = None
        self._last_ys: Sequence[float] | None = None
        self._last_ref: float | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 6)
        layout.setSpacing(2)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title_label = QLabel(title.upper())
        title_label.setObjectName("ChartTitle")
        unit_label = QLabel(unit)
        unit_label.setObjectName("ChartUnit")
        header.addWidget(title_label)
        header.addSpacing(8)
        header.addWidget(unit_label)
        header.addStretch(1)
        layout.addLayout(header)

        self.plot = pg.PlotWidget(background=PLOT)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=True, y=True, alpha=0.3)
        self.plot.setAntialiasing(False)
        self.plot.getPlotItem().setContentsMargins(0, 0, 0, 0)

        axis_left = self.plot.getAxis("left")
        axis_left.setTextPen(pg.mkPen(MUTED))
        axis_left.setPen(pg.mkPen(BORDER))
        axis_left.setStyle(tickFont=_TICK_FONT)
        axis_bottom = self.plot.getAxis("bottom")
        axis_bottom.setTextPen(pg.mkPen(MUTED))
        axis_bottom.setPen(pg.mkPen(BORDER))
        axis_bottom.setStyle(tickFont=_TICK_FONT)
        axis_bottom.setLabel("seconds", color=MUTED, size="8pt")

        self.curve = self.plot.plot(
            pen=pg.mkPen(color=colour, width=2),
            antialias=False,
        )
        # pyqtgraph 0.14 renamed the ``mode`` keyword of setDownsampling to
        # ``method`` ("peak" keeps the spikes visible when the window is dense).
        self.curve.setDownsampling(auto=True, method="peak")
        self.curve.setClipToView(True)
        self.plot.setYRange(self._y_range[0], self._y_range[1], padding=0)
        self.plot.setXRange(-self._window_s, 0.0, padding=0)

        layout.addWidget(self.plot, 1)

    # -- API ---------------------------------------------------------------- #

    def set_data(
        self,
        xs: Sequence[float],
        ys: Sequence[float],
        t_ref: float | None = None,
    ) -> None:
        """Replace the plotted data (called from the GUI timer only).

        The x axis is relative: ``t_ref`` (default: newest sample) becomes 0 s
        and older samples are negative, so live monotonic timestamps never
        show up as huge axis labels.
        """
        if t_ref is None:
            t_ref = xs[-1] if len(xs) else 0.0
        # RollingSeries hands out the same cached list until a sample changes,
        # so identity is a free dirty check: 10 redraws/s become 0 when idle.
        if xs is self._last_xs and ys is self._last_ys and t_ref == self._last_ref:
            return
        self._last_xs = xs
        self._last_ys = ys
        self._last_ref = t_ref
        self._first_x = xs[0] if len(xs) else None
        self.curve.setData([x - t_ref for x in xs], list(ys))
        self._point_count = len(xs)
        if self._auto_y:
            self._grow_y(ys)

    def _grow_y(self, ys: Sequence[float]) -> None:
        """Widen the y range to a round bound above the current data."""
        top = self._y_range[1]
        data_top = max((y for y in ys if math.isfinite(y)), default=top)
        if data_top * 1.1 > top:
            top = math.ceil(data_top * 1.1 / 50.0) * 50.0
            self._y_range = (self._y_range[0], top)
            self.plot.setYRange(self._y_range[0], top, padding=0)

    def point_count(self) -> int:
        """Number of points currently drawn."""
        return self._point_count

    def set_window(self, t_max: float) -> None:
        """Set the visible span, keeping the newest sample at the right edge.

        Short captures (a 6 s replay, the first seconds of a live stream) use a
        span as wide as the data instead of squeezing it into the last sliver
        of a 60 s window. ``t_max`` is only used to measure age because plotted
        x values are already relative.
        """
        span = self._window_s
        if self._first_x is not None:
            span = min(self._window_s, max(t_max - self._first_x, 5.0))
        self.plot.setXRange(-span, 0.0, padding=0)

#: Per-target colours (LD2450 reports at most three targets). A target's
#: colour follows its *track id* (``id % 3``), so a colour stays with a
#: person even when the sensor reshuffles its slots.
TARGET_COLORS: Final[tuple[str, str, str]] = ("#4ea1ff", "#ffb84e", "#5ee0a0")
#: Selectable display ranges, metres. The official LD2450 maximum is 6 m;
#: 8 m is kept as an explicitly labelled "wide / beyond spec" option.
RANGE_CHOICES_M: Final[tuple[float, ...]] = (2.0, 4.0, 6.0, 8.0)
#: Official sensor field of view (azimuth) and maximum range.
FOV_DEG: Final[float] = 60.0
SPEC_RANGE_M: Final[float] = 6.0
#: Horizontal half-extent of the sensor fan at the display radius: the +/-60
#: deg arc tips sit at ``sin(60 deg) * r``.
_FAN_X_FACTOR: Final[float] = math.sin(math.radians(FOV_DEG))
#: Small margin so the arc tips and spoke labels never touch the plot edge.
_FAN_MARGIN: Final[float] = 1.02
#: Width / height of the visible fan (2 * sin(60 deg), with margin).
_FAN_ASPECT: Final[float] = 2.0 * _FAN_X_FACTOR * _FAN_MARGIN
#: Axis overhead inside the PlotWidget (px), used to size the widget so the
#: ViewBox itself has the fan aspect.
_AXIS_W: Final[float] = 46.0
_AXIS_H: Final[float] = 58.0
#: Faint pen for the polar grid.
_GRID_PEN = None  # built in RadarView (needs pg)


class RadarView(QFrame):
    """Polar radar display for the LD2450 targets.

    The sensor sits at the bottom centre (origin), ``y`` points into the room,
    ``x`` is lateral. Rings mark whole metres, spokes mark the bearing, each
    target is drawn as a coloured dot labelled ``P1``-``P3`` and its coordinates
    are printed in a fixed readout row above the plot, so the numbers stay put
    while the dots move.
    """

    #: Emitted when the user picks another display range (metres).
    range_changed = Signal(float)
    #: Emitted when the trail toggle changes.
    trails_changed = Signal(bool)

    def __init__(
        self,
        range_m: float = 6.0,
        colour: str = "#4ea1ff",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ChartPanel")
        self._colour = colour
        self._range_m = 0.0
        self._point_count = 0
        self._view_half_x = 0.0
        self._view_y_top = 0.0
        self._signature: tuple[bool, tuple[tuple[int, float, float, bool], ...], float | None, float | None] | None = None
        self._targets_m: tuple[tuple[float, float], ...] = ()
        self._tracked: tuple[TrackedTarget, ...] = ()
        self._rings: list[pg.PlotDataItem] = []
        self._ring_labels: list[pg.TextItem] = []
        self._spokes: list[pg.PlotDataItem] = []
        self._spoke_labels: list[pg.TextItem] = []
        self._fov_items: list[QGraphicsPolygonItem] = []
        self._spec_items: list[object] = []
        # Trails are keyed by *track id*, so a trail follows the person, not
        # the sensor slot the person happens to occupy this frame.
        self._trails: dict[int, deque[tuple[float, float]]] = {}
        self._trail_items: dict[int, pg.PlotDataItem] = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 6)
        layout.setSpacing(4)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title_label = QLabel("Radar")
        title_label.setObjectName("ChartTitle")
        unit_label = QLabel("x / y, m  ·  +x right  ·  +y forward")
        unit_label.setObjectName("ChartUnit")
        self.info_label = QLabel("no data")
        self.info_label.setStyleSheet(f"color: {MUTED};")
        header.addWidget(title_label)
        header.addSpacing(8)
        header.addWidget(unit_label)
        header.addStretch(1)
        header.addWidget(self.info_label)
        layout.addLayout(header)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(6)
        range_caption = QLabel("Range")
        range_caption.setStyleSheet(f"color: {MUTED}; font-size: 10px;")
        self.range_combo = QComboBox()
        for value in RANGE_CHOICES_M:
            label = f"{value:g} m" + ("  (wide)" if value >= 8.0 else "")
            self.range_combo.addItem(label, value)
        self.range_combo.setFixedWidth(96)
        self.range_combo.currentIndexChanged.connect(self._on_range_combo)
        self.trails_check = QCheckBox("Trails")
        self.trails_check.setToolTip(
            "Draw a short fading track behind each target"
        )
        self.trails_check.toggled.connect(self._on_trails_toggled)
        controls.addWidget(range_caption)
        controls.addWidget(self.range_combo)
        controls.addSpacing(10)
        controls.addWidget(self.trails_check)
        controls.addStretch(1)
        layout.addLayout(controls)

        self.plot = pg.PlotWidget(background=PLOT)
        self.plot.setMenuEnabled(False)
        self.plot.setMouseEnabled(x=False, y=False)
        self.plot.showGrid(x=False, y=False)
        self.plot.setAntialiasing(True)
        self.plot.getPlotItem().setContentsMargins(0, 0, 0, 0)
        # Aspect lock (not a hard width cap) keeps the rings circular while
        # the plot takes every pixel the console does not need.
        self.plot.setAspectLocked(True)
        # Re-fit the fan geometry whenever the plot area is resized.
        self.plot.installEventFilter(self)
        self.plot.setLabel("bottom", "x (m)", color=MUTED, size="8pt")
        self.plot.setLabel("left", "y (m)", color=MUTED, size="8pt")
        for axis in ("left", "bottom"):
            item = self.plot.getAxis(axis)
            item.setTextPen(pg.mkPen(MUTED))
            item.setPen(pg.mkPen(GRID))
            item.setStyle(tickFont=_TICK_FONT)

        self._scatter = pg.ScatterPlotItem(size=12, symbol="o")
        self.plot.addItem(self._scatter)

        self._labels: list[pg.TextItem] = []
        for _index in range(3):
            label = pg.TextItem(anchor=(0.5, 1.4))
            label.setVisible(False)
            self.plot.addItem(label)
            self._labels.append(label)

        self._origin = pg.ArrowItem(
            angle=90,
            headLen=10,
            tailLen=0,
            tipAngle=35,
            brush=pg.mkBrush(colour),
            pen=pg.mkPen(None),
        )
        self._origin.setPos(0.0, 0.0)
        self.plot.addItem(self._origin)
        self._origin_label = pg.TextItem(
            "sensor", color=MUTED, anchor=(1.0, 0.5)
        )
        self.plot.addItem(self._origin_label)

        # Fixed-width console column: the plot takes the rest of the panel,
        # so there is no dead strip between radar and readouts.
        console_panel = QWidget()
        console_panel.setFixedWidth(332)
        console = QVBoxLayout(console_panel)
        console.setContentsMargins(0, 2, 0, 0)
        console.setSpacing(4)
        console_caption = QLabel("TARGETS")
        console_caption.setObjectName("DiagCaption")
        console.addWidget(console_caption)
        self._console_note = QLabel("bearing: positive right · ids persist ~0.5 s")
        self._console_note.setObjectName("DiagCaption")
        console.addWidget(self._console_note)
        self._target_table = self._build_target_table()
        console.addWidget(self._target_table)
        console.addStretch(1)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        body.addWidget(self.plot, 1)
        body.addWidget(console_panel, 0)

        layout.addLayout(body, 1)

        self.set_range_m(range_m, emit=False)

    #: Console column widths (px): ID | x | y | r | bearing | state.
    #: "coast 0.3s" (10 chars at 11 px mono + padding) needs ~74 px -- the
    #: old 72 px State column clipped it to "coast _".
    _CONSOLE_WIDTHS: Final[tuple[int, ...]] = (34, 48, 48, 44, 44, 88)

    @staticmethod
    def _build_target_table() -> QTableWidget:
        """The fixed 3-row target console: ID | x | y | r | Brg | State.

        ASCII-only header (``Brg``) so no glyph can be mis-encoded, fixed
        column widths and a fixed table size, so the layout never jumps.
        Data cells are right-aligned monospace; the headers follow the data
        alignment (ID stays left, like its values).
        """
        table = QTableWidget(3, 6)
        table.setObjectName("TargetTable")
        table.setHorizontalHeaderLabels(
            ("ID", "x (m)", "y (m)", "r (m)", "Brg", "State")
        )
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(20)
        table.horizontalHeader().setFixedHeight(22)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        table.horizontalHeader().setStretchLastSection(False)
        for column, width in enumerate(RadarView._CONSOLE_WIDTHS):
            table.setColumnWidth(column, width)
            header_item = table.horizontalHeaderItem(column)
            if header_item is not None:
                header_item.setTextAlignment(
                    (Qt.AlignLeft if column == 0 else Qt.AlignRight)
                    | Qt.AlignVCenter
                )
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        for column, width in enumerate(RadarView._CONSOLE_WIDTHS):
            table.setColumnWidth(column, width)
        table.setFixedHeight(22 + 3 * 20 + 2)
        table.setFixedWidth(sum(RadarView._CONSOLE_WIDTHS) + 2)
        for row in range(3):
            id_item = QTableWidgetItem("—")
            id_item.setForeground(QColor(MUTED))
            id_item.setTextAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            table.setItem(row, 0, id_item)
            for column in range(1, 6):
                cell = QTableWidgetItem("—")
                cell.setForeground(QColor(DIM))
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                table.setItem(row, column, cell)
        return table

    # -- grid --------------------------------------------------------------- #

    def _clear_grid(self) -> None:
        for item in (
            *self._rings,
            *self._ring_labels,
            *self._spokes,
            *self._spoke_labels,
            *self._fov_items,
            *self._spec_items,
        ):
            self.plot.removeItem(item)
        self._rings.clear()
        self._ring_labels.clear()
        self._spokes.clear()
        self._spoke_labels.clear()
        self._fov_items.clear()
        self._spec_items.clear()

    def _build_grid(self) -> None:
        self._clear_grid()
        r = self._range_m
        ring_pen = pg.mkPen(GRID, width=1)
        spoke_pen = pg.mkPen(GRID, width=1, style=Qt.DotLine)
        # Ring labels live up-left of the boresight (bearing -45 deg in this
        # display's (sin, cos) convention): away from where targets cluster,
        # away from the "6 m spec" arc label at +30 deg.
        label_angle = math.radians(-45.0)
        has_spec_arc = r >= SPEC_RANGE_M - 1e-6
        ring = 1.0
        while ring <= r + 1e-6:
            # At range 6 m the outer ring *is* the spec arc; drawing both
            # doubles the line and the two labels collided at the top.
            if has_spec_arc and abs(ring - SPEC_RANGE_M) < 1e-6:
                ring += 1.0
                continue
            steps = max(48, int(ring * 24))
            xs = [ring * math.cos(2 * math.pi * i / steps) for i in range(steps + 1)]
            ys = [ring * math.sin(2 * math.pi * i / steps) for i in range(steps + 1)]
            item = pg.PlotDataItem(xs, ys, pen=ring_pen)
            item.setZValue(-10)
            self.plot.addItem(item)
            self._rings.append(item)

            label = pg.TextItem(
                f"{ring:g} m", color=MUTED, anchor=(1.0, 0.5)
            )
            label.setPos(ring * math.sin(label_angle), ring * math.cos(label_angle))
            self.plot.addItem(label)
            self._ring_labels.append(label)
            ring += 1.0

        for degrees in (-60, -30, 0, 30, 60):
            rad = math.radians(degrees)
            dx = r * math.sin(rad)
            dy = r * math.cos(rad)
            item = pg.PlotDataItem([0.0, dx], [0.0, dy], pen=spoke_pen)
            item.setZValue(-11)
            self.plot.addItem(item)
            self._spokes.append(item)

            text = "0°" if degrees == 0 else f"{degrees:+d}°"
            if degrees == 0:
                continue
            label = pg.TextItem(text, color=MUTED, anchor=(0.5, 0.5))
            label.setPos(dx * 0.93, dy * 0.93)
            self.plot.addItem(label)
            self._spoke_labels.append(label)

        self._build_fov_shading(r)
        if r >= SPEC_RANGE_M - 1e-6:
            self._build_spec_arc()

        # Left of the sensor arrow: the right side is where near-origin
        # targets and their labels live.
        self._origin_label.setPos(-0.18, 0.18)

    def _build_fov_shading(self, r: float) -> None:
        """Shade the wedges outside the +/-60 deg field of view.

        Two closed polygons (origin + arc from the FOV edge to the side) are
        drawn as plain QGraphicsPolygonItems in data coordinates; the ViewBox
        transform maps them like any other child item.
        """
        shade = QColor(0, 0, 0, 110)
        for sign in (1.0, -1.0):
            points = [QPointF(0.0, 0.0)]
            steps = 16
            for i in range(steps + 1):
                angle = math.radians(
                    sign * (FOV_DEG + (90.0 - FOV_DEG) * i / steps)
                )
                points.append(QPointF(r * math.sin(angle), r * math.cos(angle)))
            item = QGraphicsPolygonItem(QPolygonF(points))
            item.setBrush(pg.mkBrush(shade))
            item.setPen(pg.mkPen(None))
            item.setZValue(-12)
            self.plot.addItem(item)
            self._fov_items.append(item)

    def _build_spec_arc(self) -> None:
        """Dashed arc at the official 6 m maximum, labelled "6 m spec"."""
        steps = 48
        xs = []
        ys = []
        for i in range(steps + 1):
            angle = math.radians(-FOV_DEG + 2 * FOV_DEG * i / steps)
            xs.append(SPEC_RANGE_M * math.sin(angle))
            ys.append(SPEC_RANGE_M * math.cos(angle))
        item = pg.PlotDataItem(
            xs, ys, pen=pg.mkPen("#ffb020", width=1, style=Qt.DashLine)
        )
        item.setZValue(-9)
        self.plot.addItem(item)
        self._spec_items.append(item)
        label = pg.TextItem("6 m spec", color="#ffb020", anchor=(0.5, 0.5))
        label.setPos(
            SPEC_RANGE_M * math.sin(math.radians(30.0)) * 0.72,
            SPEC_RANGE_M * math.cos(math.radians(30.0)) * 0.72,
        )
        self.plot.addItem(label)
        self._spec_items.append(label)

    def _apply_view(self) -> None:
        """Fit the 0..r sensor fan exactly, sensor on the bottom edge.

        Geometry (aspect locked, so rings stay circular):

        * ``y`` starts at **0** -- the sensor sits on the bottom edge, no
          phantom space behind it (the old view drifted to y = -1..7).
        * ``x`` spans the fan width ``2*sin(60 deg)*r`` so the +/-60 deg arc
          and the 6 m spec label sit fully inside the plot.
        * Aspect lock forces ``y_span * (w/h) == x_span``; whichever span the
          widget shape demands more of wins, and the surplus goes to the
          *top* (empty sky above the fan), never below the sensor.
        """
        r = self._range_m
        vb = self.plot.getViewBox()
        width = float(vb.width())
        height = float(vb.height())
        if width <= 1.0 or height <= 1.0:
            # Not laid out yet (first build / hidden): sane fallback, the
            # deferred resize refit corrects it once the widget has a size.
            ratio = _FAN_ASPECT
        else:
            ratio = width / height
        fan_half_x = _FAN_X_FACTOR * _FAN_MARGIN * r
        y_span = max(r, 2.0 * fan_half_x / ratio)
        x_half = max(fan_half_x, 0.5 * y_span * ratio)
        self._view_half_x = x_half
        self._view_y_top = y_span
        self.plot.setXRange(-x_half, x_half, padding=0)
        self.plot.setYRange(0.0, y_span, padding=0)

    def _fit_plot(self) -> None:
        """Size the plot to the 1.77:1 sensor fan so the view has no dead sky.

        A +/-60 deg fan that is r deep is ``2*sin(60)*r`` wide. When the panel
        is proportionally taller (which it usually is), an aspect-locked
        ViewBox either letterboxes the sides or grows the y range past ``r``
        -- the old view showed 0..9 m for a 6 m sensor. Fixing the plot's own
        aspect keeps ``y == 0..r`` exactly and centres the fan.
        """
        console = self._target_table.width() + 24
        avail_w = max(240.0, self.width() - console - 12.0)
        avail_h = max(180.0, float(self.plot.height() or avail_w / _FAN_ASPECT))
        # pyqtgraph reserves room for the axes inside the widget, so the
        # ViewBox is smaller than the widget by roughly these amounts; solve
        # for the widget height that makes the *content* 1.77:1.
        width = avail_w
        height = _AXIS_H + (width - _AXIS_W) / _FAN_ASPECT
        if height > avail_h:
            height = avail_h
            width = _AXIS_W + (height - _AXIS_H) * _FAN_ASPECT
        if (
            abs(self.plot.width() - width) > 2
            or abs(self.plot.height() - height) > 2
        ):
            self.plot.setFixedSize(int(width), int(height))

    def eventFilter(self, obj, event) -> bool:  # noqa: N802 - Qt naming
        """Re-fit the view after the plot widget is (re)laid out."""
        if obj is self.plot and event.type() == QEvent.Type.Resize:
            # Deferred: the ViewBox geometry is only up to date once Qt has
            # finished this layout pass.
            QTimer.singleShot(0, self._refit)
        return super().eventFilter(obj, event)

    def _refit(self) -> None:
        """Match the plot to the fan aspect, then set the exact 0..r view."""
        self._fit_plot()
        self._apply_view()

    # -- public API --------------------------------------------------------- #

    def range_m(self) -> float:
        """Current display radius in metres."""
        return self._range_m

    def set_range_m(self, value: float, *, emit: bool = True) -> None:
        """Change the display radius (clamped to 2-8 m)."""
        new = max(RANGE_CHOICES_M[0], min(RANGE_CHOICES_M[-1], float(value)))
        index = self.range_combo.findData(new)
        if index >= 0 and self.range_combo.currentIndex() != index:
            self.range_combo.blockSignals(True)
            self.range_combo.setCurrentIndex(index)
            self.range_combo.blockSignals(False)
        if new == self._range_m and self._rings:
            if emit:
                self.range_changed.emit(new)
            return
        self._range_m = new
        self._build_grid()
        self._apply_view()
        self._signature = None
        self._trails.clear()
        for item in self._trail_items.values():
            item.setVisible(False)
        if emit:
            self.range_changed.emit(new)

    def trails_enabled(self) -> bool:
        """``True`` when target trails are drawn."""
        return self.trails_check.isChecked()

    def set_trails(self, enabled: bool) -> None:
        """Enable or disable the target trails."""
        if self.trails_check.isChecked() != bool(enabled):
            self.trails_check.blockSignals(True)
            self.trails_check.setChecked(bool(enabled))
            self.trails_check.blockSignals(False)
        self._apply_trails_visibility()

    def _on_range_combo(self, index: int) -> None:
        value = self.range_combo.itemData(index)
        if value is not None:
            self.set_range_m(float(value))

    def _on_trails_toggled(self, checked: bool) -> None:
        self._apply_trails_visibility()
        self.trails_changed.emit(bool(checked))

    def _apply_trails_visibility(self) -> None:
        enabled = self.trails_check.isChecked()
        current = {t.track_id for t in self._tracked}
        for tid, item in self._trail_items.items():
            item.setVisible(enabled and tid in current)
        if not enabled:
            self._trails.clear()

    def set_targets(
        self,
        targets: Sequence[TrackedTarget],
        stale: bool = False,
        fps: float | None = None,
        age_s: float | None = None,
    ) -> None:
        """Draw identity-tracked targets.

        Args:
            targets: :class:`~ruview_vitals.model.TrackedTarget` snapshots
                (sorted by track id); each is drawn as a dot labelled with
                its stable ``#id``.
            stale: ``True`` when no frames arrived within the tracking
                staleness window ("no data"). The last known targets are
                *dimmed*, never cleared, so a blackout is obvious without
                wiping the readouts.
            fps: Measured packet rate, shown in the header.
            age_s: Age of the newest frame, shown when stale.
        """
        tracked = tuple(targets)
        signature = (
            bool(stale),
            tuple(
                (t.track_id, round(t.x_mm, 1), round(t.y_mm, 1), t.coasting)
                for t in tracked
            ),
            None if fps is None else round(fps, 1),
            None if age_s is None else round(age_s, 2),
        )
        if signature == self._signature:
            return
        self._signature = signature
        self._tracked = tracked

        targets_m = tuple((t.x_mm / 1000.0, t.y_mm / 1000.0) for t in tracked)
        self._targets_m = targets_m
        self._point_count = len(tracked)

        # Per-target staleness: a track whose last fix is older than
        # TRACK_STALE_S is drawn dimmed even while other targets are live
        # ("frozen dot"), and a global no-data window dims everything.
        aged = tuple(
            bool(stale) or (t.age_s > TRACK_STALE_S) for t in tracked
        )

        xs = [point[0] for point in targets_m]
        ys = [point[1] for point in targets_m]
        brushes = [
            pg.mkBrush(
                self._dim_colour(TARGET_COLORS[t.track_id % 3])
                if aged[index]
                else TARGET_COLORS[t.track_id % 3]
            )
            for index, t in enumerate(tracked)
        ]
        pen = pg.mkPen(PLOT, width=1)
        self._scatter.setData(x=xs, y=ys, brush=brushes, pen=pen)

        offset = 0.05 * self._range_m
        for index, label in enumerate(self._labels):
            if index < len(tracked):
                target = tracked[index]
                x, y = targets_m[index]
                # Up-right of the dot, clamped inside the plot; near the
                # right edge the label flips to extend up-left instead.
                lx = min(max(x + 0.4 * offset, -self._view_half_x + 0.35), self._view_half_x - 0.35)
                ly = min(max(y + 0.4 * offset, 0.15), self._view_y_top - 0.35)
                if lx > 0.72 * self._view_half_x:
                    label.setAnchor((1.0, 1.0))
                else:
                    label.setAnchor((0.0, 1.0))
                label.setPos(lx, ly)
                colour = (
                    MUTED
                    if aged[index]
                    else TARGET_COLORS[target.track_id % 3]
                )
                label.setHtml(
                    f'<span style="color:{colour};'
                    f'font-size:9pt;font-weight:600">#{target.track_id}</span>'
                )
                label.setVisible(True)
            else:
                label.setVisible(False)

        self._update_readouts(tracked, stale, aged)

        self._update_trails(tracked, stale)

        self._update_info_label(tracked, stale, fps, age_s)

    @staticmethod
    def _dim_colour(colour: str) -> QColor:
        """A translucent version of ``colour`` for the no-data state."""
        dimmed = QColor(colour)
        dimmed.setAlpha(90)
        return dimmed

    def _update_trails(
        self, tracked: tuple[TrackedTarget, ...], stale: bool
    ) -> None:
        """Append trail points keyed by track id; prune expired ids."""
        enabled = self.trails_check.isChecked()
        current = {t.track_id for t in tracked}
        for tid in [tid for tid in self._trails if tid not in current]:
            self._trails.pop(tid, None)
            item = self._trail_items.pop(tid, None)
            if item is not None:
                item.setVisible(False)
        if stale or not enabled:
            for item in self._trail_items.values():
                item.setVisible(False)
            return
        for target in tracked:
            trail = self._trails.setdefault(target.track_id, deque(maxlen=24))
            trail.append((target.x_mm / 1000.0, target.y_mm / 1000.0))
            item = self._trail_items.get(target.track_id)
            if item is None:
                item = pg.PlotDataItem(
                    pen=pg.mkPen(TARGET_COLORS[target.track_id % 3], width=1)
                )
                self.plot.addItem(item)
                self._trail_items[target.track_id] = item
            item.setData(
                [point[0] for point in trail], [point[1] for point in trail]
            )
            item.setVisible(True)

    def _update_info_label(
        self,
        tracked: tuple[TrackedTarget, ...],
        stale: bool,
        fps: float | None,
        age_s: float | None,
    ) -> None:
        # The rate is the app's *ingest* rate: under ``--speed 8`` a replay
        # shows ~8x the sensor's real fps, so it is labelled as ingest.
        fps_part = f" · {fps:.1f} frames/s (ingest)" if fps else ""
        if stale:
            age_part = f" ({age_s:.1f} s)" if age_s is not None else ""
            self.info_label.setText(f"no data{age_part}")
        elif not tracked:
            self.info_label.setText(f"no targets{fps_part}")
        else:
            nearest = min(t.range_m for t in tracked)
            noun = "target" if len(tracked) == 1 else "targets"
            self.info_label.setText(
                f"{len(tracked)} {noun} · nearest {nearest:.2f} m{fps_part}"
            )

    def _update_readouts(
        self,
        tracked: tuple[TrackedTarget, ...],
        stale: bool,
        aged: tuple[bool, ...] = (),
    ) -> None:
        """Write one console row per tracked target; empty rows are dimmed.

        On stale ("no data") the populated rows keep their last values but
        are dimmed and the state column reads ``no data`` -- the console is
        never wiped to blanks while the KPIs still show numbers. Coasting or
        aged (> TRACK_STALE_S) rows are dimmed too, matching the dot.
        """
        for row in range(3):
            id_item = self._target_table.item(row, 0)
            if row < len(tracked):
                target = tracked[row]
                row_aged = bool(aged[row]) if row < len(aged) else False
                stale_row = stale or row_aged
                state_text = (
                    "no data"
                    if stale
                    else (
                        "live"
                        if not (target.coasting or row_aged)
                        else f"coast {target.age_s:.1f}s"
                    )
                )
                values = (
                    f"{target.x_mm / 1000.0:+.2f}",
                    f"{target.y_mm / 1000.0:+.2f}",
                    f"{target.range_m:.2f}",
                    f"{target.bearing_deg:+.0f}",
                    state_text,
                )
                colour = MUTED if stale_row else TEXT
                id_item.setText(f"#{target.track_id}")
                id_item.setForeground(
                    QColor(
                        MUTED
                        if stale_row
                        else TARGET_COLORS[target.track_id % 3]
                    )
                )
            else:
                values = ("—", "—", "—", "—", "—")
                colour = DIM
                id_item.setText("—")
                id_item.setForeground(QColor(MUTED))
            for column, text in enumerate(values, start=1):
                cell = self._target_table.item(row, column)
                cell.setText(text)
                cell.setForeground(QColor(colour))

    def readout_text(self, index: int) -> str:
        """One console row as a single space-joined string (tests, exports)."""
        row = max(0, index)
        cells = [self._target_table.item(row, col).text() for col in range(6)]
        return " ".join(cells)

    def clear(self) -> None:
        """Drop every target from the display."""
        self.set_targets(())

    def point_count(self) -> int:
        """Number of targets currently drawn."""
        return self._point_count

