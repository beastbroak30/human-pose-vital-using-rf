"""Reusable widgets: KPI tile, link-state pill, chart panel and radar view."""

from __future__ import annotations

import math
from collections import deque
from typing import Final, Sequence

import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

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

#: Per-target colours and names (LD2450 reports at most three targets).
TARGET_COLORS: Final[tuple[str, str, str]] = ("#4ea1ff", "#ffb84e", "#5ee0a0")
TARGET_NAMES: Final[tuple[str, str, str]] = ("P1", "P2", "P3")
#: Selectable display ranges, metres (LD2450: x +/-5.5 m, y 0-8 m).
RANGE_CHOICES_M: Final[tuple[float, ...]] = (2.0, 4.0, 6.0, 8.0)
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
        range_m: float = 8.0,
        colour: str = "#4ea1ff",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName("ChartPanel")
        self._colour = colour
        self._range_m = 0.0
        self._point_count = 0
        self._signature: tuple[bool, tuple[tuple[float, float], ...]] | None = None
        self._targets_m: tuple[tuple[float, float], ...] = ()
        self._rings: list[pg.PlotDataItem] = []
        self._ring_labels: list[pg.TextItem] = []
        self._spokes: list[pg.PlotDataItem] = []
        self._spoke_labels: list[pg.TextItem] = []
        self._trails = [deque(maxlen=24) for _ in range(3)]

        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 6)
        layout.setSpacing(4)

        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        title_label = QLabel("Radar")
        title_label.setObjectName("ChartTitle")
        unit_label = QLabel("x / y, m  ·  +x right  ·  +y forward")
        unit_label.setObjectName("ChartUnit")
        self.info_label = QLabel("no targets")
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
            self.range_combo.addItem(f"{value:g} m", value)
        self.range_combo.setFixedWidth(72)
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
        self.plot.setAspectLocked(True)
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
        for index, name in enumerate(TARGET_NAMES):
            label = pg.TextItem(
                anchor=(0.5, 1.4), color=TARGET_COLORS[index]
            )
            label.setHtml(
                f'<span style="font-size:9pt;font-weight:600">{name}</span>'
            )
            label.setVisible(False)
            self.plot.addItem(label)
            self._labels.append(label)

        self._trail_items: list[pg.PlotDataItem] = []
        for index in range(3):
            item = pg.PlotDataItem(
                pen=pg.mkPen(TARGET_COLORS[index], width=1),
            )
            item.setVisible(False)
            self.plot.addItem(item)
            self._trail_items.append(item)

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
            "sensor", color=MUTED, anchor=(0.0, 0.5)
        )
        self.plot.addItem(self._origin_label)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(12)
        body.addWidget(self.plot, 0)

        console = QVBoxLayout()
        console.setContentsMargins(0, 2, 0, 0)
        console.setSpacing(4)
        console_caption = QLabel("TARGETS")
        console_caption.setObjectName("DiagCaption")
        console.addWidget(console_caption)
        self._target_table = self._build_target_table()
        console.addWidget(self._target_table)
        console.addStretch(1)
        body.addLayout(console, 1)

        layout.addLayout(body, 1)

        self.set_range_m(range_m, emit=False)

    @staticmethod
    def _build_target_table() -> QTableWidget:
        """The fixed 3-row target console: ID | x | y | r | θ, mono, aligned."""
        table = QTableWidget(3, 5)
        table.setObjectName("TargetTable")
        table.setHorizontalHeaderLabels(("ID", "x (m)", "y (m)", "r (m)", "θ (°)"))
        table.verticalHeader().setVisible(False)
        table.verticalHeader().setDefaultSectionSize(20)
        table.horizontalHeader().setFixedHeight(22)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.Fixed)
        table.horizontalHeader().setStretchLastSection(False)
        table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        table.setSelectionMode(QAbstractItemView.NoSelection)
        table.setFocusPolicy(Qt.NoFocus)
        for column, width in enumerate((32, 66, 66, 58, 48)):
            table.setColumnWidth(column, width)
        table.setFixedHeight(22 + 3 * 20 + 2)
        table.setFixedWidth(32 + 66 + 66 + 58 + 48 + 2)
        for row, name in enumerate(TARGET_NAMES):
            id_item = QTableWidgetItem(name)
            id_item.setForeground(QColor(MUTED))
            table.setItem(row, 0, id_item)
            for column in range(1, 5):
                cell = QTableWidgetItem("—")
                cell.setForeground(QColor(DIM))
                cell.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
                table.setItem(row, column, cell)
        return table

    # -- grid --------------------------------------------------------------- #

    def _clear_grid(self) -> None:
        for item in (*self._rings, *self._ring_labels, *self._spokes, *self._spoke_labels):
            self.plot.removeItem(item)
        self._rings.clear()
        self._ring_labels.clear()
        self._spokes.clear()
        self._spoke_labels.clear()

    def _build_grid(self) -> None:
        self._clear_grid()
        r = self._range_m
        ring_pen = pg.mkPen(GRID, width=1)
        spoke_pen = pg.mkPen(GRID, width=1, style=Qt.DotLine)
        ring = 1.0
        while ring <= r + 1e-6:
            steps = max(48, int(ring * 24))
            xs = [ring * math.cos(2 * math.pi * i / steps) for i in range(steps + 1)]
            ys = [ring * math.sin(2 * math.pi * i / steps) for i in range(steps + 1)]
            item = pg.PlotDataItem(xs, ys, pen=ring_pen)
            item.setZValue(-10)
            self.plot.addItem(item)
            self._rings.append(item)

            label = pg.TextItem(
                f"{ring:g} m", color=MUTED, anchor=(0.0, 0.5)
            )
            label.setPos(0.12, ring)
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

        self._origin_label.setPos(0.16, 0.16)

    def _apply_view(self) -> None:
        r = self._range_m
        # 1.60:1 data box, matching the 1.6:1 plot cap in resizeEvent, so the
        # rings stay circular and the outer ring label is not clipped.
        self.plot.setXRange(-0.87 * r, 0.87 * r, padding=0)
        self.plot.setYRange(-0.05 * r, 1.04 * r, padding=0)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt API
        """Keep the radar plot roughly 1.6:1 so the rings stay circular.

        A letterboxed 8 m depth in a 4:1 panel would squeeze the radar into a
        small circle in the middle; capping the width keeps the scale honest
        and leaves the rest of the panel width to the readouts.
        """
        super().resizeEvent(event)
        height = max(180, self.plot.height())
        console = self._target_table.width() + 24
        available = max(180, self.width() - console)
        width = min(int(height * 1.6), available)
        if abs(self.plot.width() - width) > 2:
            self.plot.setFixedWidth(width)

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
        for trail in self._trails:
            trail.clear()
        for item in self._trail_items:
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
        for index, item in enumerate(self._trail_items):
            item.setVisible(enabled and index < len(self._targets_m))
        if not enabled:
            for trail in self._trails:
                trail.clear()

    def set_targets(
        self, targets_mm: Sequence[tuple[float, float]], stale: bool = False
    ) -> None:
        """Draw ``(x_mm, y_mm)`` targets; ``stale`` clears the display."""
        signature = (bool(stale), tuple(targets_mm))
        if signature == self._signature:
            return
        self._signature = signature

        targets = (
            ()
            if stale
            else tuple((x / 1000.0, y / 1000.0) for x, y in targets_mm)
        )
        self._targets_m = targets
        self._point_count = len(targets)

        xs = [point[0] for point in targets]
        ys = [point[1] for point in targets]
        brushes = [pg.mkBrush(TARGET_COLORS[i]) for i in range(len(targets))]
        self._scatter.setData(
            x=xs,
            y=ys,
            brush=brushes,
            pen=pg.mkPen(PLOT, width=1),
        )

        offset = 0.03 * self._range_m
        for index, label in enumerate(self._labels):
            if index < len(targets):
                x, y = targets[index]
                label.setPos(x, y + offset)
                label.setVisible(True)
            else:
                label.setVisible(False)

        self._update_readouts(targets, stale)

        if self.trails_check.isChecked() and not stale:
            for index in range(3):
                trail = self._trails[index]
                item = self._trail_items[index]
                if index < len(targets):
                    trail.append(targets[index])
                    item.setData(
                        [point[0] for point in trail],
                        [point[1] for point in trail],
                    )
                    item.setVisible(True)
                else:
                    trail.clear()
                    item.setVisible(False)
        elif stale:
            for trail in self._trails:
                trail.clear()
            for item in self._trail_items:
                item.setVisible(False)

        if stale:
            self.info_label.setText("stale")
        elif not targets:
            self.info_label.setText("no targets")
        else:
            nearest = min(math.hypot(x, y) for x, y in targets)
            noun = "target" if len(targets) == 1 else "targets"
            self.info_label.setText(
                f"{len(targets)} {noun} · nearest {nearest:.2f} m"
            )

    def _update_readouts(
        self, targets: tuple[tuple[float, float], ...], stale: bool
    ) -> None:
        """Write one console row per target; empty rows are dimmed."""
        for index in range(3):
            active = (not stale) and index < len(targets)
            id_item = self._target_table.item(index, 0)
            id_item.setText(TARGET_NAMES[index])
            id_item.setForeground(
                QColor(TARGET_COLORS[index] if active else MUTED)
            )
            if active:
                x, y = targets[index]
                distance = math.hypot(x, y)
                bearing = (
                    math.degrees(math.atan2(x, y)) if distance > 1e-6 else 0.0
                )
                values = (
                    f"{x:+.2f}",
                    f"{y:+.2f}",
                    f"{distance:.2f}",
                    f"{bearing:+.0f}",
                )
                colour = TEXT
            else:
                values = ("—", "—", "—", "—")
                colour = DIM
            for column, text in enumerate(values, start=1):
                cell = self._target_table.item(index, column)
                cell.setText(text)
                cell.setForeground(QColor(colour))

    def readout_text(self, index: int) -> str:
        """One console row as a single space-joined string (tests, exports)."""
        row = max(0, index)
        cells = [self._target_table.item(row, col).text() for col in range(5)]
        return " ".join(cells)

    def clear(self) -> None:
        """Drop every target from the display."""
        self.set_targets(())

    def point_count(self) -> int:
        """Number of targets currently drawn."""
        return self._point_count

