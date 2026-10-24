"""Serial reader thread.

The GUI thread must never touch the serial port: ``serial.Serial.read()``
blocks, and a wedged USB bridge would freeze the whole UI. Everything in this
module therefore runs inside a :class:`QThread` and talks to the GUI
exclusively through queued Qt signals.

Both the live port (:class:`SerialWorker`) and the fixture replay
(:class:`ruview_vitals.replay.ReplayWorker`) derive from :class:`StreamSource`
so they expose exactly the same signal interface.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Final

import serial
from PySide6.QtCore import QThread, Signal

from ruview_vitals import detect
from ruview_vitals.protocol import Frame, FrameParser
from ruview_vitals.ruview_proto import RuViewParser

__all__ = [
    "WorkerStats",
    "FrameBatch",
    "RuViewBatch",
    "StreamSource",
    "SerialWorker",
    "RuViewWorker",
    "BaudProbeThread",
]

#: How often the worker publishes its counters.
STATS_INTERVAL_S: Final[float] = 0.1


@dataclass(frozen=True, slots=True)
class WorkerStats:
    """Counters published by a :class:`StreamSource`."""

    bytes_total: int = 0
    bytes_per_sec: float = 0.0
    frames_total: int = 0
    frames_per_sec: float = 0.0
    bad_checksums: int = 0
    dropped_bytes: int = 0
    buffered_bytes: int = 0
    last_type_hex: str = ""

    @classmethod
    def empty(cls) -> "WorkerStats":
        """A zeroed instance (used before the first publication)."""
        return cls()


@dataclass(frozen=True, slots=True)
class FrameBatch:
    """A chunk of stream and the frames it completed.

    Attributes:
        frames: Checksum-valid frames decoded from :attr:`raw`.
        ts: Stream time of the chunk (chart x-axis).
        raw: The raw bytes the frames were parsed from (diagnostics tail).
    """

    frames: tuple[Frame, ...]
    ts: float
    raw: bytes


class StreamSource(QThread):
    """Base class for every byte source feeding the app.

    Subclasses implement :meth:`run` and push bytes through
    :meth:`_emit_chunk`; the base class owns the parser, the counters and the
    signal plumbing.
    """

    #: A batch of decoded frames (plus the raw bytes they came from).
    frames = Signal(object)
    #: A human readable failure message.
    error = Signal(str)
    #: Periodic counters.
    stats = Signal(object)
    #: Emitted once the source is open and about to deliver data.
    opened = Signal(str)

    def __init__(self, parent: QThread | None = None) -> None:
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._parser = FrameParser()
        self._bytes_total = 0
        self._frames_total = 0
        self._bytes_per_sec = 0.0
        self._frames_per_sec = 0.0
        self._last_type_hex = ""
        self._window_start = time.monotonic()
        self._window_bytes = 0
        self._window_frames = 0
        self._last_stats = 0.0

    # -- public API -------------------------------------------------------- #

    def request_stop(self) -> None:
        """Ask the thread to finish (non blocking)."""
        self._stop_event.set()

    def stopping(self) -> bool:
        """``True`` once :meth:`request_stop` was called."""
        return self._stop_event.is_set()

    def shutdown(self, timeout_ms: int = 3000) -> None:
        """Stop the thread and *wait* for it -- deterministic teardown.

        The GUI calls this from ``closeEvent`` so the QThread is never
        destroyed while it is still running.
        """
        self._stop_event.set()
        if self.isRunning():
            self.wait(timeout_ms)

    # -- internals --------------------------------------------------------- #

    def _emit_chunk(self, data: bytes, ts: float) -> None:
        """Parse ``data`` and publish the frames it completed."""
        if not data:
            return
        frames = self._parser.feed(data)
        self._bytes_total += len(data)
        self._window_bytes += len(data)
        if frames:
            self._frames_total += len(frames)
            self._window_frames += len(frames)
            self._last_type_hex = frames[-1].type_hex
        self.frames.emit(FrameBatch(frames=tuple(frames), ts=ts, raw=data))

    def _emit_stats(self, force: bool = False) -> None:
        """Publish the counters (rate limited to :data:`STATS_INTERVAL_S`)."""
        now = time.monotonic()
        if not force and (now - self._last_stats) < STATS_INTERVAL_S:
            return
        self._last_stats = now
        elapsed = now - self._window_start
        if elapsed >= 0.5:
            self._bytes_per_sec = self._window_bytes / elapsed
            self._frames_per_sec = self._window_frames / elapsed
            self._window_start = now
            self._window_bytes = 0
            self._window_frames = 0
        self.stats.emit(
            WorkerStats(
                bytes_total=self._bytes_total,
                bytes_per_sec=self._bytes_per_sec,
                frames_total=self._frames_total,
                frames_per_sec=self._frames_per_sec,
                bad_checksums=self._parser.frames_bad_hck + self._parser.frames_bad_pck,
                dropped_bytes=self._parser.dropped_bytes,
                buffered_bytes=self._parser.buffered_bytes,
                last_type_hex=self._last_type_hex,
            )
        )


class SerialWorker(StreamSource):
    """Reads a live serial port and publishes the frames it decodes.

    The port is opened **inside** the thread, so an open failure (port busy,
    unplugged cable) is reported through :attr:`StreamSource.error` instead of
    raising in the GUI thread.
    """

    def __init__(
        self,
        port: str,
        baud: int,
        timeout: float = 0.1,
        read_size: int = 4096,
        parent: QThread | None = None,
    ) -> None:
        super().__init__(parent)
        self._port = str(port)
        self._baud = int(baud)
        self._timeout = float(timeout)
        self._read_size = int(read_size)
        self._handle: serial.Serial | None = None
        self._lock = threading.Lock()

    @property
    def port(self) -> str:
        """The port this worker was created for."""
        return self._port

    @property
    def baud(self) -> int:
        """The baud rate this worker was created for."""
        return self._baud

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            handle = serial.Serial(
                port=self._port,
                baudrate=self._baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self._timeout,
                write_timeout=1.0,
                rtscts=False,
                dsrdtr=False,
                xonxoff=False,
            )
        except Exception as exc:
            self.error.emit(f"cannot open {self._port} @ {self._baud}: {exc}")
            return

        with self._lock:
            self._handle = handle
        if self._stop_event.is_set():
            self._close()
            return

        self.opened.emit(f"{self._port} @ {self._baud}")
        try:
            while not self._stop_event.is_set():
                data = handle.read(self._read_size)
                if data:
                    self._emit_chunk(data, time.monotonic())
                self._emit_stats()
        except serial.SerialException as exc:
            self.error.emit(f"serial error on {self._port}: {exc}")
        except Exception as exc:  # pragma: no cover - defensive
            self.error.emit(f"unexpected reader failure: {exc!r}")
        finally:
            self._close()
            self._emit_stats(force=True)

    def _close(self) -> None:
        """Close the port exactly once."""
        with self._lock:
            handle = self._handle
            self._handle = None
        if handle is not None:
            try:
                handle.close()
            except Exception:
                pass


class BaudProbeThread(QThread):
    """Runs :func:`ruview_vitals.detect.probe_baud` off the GUI thread."""

    #: The working baud rate.
    result = Signal(int)
    #: No candidate produced valid frames.
    failed = Signal(str)

    def __init__(
        self,
        port: str,
        candidates: tuple[int, ...] = detect.DEFAULT_CANDIDATES,
        parent: QThread | None = None,
    ) -> None:
        super().__init__(parent)
        self._port = str(port)
        self._candidates = tuple(candidates)

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            baud = detect.probe_baud(
                self._port, self._candidates, should_stop=self.isInterruptionRequested
            )
        except Exception as exc:  # pragma: no cover - defensive
            self.failed.emit(f"baud probe failed on {self._port}: {exc}")
            return
        if baud is None:
            self.failed.emit(
                f"no valid frames on {self._port} at "
                + ", ".join(str(b) for b in self._candidates)
            )
        else:
            self.result.emit(baud)

@dataclass(frozen=True, slots=True)
class RuViewBatch:
    """A chunk of a RuView node stream and the packets it completed."""

    packets: tuple[object, ...]
    ts: float
    raw: bytes


class RuViewWorker(QThread):
    """Reads an ESP32 RuView node over USB CDC.

    Exposes the same signals as :class:`StreamSource` (``frames``, ``error``,
    ``stats``, ``opened``) plus the same stop API, but publishes
    :class:`RuViewBatch` objects instead of LD6002 :class:`FrameBatch` ones.

    The node is a USB CDC device: the baud rate is accepted for API symmetry
    and has no effect on the link. The firmware's radar UART (256000) is
    internal to the C3.
    """

    #: A batch of decoded RuView packets.
    frames = Signal(object)
    #: A human readable failure message.
    error = Signal(str)
    #: Periodic counters.
    stats = Signal(object)
    #: Emitted once the port is open and about to deliver data.
    opened = Signal(str)

    def __init__(
        self,
        port: str,
        baud: int = 115200,
        timeout: float = 0.1,
        read_size: int = 4096,
        parent: QThread | None = None,
    ) -> None:
        super().__init__(parent)
        self._port = str(port)
        self._baud = int(baud)
        self._timeout = float(timeout)
        self._read_size = int(read_size)
        self._handle: serial.Serial | None = None
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._parser = RuViewParser()
        self._bytes_total = 0
        self._packets_total = 0
        self._bytes_per_sec = 0.0
        self._packets_per_sec = 0.0
        self._last_type_hex = ""
        self._window_start = time.monotonic()
        self._window_bytes = 0
        self._window_packets = 0
        self._last_stats = 0.0

    # -- public API -------------------------------------------------------- #

    @property
    def port(self) -> str:
        return self._port

    def request_stop(self) -> None:
        self._stop_event.set()

    def stopping(self) -> bool:
        return self._stop_event.is_set()

    def shutdown(self, timeout_ms: int = 3000) -> None:
        self._stop_event.set()
        if self.isRunning():
            self.wait(timeout_ms)

    # -- QThread ----------------------------------------------------------- #

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            handle = serial.Serial(
                port=self._port,
                baudrate=self._baud,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=self._timeout,
                write_timeout=1.0,
                rtscts=False,
                dsrdtr=False,
                xonxoff=False,
            )
        except Exception as exc:
            self.error.emit(f"cannot open {self._port} (RuView node): {exc}")
            return

        with self._lock:
            self._handle = handle
        if self._stop_event.is_set():
            self._close()
            return

        self.opened.emit(f"{self._port} (RuView node)")
        try:
            while not self._stop_event.is_set():
                data = handle.read(self._read_size)
                if data:
                    self._emit_chunk(data, time.monotonic())
                self._emit_stats()
        except serial.SerialException as exc:
            self.error.emit(f"serial error on {self._port}: {exc}")
        except Exception as exc:  # pragma: no cover - defensive
            self.error.emit(f"unexpected reader failure: {exc!r}")
        finally:
            self._close()
            self._emit_stats(force=True)

    # -- internals --------------------------------------------------------- #

    def _close(self) -> None:
        with self._lock:
            handle = self._handle
            self._handle = None
        if handle is not None:
            try:
                handle.close()
            except Exception:
                pass

    def _emit_chunk(self, data: bytes, ts: float) -> None:
        packets = self._parser.feed(data)
        self._bytes_total += len(data)
        self._window_bytes += len(data)
        if packets:
            self._packets_total += len(packets)
            self._window_packets += len(packets)
            self._last_type_hex = f"0x{packets[-1].magic:08X}"
        self.frames.emit(RuViewBatch(packets=tuple(packets), ts=ts, raw=data))

    def _emit_stats(self, force: bool = False) -> None:
        now = time.monotonic()
        if not force and (now - self._last_stats) < STATS_INTERVAL_S:
            return
        self._last_stats = now
        elapsed = now - self._window_start
        if elapsed >= 0.5:
            self._bytes_per_sec = self._window_bytes / elapsed
            self._packets_per_sec = self._window_packets / elapsed
            self._window_start = now
            self._window_bytes = 0
            self._window_packets = 0
        self.stats.emit(
            WorkerStats(
                bytes_total=self._bytes_total,
                bytes_per_sec=self._bytes_per_sec,
                frames_total=self._packets_total,
                frames_per_sec=self._packets_per_sec,
                bad_checksums=self._parser.frames_bad,
                dropped_bytes=self._parser.bytes_skipped,
                buffered_bytes=self._parser.buffered,
                last_type_hex=self._last_type_hex,
            )
        )
