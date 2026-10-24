"""Qt user interface of RuView Vitals."""

from __future__ import annotations

__all__ = ["MainWindow", "LinkState"]


def __getattr__(name: str):  # pragma: no cover - thin lazy import shim
    """Import the window lazily so ``import ruview_vitals.ui`` stays cheap."""
    if name in ("MainWindow", "LinkState"):
        from ruview_vitals.ui import main_window

        return getattr(main_window, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
