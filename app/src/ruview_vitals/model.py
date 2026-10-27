"""Rolling time-series buffers and the live vitals model.

Pure stdlib plus the frozen protocol layer -- **no Qt, no numpy** -- so the
model can be unit tested without a display and so the GUI thread never has to
do anything expensive.

Two clocks are used on purpose:

* ``ts``  -- *stream* time. For the live port this is ``time.monotonic()``;
  for a fixture replay it is the reconstructed capture timeline. It is the
  x-axis of the charts, so a replayed capture looks exactly like the original
  recording.
* ``wall`` -- *wall* time (``time.monotonic()``) of the moment the sample was
  received by the GUI. Staleness ("no update for 3 s") is measured against
  this clock, so a replayed capture never goes stale while it is playing.
"""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Final, Iterable, Sequence

from ruview_vitals.protocol import (
    TYPE_BREATH_RATE,
    TYPE_DISTANCE,
    TYPE_HEART_RATE,
    TYPE_QUALITY,
    TYPE_STATE,
    TYPE_STATUS,
    TYPE_TEXT,
    Frame,
    decode_breath_rate,
    decode_distance,
    decode_heart_rate,
    decode_quality,
    decode_state,
    decode_status,
    decode_text,
)

from ruview_vitals.ruview_proto import FeaturePacket, FusedPacket, VitalsPacket

__all__ = [
    "WINDOW_S",
    "STALE_AFTER_S",
    "TRACK_STALE_S",
    "TRACK_MIN_RANGE_M",
    "TRACK_MAX_RANGE_M",
    "TRACK_MAX_XY_MM",
    "TRACK_ASSOC_GATE_M",
    "TRACK_COAST_KEEP_S",
    "MAX_GAP_S",
    "STATUS_LABELS",
    "Sample",
    "RollingSeries",
    "StatusModel",
    "TrackingSample",
    "TrackedTarget",
    "IdentityTracker",
    "valid_target",
    "TrackingModel",
]

#: Length of the scrolling chart window.
WINDOW_S: Final[float] = 60.0
#: A KPI is considered stale after this many seconds without an update.
STALE_AFTER_S: Final[float] = 3.0
#: Tracking staleness is separate and much faster: an LD2450 node streams
#: ~15 feature packets/s, so half a second of silence already means "no
#: data" (a vitals module legitimately pauses for seconds at a time).
TRACK_STALE_S: Final[float] = 0.5
#: App-side validity gates (the wire format is frozen). A target record is
#: only accepted when 0.05 m < hypot(x, y) <= 6.0 m, y >= 0 (never behind
#: the sensor) and both |x| and y stay inside the official 6 m envelope.
TRACK_MIN_RANGE_M: Final[float] = 0.05
TRACK_MAX_RANGE_M: Final[float] = 6.0
TRACK_MAX_XY_MM: Final[float] = 6000.0
#: Greedy identity association gate: a detection matches a track when it is
#: at most this far (metres) from the track's last known position.
TRACK_ASSOC_GATE_M: Final[float] = 0.6
#: How long a track keeps its id after the last hit (coasting) before it
#: expires and the next detection births a fresh id.
TRACK_COAST_KEEP_S: Final[float] = 0.5
#: A gap longer than this breaks the chart line (the stream was interrupted).
MAX_GAP_S: Final[float] = 2.0
#: Display names for the ``0x0A38`` status byte.
STATUS_LABELS: Final[dict[int, str]] = {0: "Empty", 1: "Person", 2: "Measuring"}


@dataclass(frozen=True, slots=True)
class Sample:
    """One measurement.

    Attributes:
        ts: Stream time in seconds (chart x-axis).
        wall: Wall-clock (``time.monotonic``) time of reception (staleness).
        value: The measured value.
    """

    ts: float
    wall: float
    value: float


