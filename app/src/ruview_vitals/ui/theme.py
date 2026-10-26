"""Dark CAD-grade palette, stylesheet and per-state accent colours.

Visual language: IBM Carbon g100 neutrals (bg #161616, panels #262626 /
#393939, 1 px borders, no gradients) with engineering-console accents.
Numerals are always monospace; labels are small, uppercase and letterspaced.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

from PySide6.QtGui import QColor, QFont, QFontDatabase, QPalette
from PySide6.QtWidgets import QApplication

__all__ = [
    "BG",
    "PANEL",
    "PANEL_ALT",
    "PLOT",
    "GRID",
    "BORDER",
    "TEXT",
    "SECONDARY",
    "MUTED",
    "DIM",
    "ACCENT",
    "HEART_COLOR",
    "BREATH_COLOR",
    "DISTANCE_COLOR",
    "STATE_COLORS",
    "MONO",
    "QSS",
    "ensure_fonts",
    "apply_theme",
]

# --------------------------------------------------------------------------- #
# Palette (IBM Carbon gray-100 theme + measurement accents)
# --------------------------------------------------------------------------- #

#: Global background (Carbon gray-100).
BG: Final[str] = "#161616"
#: First layer: panels, tiles, the connection bar (Carbon gray-90).
PANEL: Final[str] = "#262626"
#: Second layer: controls, hover fills (Carbon gray-80).
PANEL_ALT: Final[str] = "#393939"
#: Chart/plot background (near-black blue, reads as an instrument field).
PLOT: Final[str] = "#080c14"
#: Plot grid / radar rings.
GRID: Final[str] = "#1b2433"
#: 1 px panel borders (Carbon gray-80).
BORDER: Final[str] = "#393939"
#: Primary text (Carbon gray-10).
TEXT: Final[str] = "#f4f4f4"
#: Secondary text (Carbon gray-30).
SECONDARY: Final[str] = "#c6c6c6"
#: Muted text (Carbon gray-50).
MUTED: Final[str] = "#8d8d8d"
#: Dimmed/disabled values.
DIM: Final[str] = "#525252"
#: Interactive accent (signal blue).
ACCENT: Final[str] = "#2090ff"

#: Series colours (also used by the KPI tiles).
HEART_COLOR: Final[str] = "#ff4060"
BREATH_COLOR: Final[str] = "#3ddbd9"
DISTANCE_COLOR: Final[str] = "#ffb020"

#: Accent colour per link state.
STATE_COLORS: Final[dict[str, str]] = {
    "DISCONNECTED": "#8d8d8d",
    "SCANNING": "#2090ff",
    "CONNECTING": "#ffb020",
    "PROBING_BAUD": "#3ddbd9",
    "STREAMING": "#00d878",
    "REPLAY": "#2090ff",
    "DEGRADED": "#ff3040",
    "RECONNECTING": "#ffb020",
}

#: Monospace stack used for every number that can change.
MONO: Final[str] = "Cascadia Mono, Consolas, DejaVu Sans Mono, monospace"

#: Font files used when the platform plugin ships an empty font database.
#: The Qt ``offscreen`` and ``minimal`` plugins do exactly that on Windows,
#: which renders every glyph as a placeholder box.
FONT_FILES: Final[tuple[tuple[str, str], ...]] = (
    ("Segoe UI", r"C:\Windows\Fonts\segoeui.ttf"),
    ("Consolas", r"C:\Windows\Fonts\consola.ttf"),
    ("Segoe UI Semibold", r"C:\Windows\Fonts\seguisb.ttf"),
)

QSS: Final[str] = f"""
QWidget {{
    color: {TEXT};
    font-size: 12px;
}}

/* Labels must stay transparent, otherwise every caption paints its own
   darker rectangle on top of the panel it sits on. */
QLabel {{
    background: transparent;
}}

QMainWindow, QDialog {{
    background-color: {BG};
}}

QFrame#ConnectionBar, QFrame#KpiTile, QFrame#ChartPanel, QFrame#DiagPanel {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    border-radius: 4px;
}}

QLabel#FieldLabel {{
    color: {MUTED};
    font-size: 11px;
}}

QLabel#KpiTitle {{
    color: {MUTED};
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1px;
}}

QLabel#KpiValue {{
    font-family: "{MONO}";
    font-size: 26px;
    font-weight: 600;
    color: {TEXT};
}}

QLabel#KpiValue[dim="true"] {{
    color: {DIM};
}}

QLabel#KpiUnit {{
    font-family: "{MONO}";
    color: {MUTED};
    font-size: 12px;
}}

QLabel#KpiSub {{
    color: {MUTED};
    font-size: 11px;
    font-family: "{MONO}";
}}

QLabel#ChartTitle {{
    color: {TEXT};
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1px;
}}

QLabel#ChartUnit {{
    font-family: "{MONO}";
    color: {MUTED};
    font-size: 10px;
}}

QLabel#StatusText {{
    color: {SECONDARY};
    font-size: 11px;
}}

QLabel#DiagCaption {{
    color: {MUTED};
    font-size: 10px;
    letter-spacing: 1px;
}}

QLabel#DiagValue {{
    font-family: "{MONO}";
    color: {TEXT};
    font-size: 11px;
}}

QLabel#ProvBadge {{
    font-size: 10px;
    font-weight: 600;
    letter-spacing: 1px;
    padding: 2px 8px 2px 8px;
}}

QFrame#DiagRow {{
    background: transparent;
    border-bottom: 1px solid #333333;
}}

