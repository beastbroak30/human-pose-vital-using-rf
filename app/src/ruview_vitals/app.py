"""Application entry point.

``python -m ruview_vitals`` starts the window. The command line switches exist
so the app can be driven head-less (screenshot) or against a capture file
(replay) without touching a serial port.

Dual-source switches: ``--replay``/``--port`` drive the LD6002 source,
``--ruview-replay``/``--ruview-port`` drive the RuView (LD2450) source. Both
can be combined -- that is how the Fusion view is fed.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from ruview_vitals.ui.main_window import MainWindow, SourceKind, ViewMode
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
            "(heart rate, breath rate, distance) and the LD2450 tracking node."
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
        "--ruview-port",
        default=None,
        metavar="PORT",
        help="serial port of an ESP32 RuView node (opened as the RuView source)",
    )
    parser.add_argument(
        "--ruview-replay",
        default=None,
        metavar="FILE",
        help="replay a captured RuView node stream (can be combined with --replay)",
    )
    parser.add_argument(
        "--view",
        default=None,
        choices=("ld6002", "ld2450", "fusion"),
        help="initial view mode (default: restored from settings)",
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
        "--capture-at",
        type=float,
        default=None,
        metavar="SECONDS",
        help=(
            "stop the replay after this many seconds of stream time and grab "
            "the screenshot there (default: wait for the replay to finish)"
        ),
    )
    parser.add_argument(
        "--capture-timeout",
        type=float,
        default=20.0,
        metavar="SECONDS",
        help="hard cap for the screenshot wait (default: 20)",
    )
    parser.add_argument(
        "--range",
        type=float,
        default=6.0,
        metavar="METRES",
        help="radar display radius in metres (2-8, default 6; 8 is 'wide')",
    )
    return parser


def _install_capture(
    app: QApplication, window: MainWindow, path: Path, timeout_s: float = 20.0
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


def _start_replay(window: MainWindow, raw: str, speed: float, label: str) -> int:
    """Start one replay source; returns a process exit code (0 = ok)."""
    path = Path(raw)
    if not path.is_file():
        print(f"{label} file not found: {path}", file=sys.stderr)
        return 2
    window.start_replay(path, speed=speed)
    print(f"replaying {path} at {speed}x")
    return 0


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
    if args.view:
        window.set_view_mode(ViewMode(args.view))
    window.show()

    if args.port and args.ruview_port and args.port == args.ruview_port:
        print("--port and --ruview-port must be different devices", file=sys.stderr)
        return 2

    code = 0
    if args.replay:
        code = _start_replay(window, args.replay, args.speed, "replay")
    if code == 0 and args.ruview_replay:
        code = _start_replay(window, args.ruview_replay, args.speed, "ruview-replay")
    if code == 0 and args.port:
        window.select_baud(args.baud)
        if not window.select_port(args.port):
            print(f"port {args.port} not found", file=sys.stderr)
            return 2
        window.start_serial(args.port, args.baud)
        print(f"opening {args.port} @ {args.baud}")
    if code == 0 and args.ruview_port:
        window.start_serial(args.ruview_port, args.baud, kind=SourceKind.RUVIEW)
        print(f"opening {args.ruview_port} (RuView node)")
    if code != 0:
        return code

    if args.screenshot:
        if args.capture_at is not None:
            # Wait until the stream reaches ``capture_at`` seconds before
            # arming the readiness poll, so the shot lands on that moment
            # instead of the first heartbeat the parser happens to produce.
            speed = args.speed if args.speed > 0 else 8.0
            delay_ms = max(50, int(1000 * args.capture_at / speed))

            def _arm_capture() -> None:
                _install_capture(
                    app, window, Path(args.screenshot), timeout_s=args.capture_timeout
                )
                QTimer.singleShot(1500, window.finish_capture_source)

            QTimer.singleShot(delay_ms, _arm_capture)
        else:
            _install_capture(
                app, window, Path(args.screenshot), timeout_s=args.capture_timeout
            )

    return app.exec()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