class RollingSeries:
    """A bounded, time-windowed series of :class:`Sample` values.

    The buffer is a :class:`collections.deque` with a hard ``maxlen`` plus a
    time based prune, so memory stays bounded no matter how long the app runs.
    """

    __slots__ = ("_samples", "_window_s", "_maxlen", "_clock", "_cache")

    def __init__(
        self,
        window_s: float = WINDOW_S,
        maxlen: int = 8192,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._samples: deque[Sample] = deque(maxlen=maxlen)
        self._window_s = float(window_s)
        self._maxlen = int(maxlen)
        self._clock = clock
        self._cache: tuple[float, list[float], list[float]] | None = None

    # -- writing ----------------------------------------------------------- #

    def push(self, ts: float, wall: float, value: float) -> None:
        """Append one measurement and prune the window."""
        self._samples.append(Sample(float(ts), float(wall), float(value)))
        self._cache = None
        self.prune()

    def clear(self) -> None:
        """Drop every sample."""
        self._samples.clear()
        self._cache = None

    def prune(self) -> None:
        """Drop samples that fell out of the time window."""
        if not self._samples:
            return
        cutoff = self._samples[-1].ts - self._window_s
        removed = 0
        while self._samples and self._samples[0].ts < cutoff:
            self._samples.popleft()
            removed += 1
        if removed:
            self._cache = None

    # -- reading ----------------------------------------------------------- #

    def __len__(self) -> int:
        return len(self._samples)

    def count(self) -> int:
        """Number of buffered samples."""
        return len(self._samples)

    def samples(self) -> tuple[Sample, ...]:
        """All buffered samples, oldest first."""
        return tuple(self._samples)

    def latest(self) -> Sample | None:
        """The most recent sample, or ``None`` when the series is empty."""
        return self._samples[-1] if self._samples else None

    def last_value(self) -> float | None:
        """The most recent value, or ``None`` when the series is empty."""
        sample = self.latest()
        return None if sample is None else sample.value

    def age(self, now: float | None = None) -> float | None:
        """Seconds since the last update, or ``None`` when there is no data."""
        sample = self.latest()
        if sample is None:
            return None
        reference = self._clock() if now is None else now
        return reference - sample.wall

    def stale(self, now: float | None = None, threshold: float = STALE_AFTER_S) -> bool:
        """``True`` when no sample arrived for more than ``threshold`` seconds."""
        age = self.age(now)
        return age is None or age > threshold

    def span(self) -> tuple[float, float] | None:
        """``(first_ts, last_ts)`` of the buffered samples."""
        if not self._samples:
            return None
        return self._samples[0].ts, self._samples[-1].ts

    # -- plotting ---------------------------------------------------------- #

    def arrays(self, max_gap: float = MAX_GAP_S) -> tuple[list[float], list[float]]:
        """Return ``(x, y)`` lists for plotting.

        A gap larger than ``max_gap`` seconds (in *stream* time) is bridged with
        a NaN pair so the drawn line breaks instead of drawing a straight
        segment across an interruption.

        The result is cached until the series changes, so a 10 Hz redraw does
        not rebuild the whole window 10 times a second. Callers must treat the
        returned lists as read-only.
        """
        cached = self._cache
        if cached is not None and cached[0] == max_gap:
            return cached[1], cached[2]
        xs: list[float] = []
        ys: list[float] = []
        previous: float | None = None
        for sample in self._samples:
            if previous is not None and (sample.ts - previous) > max_gap:
                xs.append(float("nan"))
                ys.append(float("nan"))
            xs.append(sample.ts)
            ys.append(sample.value)
            previous = sample.ts
        self._cache = (max_gap, xs, ys)
        return xs, ys


class StatusModel:
    """The live vitals state, fed by the frozen protocol decoders.

    The model is deliberately Qt-free: it is mutated from the GUI thread only
    (the worker thread hands over already-parsed frames through a queued
    signal), so no locking is required.
    """

    def __init__(
        self,
        window_s: float = WINDOW_S,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.heart = RollingSeries(window_s, clock=clock)
        self.breath = RollingSeries(window_s, clock=clock)
        self.distance = RollingSeries(window_s, clock=clock)
        self.status: int | None = None
        self.status_wall: float | None = None
        self.person_present: bool | None = None
        self.quality: int | None = None
        self.quality_wall: float | None = None
        self.frames_seen: int = 0
        self._messages: list[tuple[float, str]] = []
        self._t0: float | None = None

    # -- lifecycle --------------------------------------------------------- #

    def reset(self) -> None:
        """Forget every sample and every counter (new session)."""
        self.heart.clear()
        self.breath.clear()
        self.distance.clear()
        self.status = None
        self.status_wall = None
        self.person_present = None
        self.quality = None
        self.quality_wall = None
        self.frames_seen = 0
        self._messages.clear()
        self._t0 = None

    def prune(self) -> None:
        """Trim the rolling windows."""
        self.heart.prune()
        self.breath.prune()
        self.distance.prune()

    # -- ingestion --------------------------------------------------------- #

    def ingest(self, frames: Iterable[Frame], ts: float, wall: float) -> None:
        """Fold a batch of decoded frames into the model.

        Args:
            frames: Frames parsed by :class:`ruview_vitals.protocol.FrameParser`.
            ts: Stream time of the batch (chart x-axis).
            wall: Wall-clock time of reception (staleness).
        """
        if self._t0 is None:
            self._t0 = ts
        relative = ts - self._t0
        for frame in frames:
            self.frames_seen += 1
            kind = frame.type
            if kind == TYPE_HEART_RATE:
                value = decode_heart_rate(frame)
                # 0.0 is "not measuring", not a 0 bpm measurement: pushing it
                # would draw a false drop to the floor of the chart.
                if value is not None and value > 0.0:
                    self.heart.push(relative, wall, value)
            elif kind == TYPE_BREATH_RATE:
                value = decode_breath_rate(frame)
                if value is not None and value > 0.0:
                    self.breath.push(relative, wall, value)
            elif kind == TYPE_DISTANCE:
                decoded = decode_distance(frame)
                if decoded is not None:
                    flag, centimetres = decoded
                    # Verified invariant: distance == 0 iff flag == 0.
                    if flag and centimetres > 0.0:
                        self.distance.push(relative, wall, centimetres)
            elif kind == TYPE_STATUS:
                value = decode_status(frame)
                if value is not None:
                    self.status = value
                    self.status_wall = wall
            elif kind == TYPE_STATE:
                value = decode_state(frame)
                if value is not None:
                    self.person_present = value == 1
            elif kind == TYPE_QUALITY:
                value = decode_quality(frame)
                if value is not None:
                    self.quality = value
                    self.quality_wall = wall
            elif kind == TYPE_TEXT:
                text = decode_text(frame)
                if text:
                    self._messages.append((wall, text))

    # -- derived state ----------------------------------------------------- #

    def drain_messages(self) -> list[tuple[float, str]]:
        """Return and clear the pending module text messages."""
        pending = self._messages
        self._messages = []
        return pending

    def status_label(self) -> str:
        """Human readable target status (``Empty`` / ``Person`` / ``Measuring``)."""
        if self.status is not None:
            return STATUS_LABELS.get(self.status, "Unknown")
        if self.person_present:
            return "Person"
        return "—"

    def is_empty(self) -> bool:
        """``True`` when the module reports that no target is present."""
        return self.status == 0

    def last_ts(self) -> float | None:
        """Stream time of the newest sample of any series."""
        stamps = [
            series.latest().ts
            for series in (self.heart, self.breath, self.distance)
            if series.latest() is not None
        ]
        return max(stamps) if stamps else None

    def populated(self) -> bool:
        """``True`` when all three measured series carry at least one sample."""
        return (
            self.heart.count() > 0
            and self.breath.count() > 0
            and self.distance.count() > 0
        )

def valid_target(x_mm: float, y_mm: float) -> bool:
    """App-side validity gate for one LD2450 target record (millimetres).

    The node firmware only rejects all-zero slots, so behind-sensor records
    (negative ``y``) and off-spec positions can reach the app as real
    targets. The gate keeps the official envelope: strictly farther than
    :data:`TRACK_MIN_RANGE_M`, no farther than :data:`TRACK_MAX_RANGE_M`,
    never behind the sensor (``y >= 0``) and inside ``+/-6 m`` on both axes.
    ``(0, 0)`` is an empty slot, not a reject.
    """
    if not (math.isfinite(x_mm) and math.isfinite(y_mm)):
        return False
    if x_mm == 0.0 and y_mm == 0.0:
        return False
    if not (0.0 <= y_mm <= TRACK_MAX_XY_MM):
        return False
    if abs(x_mm) > TRACK_MAX_XY_MM:
        return False
    range_mm = math.hypot(x_mm, y_mm)
    return TRACK_MIN_RANGE_M * 1000.0 < range_mm <= TRACK_MAX_RANGE_M * 1000.0


@dataclass(frozen=True, slots=True)
class TrackedTarget:
    """One identity-tracked LD2450 target at snapshot time.

    Positions are millimetres (wire units); ``range_m`` / ``bearing_deg``
    are derived for display. ``bearing_deg`` is positive to the *right*
    (``atan2(x, y)`` -- a display convention, labelled in the UI).
    """

    track_id: int
    x_mm: float
    y_mm: float
    range_m: float
    bearing_deg: float
    #: Seconds since this track's last associated detection (0 = live hit).
    age_s: float
    #: ``True`` when the track is carried by its last position (no hit in
    #: the most recent frame) instead of a fresh detection.
    coasting: bool


class _IdentityTrack:
    """Mutable identity-tracker state (engine-internal)."""

    __slots__ = ("tid", "x_mm", "y_mm", "last_wall")

    def __init__(self, tid: int, x_mm: float, y_mm: float, wall: float) -> None:
        self.tid = tid
        self.x_mm = x_mm
        self.y_mm = y_mm
        self.last_wall = wall


class IdentityTracker:
    """Light greedy nearest-neighbour identity for LD2450 slots.

    Deliberately *not* a filter: no prediction beyond the last position, no
    Kalman, no velocity. A detection is associated with the closest track
    within :data:`TRACK_ASSOC_GATE_M`; unmatched tracks coast (keep their id
    and last position) for :data:`TRACK_COAST_KEEP_S` and then expire, so a
    resumed stream never duplicates ids. Used only by the LD2450 page --
    the Fusion page keeps its own Kalman engine.
    """

    def __init__(
        self,
        gate_m: float = TRACK_ASSOC_GATE_M,
        coast_s: float = TRACK_COAST_KEEP_S,
    ) -> None:
        self._gate_m = float(gate_m)
        self._coast_s = float(coast_s)
        self._next_id = 0
        self._tracks: list[_IdentityTrack] = []

    def reset(self) -> None:
        """Forget every track (ids restart from 1)."""
        self._tracks.clear()
        self._next_id = 0

    def update(
        self, targets_mm: Iterable[tuple[float, float]], now: float
    ) -> tuple[TrackedTarget, ...]:
        """Fold one frame of ``(x_mm, y_mm)`` detections; return snapshots."""
        t = float(now)
        self._tracks = [
            track for track in self._tracks if (t - track.last_wall) <= self._coast_s
        ]
        dets = [(float(x), float(y)) for x, y in targets_mm]

        pairs: list[tuple[float, int, int]] = []
        for ti, track in enumerate(self._tracks):
            for di, (x, y) in enumerate(dets):
                dist = math.hypot(x - track.x_mm, y - track.y_mm) / 1000.0
                if dist <= self._gate_m:
                    pairs.append((dist, ti, di))
        pairs.sort(key=lambda pair: pair[0])

        used_tracks: set[int] = set()
        used_dets: set[int] = set()
        for _dist, ti, di in pairs:
            if ti in used_tracks or di in used_dets:
                continue
            used_tracks.add(ti)
            used_dets.add(di)
            track = self._tracks[ti]
            track.x_mm, track.y_mm = dets[di]
            track.last_wall = t

        births: list[_IdentityTrack] = []
        for di, (x, y) in enumerate(dets):
            if di in used_dets:
                continue
            if len(self._tracks) + len(births) >= 6:
                break  # safety cap; the sensor reports at most 3 slots
            self._next_id += 1
            births.append(_IdentityTrack(self._next_id, x, y, t))
        self._tracks.extend(births)

        out: list[TrackedTarget] = []
        for track in sorted(self._tracks, key=lambda item: item.tid):
            age = t - track.last_wall
            r_mm = math.hypot(track.x_mm, track.y_mm)
            out.append(
                TrackedTarget(
                    track_id=track.tid,
                    x_mm=track.x_mm,
                    y_mm=track.y_mm,
                    range_m=r_mm / 1000.0,
                    bearing_deg=(
                        math.degrees(math.atan2(track.x_mm, track.y_mm))
                        if r_mm > 1e-9
                        else 0.0
                    ),
                    age_s=age,
                    coasting=age > 0.0,
                )
            )
        return tuple(out)


@dataclass(frozen=True, slots=True)
class TrackingSample:
    """One LD2450 tracking snapshot (from RuView packets)."""

    ts: float
    n_targets: int
    distance_cm: float
    presence: bool
    motion: bool
    targets: tuple[tuple[float, float], ...]
    mean_speed_cms: float


class TrackingModel:
    """Live state for a RuView node with an LD2450 tracking radar.

    Pure stdlib: the GUI feeds decoded packets in, reads ints/floats out. The
    distance history is a :class:`RollingSeries`; a frame with no targets
    pushes ``NaN`` so the chart shows a gap instead of a false 0 cm dip.
    """

    __slots__ = (
        "distance",
        "latest",
        "last_wall",
        "frames",
        "vitals",
        "fused",
        "rejected",
        "tracks",
        "_identity",
        "_frame_walls",
        "_n_targets",
        "_targets",
        "_mean_speed",
        "_presence",
        "_motion",
        "_distance_cm",
        "_last_ts",
    )

    def __init__(self, window_s: float = WINDOW_S) -> None:
        self.distance = RollingSeries(window_s)
        self.latest: TrackingSample | None = None
        self.last_wall: float | None = None
        self.frames = 0
        self.vitals = 0
        self.fused = 0
        #: Target records dropped by the app-side validity gate.
        self.rejected = 0
        #: Identity-tracked targets from the newest feature packet.
        self.tracks: tuple[TrackedTarget, ...] = ()
        self._identity = IdentityTracker()
        self._frame_walls: deque[float] = deque(maxlen=64)
        self._n_targets = 0
        self._targets: tuple[tuple[float, float], ...] = ()
        self._mean_speed = 0.0
        self._presence = False
        self._motion = False
        self._distance_cm = 0.0
        self._last_ts = 0.0

    # -- writing ----------------------------------------------------------- #

    def reset(self) -> None:
        self.distance.clear()
        self.latest = None
        self.last_wall = None
        self.frames = self.vitals = self.fused = 0
        self.rejected = 0
        self.tracks = ()
        self._identity.reset()
        self._frame_walls.clear()
        self._n_targets = 0
        self._targets = ()
        self._mean_speed = 0.0
        self._presence = False
        self._motion = False
        self._distance_cm = 0.0
        self._last_ts = 0.0

    def ingest(self, packets: Iterable[object], ts: float, wall: float) -> None:
        """Consume decoded RuView packets (silently ignores unknown types)."""
        changed = False

        for packet in packets:
            if isinstance(packet, FeaturePacket):
                self.frames += 1
                # App-side validity gate: the node only rejects all-zero
                # slots, so behind-sensor / off-spec records are dropped here
                # without touching the frozen wire format.
                raw = packet.targets
                gated = tuple(t for t in raw if valid_target(*t))
                self.rejected += len(raw) - len(gated)
                self._n_targets = len(gated)
                self._targets = gated
                self._mean_speed = packet.mean_speed_cms
                self._presence = len(gated) > 0
                self._distance_cm = (
                    min(math.hypot(x, y) for x, y in gated) / 10.0
                    if gated
                    else 0.0
                )
                self._frame_walls.append(wall)
                self.tracks = self._identity.update(gated, wall)
                self.distance.push(
                    ts, wall, self._distance_cm if self._presence else math.nan
                )
                changed = True
            elif isinstance(packet, FusedPacket):
                self.fused += 1
                if self.frames == 0:
                    self._n_targets = packet.n_persons
                    self._distance_cm = packet.distance_cm
                self._presence = packet.present
                self._motion = packet.moving
                changed = True
            elif isinstance(packet, VitalsPacket):
                self.vitals += 1
                if self.frames == 0:
                    self._n_targets = packet.n_persons
                self._presence = packet.present
                self._motion = packet.moving
                changed = True

        if not changed:
            return
        self.last_wall = wall
        self._last_ts = ts
        self.latest = TrackingSample(
            ts=ts,
            n_targets=self._n_targets,
            distance_cm=self._distance_cm,
            presence=self._presence,
            motion=self._motion,
            targets=self._targets,
            mean_speed_cms=self._mean_speed,
        )

    # -- reading ----------------------------------------------------------- #

    def fps(self, now: float | None = None) -> float:
        """Measured feature-packet rate over the last 2 s (0 when idle)."""
        reference = time.monotonic() if now is None else float(now)
        recent = [w for w in self._frame_walls if (reference - w) <= 2.0]
        if len(recent) < 2:
            return 0.0
        span = reference - recent[0]
        if span <= 0.0:
            return 0.0
        return (len(recent) - 1) / span

    def age(self, now: float | None = None) -> float | None:
        if self.last_wall is None:
            return None
        reference = time.monotonic() if now is None else now
        return reference - self.last_wall

    def stale(
        self, now: float | None = None, threshold: float = TRACK_STALE_S
    ) -> bool:
        """``True`` when no packet arrived for more than ``threshold`` seconds.

        Tracking uses its own (much faster) threshold: at ~15 packets/s half
        a second of silence is already a blackout, while the vitals model
        keeps its 3 s :data:`STALE_AFTER_S`.
        """
        age = self.age(now)
        return age is None or age > threshold