QFrame#DiagRow[alt="true"] {{
    background: #2b2b2b;
    border-bottom: 1px solid #333333;
}}

QPushButton {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px 12px;
    color: {TEXT};
}}

QPushButton:hover:!disabled {{
    background-color: #474747;
    color: #ffffff;
}}

QPushButton:pressed:!disabled {{
    background-color: #525252;
}}

QPushButton:disabled {{
    color: {DIM};
    border-color: #333333;
    background-color: {PANEL};
}}

QComboBox, QCheckBox {{
    background-color: {PANEL_ALT};
    border: 1px solid {BORDER};
    border-radius: 4px;
    padding: 4px 8px;
    color: {TEXT};
}}

QComboBox:disabled, QCheckBox:disabled {{
    color: {DIM};
    border-color: #333333;
    background-color: {PANEL};
}}

QComboBox QAbstractItemView {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
    selection-background-color: {PANEL_ALT};
    selection-color: {TEXT};
}}

QPlainTextEdit {{
    background-color: {BG};
    border: 1px solid {BORDER};
    border-radius: 4px;
    font-family: "{MONO}";
    font-size: 11px;
    color: {SECONDARY};
}}

QSplitter::handle {{
    background-color: {BG};
}}

QMenuBar {{
    background-color: {BG};
    border-bottom: 1px solid {BORDER};
}}

QMenuBar::item {{
    padding: 3px 10px;
    background: transparent;
}}

QMenuBar::item:selected {{
    background: {PANEL_ALT};
}}

QMenu {{
    background-color: {PANEL};
    border: 1px solid {BORDER};
}}

QMenu::item {{
    padding: 4px 24px 4px 16px;
}}

QMenu::item:selected {{
    background-color: {PANEL_ALT};
    color: {TEXT};
}}

QMenu::separator {{
    height: 1px;
    background: {BORDER};
    margin: 4px 8px;
}}

QStatusBar {{
    background-color: {BG};
    border-top: 1px solid {BORDER};
}}

QStatusBar QLabel {{
    color: {MUTED};
    font-family: "{MONO}";
    font-size: 10px;
    padding: 2px 10px 2px 0;
}}

QTableWidget#TargetTable {{
    background-color: {PLOT};
    gridline-color: {GRID};
    border: 1px solid {BORDER};
    font-family: "{MONO}";
    font-size: 11px;
    color: {TEXT};
}}

QTableWidget#TargetTable::item {{
    padding: 0px 4px;
}}

QHeaderView {{
    background-color: {PANEL};
}}

QHeaderView::section {{
    background-color: {PANEL};
    color: {MUTED};
    border: none;
    border-bottom: 1px solid {BORDER};
    border-right: 1px solid {GRID};
    padding: 2px 4px;
    font-size: 10px;
}}

QScrollBar:vertical {{
    background: transparent;
    width: 10px;
    border: none;
}}

QScrollBar::handle:vertical {{
    background: {PANEL_ALT};
    border-radius: 2px;
    min-height: 24px;
}}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0px;
}}

QScrollBar:horizontal {{
    background: transparent;
    height: 10px;
    border: none;
}}

QScrollBar::handle:horizontal {{
    background: {PANEL_ALT};
    border-radius: 2px;
    min-width: 24px;
}}

QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{
    width: 0px;
}}

QToolTip {{
    background-color: {PANEL_ALT};
    color: {TEXT};
    border: 1px solid {BORDER};
}}
"""


def ensure_fonts() -> str:
    """Make sure the application has a usable font family.

    The ``offscreen`` and ``minimal`` Qt platform plugins start with an *empty*
    font database on Windows, which renders every character as a placeholder
    box. When that happens the Windows font files are registered explicitly.

    Returns:
        The family to use for the UI, or an empty string when the platform
        already provides a proper font database.
    """
    families = set(QFontDatabase.families())
    if families:
        return ""
    for _name, path in FONT_FILES:
        if not Path(path).is_file():
            continue
        font_id = QFontDatabase.addApplicationFont(path)
        if font_id >= 0:
            families.update(QFontDatabase.applicationFontFamilies(font_id))
    for preferred in ("Segoe UI", "Arial", "DejaVu Sans"):
        if preferred in families:
            return preferred
    return ""


def apply_theme(app: QApplication) -> None:
    """Install the dark Fusion palette and the application stylesheet."""
    app.setStyle("Fusion")

    ui_family = ensure_fonts()

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(BG))
    palette.setColor(QPalette.WindowText, QColor(TEXT))
    palette.setColor(QPalette.Base, QColor(BG))
    palette.setColor(QPalette.AlternateBase, QColor(PANEL))
    palette.setColor(QPalette.Text, QColor(TEXT))
    palette.setColor(QPalette.Button, QColor(PANEL_ALT))
    palette.setColor(QPalette.ButtonText, QColor(TEXT))
    palette.setColor(QPalette.BrightText, QColor(HEART_COLOR))
    palette.setColor(QPalette.Highlight, QColor(ACCENT))
    palette.setColor(QPalette.HighlightedText, QColor("#ffffff"))
    palette.setColor(QPalette.ToolTipBase, QColor(PANEL_ALT))
    palette.setColor(QPalette.ToolTipText, QColor(TEXT))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(DIM))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(DIM))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(DIM))
    app.setPalette(palette)

    font = QFont()
    if ui_family:
        font.setFamily(ui_family)
    font.setPointSize(9)
    app.setFont(font)
    app.setStyleSheet(QSS)
