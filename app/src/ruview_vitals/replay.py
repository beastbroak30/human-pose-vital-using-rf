"""Fixture replay source.

Replays a captured ``com11_*.bin`` stream with the **same signal interface**
as :class:`ruview_vitals.serial_worker.SerialWorker`, so the GUI cannot tell
the two apart.

Pacing
------
The LD6002 pushes one *message group* (about ten frames, roughly 160 bytes)
every 100 ms. The replay therefore hands out :data:`GROUP_BYTES` bytes every
:data:`GROUP_PERIOD_S` seconds of **stream** time. ``speed`` scales the wall
clock pacing only: the reconstructed timeline (and therefore the charts) is
identical at every speed, only the playback is faster or slower.
"""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Final

from PySide6.QtCore import QThread, Signal

from ruview_vitals.ruview_proto import RuViewParser, looks_like_ruview
from ruview_vitals.serial_worker import RuViewBatch, StreamSource, WorkerStats

__all__ = [
    "GROUP_BYTES",
    "GROUP_PERIOD_S",
    "RV_GROUP_BYTES",
    "FORMAT_LD6002",
    "FORMAT_RUVIEW",
    "ReplayWorker",
    "RuViewReplayWorker",
    "detect_stream_format",
    "make_replay_worker",
]

#: Bytes per module message group (~10 frames).
GROUP_BYTES: Final[int] = 160

#: Stream time covered by one message group (the module runs at 10 Hz).
GROUP_PERIOD_S: Final[float] = 0.1


