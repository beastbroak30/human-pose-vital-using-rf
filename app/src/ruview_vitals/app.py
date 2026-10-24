"""Application entry point.

``python -m ruview_vitals`` starts the window. The command line switches exist
so the app can be driven head-less (screenshot) or against a capture file
(replay) without touching a serial port.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ruview_vitals.ui.main_window import MainWindow
from ruview_vitals.ui.theme import apply_theme

__all__ = ["build_parser", "main"]

#: Default size of the window (also the size of a ``--screenshot`` capture).
WINDOW_SIZE = (1280, 800)

#: Keeps the capture timer alive for the lifetime of the application.
_CAPTURE_TIMER: QTimer | None = None


def build_parser() -> argparse.ArgumentParser:
    """Build the command line parser."""
    parser = argparse.ArgumentParser(
        prog="ruview-vitals",
        description=(
            "Live viewer for the HLK-LD6002 60 GHz vitals radar "
            "(heart rate, breath rate, distance)."
        ),
    )
    parser.add_argument(
        "--port",
        default=None,
        help="serial port to open on startup (for example COM11)",
    )
    parser.add_argument(
        "--baud",
        type=int,
        default=115200,
        help="baud rate to use (default: 115200)",
    )
    parser.add_argument(
        "--replay",
        default=None,
        metavar="FILE",
        help="replay a captured .bin stream instead of opening a port",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="replay speed multiplier (1 = real time, 0 = as fast as possible)",
    )
    parser.add_argument(
        "--screenshot",
        default=None,
        metavar="PNG",
        help="save a PNG of the window once data is on screen, then exit",
    )
    parser.add_argument(
        "--range",
        type=float,
        default=8.0,
        metavar="METRES",
        help="radar display radius in metres (2-8, default 8)",
    )
    return parser


def _install_capture(
    app: QApplication, window: MainWindow, path: Path, timeout_s: float = 240.0
) -> None:
    """Grab the window once it holds data, then quit the application."""
    global _CAPTURE_TIMER
    deadline = time.monotonic() + timeout_s

    def grab() -> None:
        global _CAPTURE_TIMER
        pixmap = window.grab()
        path.parent.mkdir(parents=True, exist_ok=True)
        ok = pixmap.save(str(path), "PNG")
        size = pixmap.width(), pixmap.height()
        print(
            f"screenshot: {'saved' if ok else 'FAILED'} {path} "
            f"({size[0]}x{size[1]} px)"
        )
        if _CAPTURE_TIMER is not None:
            _CAPTURE_TIMER.stop()
            _CAPTURE_TIMER = None
        app.quit()

    def tick() -> None:
        expired = time.monotonic() > deadline
        if not expired and not window.capture_ready():
            return
        # The 100 ms refresh timer and this capture timer run back to back, so
        # grab() here could run before pyqtgraph repaints the freshly ingested
        # points (an empty chart in an otherwise populated window). Give the
        # event loop one more cycle, then shoot.
        if _CAPTURE_TIMER is not None:
            _CAPTURE_TIMER.stop()
        QTimer.singleShot(300, grab)

    timer = QTimer()
    timer.setInterval(100)
    timer.timeout.connect(tick)
    timer.start()
    _CAPTURE_TIMER = timer


def main(argv: list[str] | None = None) -> int:
    """Run the application; returns the process exit code."""
    args = build_parser().parse_args(argv)

    app = QApplication([sys.argv[0] if sys.argv else "ruview-vitals"])
    app.setApplicationName("RuView Vitals")
    app.setOrganizationName("RuView")
    apply_theme(app)

    window = MainWindow()
    window.resize(*WINDOW_SIZE)
    window.set_radar_range(args.range)
    window.show()

    if args.replay:
        replay_path = Path(args.replay)
        if not replay_path.is_file():
            print(f"replay file not found: {replay_path}", file=sys.stderr)
            return 2
        window.start_replay(replay_path, speed=args.speed)
        print(f"replaying {replay_path} at {args.speed}x")
    elif args.port:
        window.select_baud(args.baud)
        if not window.select_port(args.port):
            print(f"port {args.port} not found", file=sys.stderr)
            return 2
        window.start_serial(args.port, args.baud)
        print(f"opening {args.port} @ {args.baud}")

    if args.screenshot:
        _install_capture(app, window, Path(args.screenshot))

    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