class ReplayWorker(StreamSource):
    """Replays a capture file at (optionally) a scaled speed.

    Args:
        path: Capture file to replay.
        speed: Wall clock speed multiplier. ``1.0`` is real time, ``8.0``
            plays eight times faster, ``0`` (or less) plays as fast as the
            CPU allows.
        limit_frames: Stop after this many frames have been published (used
            by the UI smoke test).
        group_bytes: Bytes per replay step.
    """

    def __init__(
        self,
        path: str | Path,
        speed: float = 1.0,
        limit_frames: int | None = None,
        group_bytes: int = GROUP_BYTES,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._path = Path(path)
        self._speed = float(speed)
        self._limit_frames = None if limit_frames is None else int(limit_frames)
        self._group_bytes = max(1, int(group_bytes))

    @property
    def path(self) -> Path:
        """The capture being replayed."""
        return self._path

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            handle = self._path.open("rb")
        except OSError as exc:
            self.error.emit(f"cannot open {self._path}: {exc}")
            return

        self.opened.emit(str(self._path))
        wall_start = time.monotonic()
        stream_time = 0.0
        try:
            with handle:
                while not self._stop_event.is_set():
                    chunk = handle.read(self._group_bytes)
                    if not chunk:
                        break
                    if self._speed > 0:
                        target = wall_start + (stream_time / self._speed)
                        delay = target - time.monotonic()
                        while delay > 0.0 and not self._stop_event.is_set():
                            if self._stop_event.wait(min(delay, 0.05)):
                                break
                            delay = target - time.monotonic()
                    self._emit_chunk(chunk, stream_time)
                    stream_time += GROUP_PERIOD_S
                    self._emit_stats()
                    if self._limit_frames is not None and self._frames_total >= self._limit_frames:
                        break
        except Exception as exc:  # pragma: no cover - defensive
            self.error.emit(f"replay failed: {exc}")
        finally:
            self._emit_stats(force=True)


#: Bytes per replay step for RuView streams (~640 B/s at 10 steps/s).
RV_GROUP_BYTES: Final[int] = 64

#: Formats :func:`detect_stream_format` can return.
FORMAT_LD6002: Final[str] = "ld6002"
FORMAT_RUVIEW: Final[str] = "ruview"


def detect_stream_format(path: str | Path) -> str:
    """Guess a capture's format from its first 64 KB.

    RuView packets are self-identifying by magic, so a single hit is enough.
    Anything else is assumed to be an LD6002 TinyFrame capture.
    """
    try:
        data = Path(path).read_bytes()[:65536]
    except OSError:
        return FORMAT_LD6002
    return FORMAT_RUVIEW if looks_like_ruview(data) else FORMAT_LD6002


class RuViewReplayWorker(QThread):
    """Replays a RuView capture with the same pacing rules as
    :class:`ReplayWorker` (stream time independent of playback speed)."""

    frames = Signal(object)
    error = Signal(str)
    stats = Signal(object)
    opened = Signal(str)

    def __init__(
        self,
        path: str | Path,
        speed: float = 1.0,
        limit_frames: int | None = None,
        group_bytes: int = RV_GROUP_BYTES,
        parent: QThread | None = None,
    ) -> None:
        super().__init__(parent)
        self._path = Path(path)
        self._speed = float(speed)
        self._limit_frames = None if limit_frames is None else int(limit_frames)
        self._group_bytes = max(1, int(group_bytes))
        self._stop_event = threading.Event()
        self._parser = RuViewParser()
        self._bytes_total = 0
        self._packets_total = 0
        # Windowed rate measurement, same rule as StreamSource._emit_stats:
        # without it every publish reported 0.0 kB/s / 0.0 fps and the status
        # bar contradicted the live header for the whole replay.
        self._bytes_per_sec = 0.0
        self._packets_per_sec = 0.0
        self._window_start = time.monotonic()
        self._window_bytes = 0
        self._window_packets = 0
        self._last_stats = 0.0

    @property
    def path(self) -> Path:
        return self._path

    def request_stop(self) -> None:
        self._stop_event.set()

    def stopping(self) -> bool:
        return self._stop_event.is_set()

    def shutdown(self, timeout_ms: int = 3000) -> None:
        self._stop_event.set()
        if self.isRunning():
            self.wait(timeout_ms)

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            handle = self._path.open("rb")
        except OSError as exc:
            self.error.emit(f"cannot open {self._path}: {exc}")
            return

        self.opened.emit(str(self._path))
        wall_start = time.monotonic()
        stream_time = 0.0
        try:
            with handle:
                while not self._stop_event.is_set():
                    chunk = handle.read(self._group_bytes)
                    if not chunk:
                        break
                    if self._speed > 0:
                        target = wall_start + (stream_time / self._speed)
                        delay = target - time.monotonic()
                        while delay > 0.0 and not self._stop_event.is_set():
                            if self._stop_event.wait(min(delay, 0.05)):
                                break
                            delay = target - time.monotonic()
                    packets = self._parser.feed(chunk)
                    self._bytes_total += len(chunk)
                    self._window_bytes += len(chunk)
                    if packets:
                        self._packets_total += len(packets)
                        self._window_packets += len(packets)
                    self.frames.emit(
                        RuViewBatch(packets=tuple(packets), ts=stream_time, raw=chunk)
                    )
                    self.stats.emit(self._build_stats(packets))
                    stream_time += GROUP_PERIOD_S
                    if (
                        self._limit_frames is not None
                        and self._packets_total >= self._limit_frames
                    ):
                        break
        except Exception as exc:  # pragma: no cover - defensive
            self.error.emit(f"replay failed: {exc}")

    def _build_stats(self, packets: list) -> WorkerStats:
        """Counters with windowed rates (mirrors ``StreamSource._emit_stats``)."""
        now = time.monotonic()
        elapsed = now - self._window_start
        if elapsed >= 0.5:
            self._bytes_per_sec = self._window_bytes / elapsed
            self._packets_per_sec = self._window_packets / elapsed
            self._window_start = now
            self._window_bytes = 0
            self._window_packets = 0
        return WorkerStats(
            bytes_total=self._bytes_total,
            bytes_per_sec=self._bytes_per_sec,
            frames_total=self._packets_total,
            frames_per_sec=self._packets_per_sec,
            bad_checksums=self._parser.frames_bad,
            dropped_bytes=self._parser.bytes_skipped,
            buffered_bytes=self._parser.buffered,
            last_type_hex=(f"0x{packets[-1].magic:08X}" if packets else ""),
        )


def make_replay_worker(
    path: str | Path,
    speed: float = 1.0,
    limit_frames: int | None = None,
    group_bytes: int | None = None,
    parent: QThread | None = None,
) -> "ReplayWorker | RuViewReplayWorker":
    """Pick the replay worker that matches the capture's format."""
    if detect_stream_format(path) == FORMAT_RUVIEW:
        return RuViewReplayWorker(
            path,
            speed=speed,
            limit_frames=limit_frames,
            group_bytes=group_bytes or RV_GROUP_BYTES,
            parent=parent,
        )
    return ReplayWorker(
        path,
        speed=speed,
        limit_frames=limit_frames,
        group_bytes=group_bytes or GROUP_BYTES,
        parent=parent,
    )
