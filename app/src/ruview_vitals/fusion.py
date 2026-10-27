"""Kalman fusion of LD2450 Cartesian tracks with LD6002 range-only vitals.

Pure ``numpy`` + stdlib -- no scipy, no Qt -- so it can be unit tested without
a display and called from the GUI thread at 20-30 Hz without locking.

Model
-----
Every track is a constant-velocity (CV) Kalman filter over the state
``[x, y, vx, vy]`` (metres, m/s).

* The LD2450 contributes a noisy ``(x, y)`` fix per target. The measurement
  noise is range dependent: ``sigma_radial = 0.15 m`` along the line of sight
  and ``sigma_cross = 0.08 * range + 0.10 m`` perpendicular to it, rotated
  into x/y for every detection.
* The LD6002 contributes ONE radial distance with no bearing. It is folded in
  as a range-only update (``h = sqrt(x^2 + y^2)``) when -- and only when --
  it can be associated with exactly one plausible track. At most one person
  can be vitals-linked.

Association is greedy nearest-neighbour over a Mahalanobis gate
(``chi2_2 95% = 5.991``) plus a 0.7 m Euclidean sanity gate. Tracks are
confirmed with M-of-N (3 of 5) hits, coast while predicted-only, and are
deleted after 1 s without a hit. Unassigned detections birth new tracks up
to a maximum of 3.

All public methods take an explicit monotonic time so the engine is fully
deterministic under test.
"""

from __future__ import annotations

import math
import time
from collections import deque
from dataclasses import dataclass
from typing import Callable, Final, Iterable, Sequence

import numpy as np

__all__ = [
    "CHI2_GATE",
    "EUCLIDEAN_GATE_M",
    "SIGMA_A",
    "SIGMA_RADIAL_M",
    "SIGMA_CROSS_SLOPE",
    "SIGMA_CROSS_M",
    "SIGMA_RANGE_M",
    "DT_MIN_S",
    "DT_MAX_S",
    "CONFIRM_M",
    "CONFIRM_N",
    "COAST_FLAG_S",
    "DELETE_S",
    "MAX_TRACKS",
    "RANGE_MIN_M",
    "RANGE_MAX_M",
    "BEARING_MAX_DEG",
    "PROVENANCE_FUSED",
    "PROVENANCE_RANGE_ONLY",
    "PROVENANCE_UNASSIGNED",
    "PROVENANCE_NO_VITALS",
    "FusionTrack",
    "FusionVitals",
    "FusionSnapshot",
    "FusionEngine",
]

# -- tuning constants ------------------------------------------------------- #

#: Mahalanobis gate: chi-squared, 2 dof, 95 percent.
CHI2_GATE: Final[float] = 5.991
#: Euclidean sanity gate applied on top of the Mahalanobis gate (metres).
EUCLIDEAN_GATE_M: Final[float] = 0.7
#: Process noise: target acceleration standard deviation (m/s^2).
SIGMA_A: Final[float] = 0.5
#: LD2450 radial range error (metres).
SIGMA_RADIAL_M: Final[float] = 0.15
#: LD2450 cross-range error slope (metres per metre of range).
SIGMA_CROSS_SLOPE: Final[float] = 0.08
#: LD2450 cross-range error floor (metres).
SIGMA_CROSS_M: Final[float] = 0.10
#: LD6002 range-only measurement error (metres).
SIGMA_RANGE_M: Final[float] = 0.25
#: Clamp for the prediction step (seconds).
DT_MIN_S: Final[float] = 0.02
DT_MAX_S: Final[float] = 0.2
#: M-of-N confirmation: 3 hits out of the last 5 opportunities.
CONFIRM_M: Final[int] = 3
CONFIRM_N: Final[int] = 5
#: A track is flagged *coasting* after this long without an LD2450 hit.
#: This is THE freshness constant: provenance (FUSED vs RANGE-ONLY) and
#: the coasting flag are both derived from it, and it matches
#: ``model.TRACK_STALE_S`` so the UI dims a dot exactly when its track
#: starts coasting. One number, one truth.
COAST_FLAG_S: Final[float] = 0.5
#: A track is deleted after this long without an LD2450 hit (seconds).
DELETE_S: Final[float] = 1.0
#: Maximum number of simultaneous tracks.
MAX_TRACKS: Final[int] = 3
#: LD6002 range must fall inside this band for a vitals association.
RANGE_MIN_M: Final[float] = 0.3
RANGE_MAX_M: Final[float] = 1.8
#: LD6002 vitals only associate with tracks inside this bearing cone. The
#: LD2450 sees +/-60 deg, so matching that keeps the full fan addressable.
BEARING_MAX_DEG: Final[float] = 60.0

#: Provenance of the vitals in a snapshot.
PROVENANCE_FUSED: Final[str] = "FUSED"
PROVENANCE_RANGE_ONLY: Final[str] = "RANGE-ONLY"
PROVENANCE_UNASSIGNED: Final[str] = "UNASSIGNED"
PROVENANCE_NO_VITALS: Final[str] = "NO VITALS"

#: Rate window used for the per-source rate estimates (seconds).
_RATE_WINDOW_S: Final[float] = 2.0

_P0_DIAG: Final[tuple[float, float, float, float]] = (0.25, 0.25, 1.0, 1.0)
_H_POS: Final[np.ndarray] = np.array(
    [[1.0, 0.0, 0.0, 0.0], [0.0, 1.0, 0.0, 0.0]]
)
_I4: Final[np.ndarray] = np.eye(4)


def _F(dt: float) -> np.ndarray:
    """Constant-velocity transition matrix for ``dt`` seconds."""
    F = _I4.copy()
    F[0, 2] = dt
    F[1, 3] = dt
    return F


def _Q(dt: float) -> np.ndarray:
    """Piecewise white-noise acceleration process noise for ``dt`` seconds."""
    s2 = SIGMA_A * SIGMA_A
    dt2 = dt * dt
    dt3 = dt2 * dt / 2.0
    dt4 = dt2 * dt2 / 4.0
    return s2 * np.array(
        [
            [dt4, 0.0, dt3, 0.0],
            [0.0, dt4, 0.0, dt3],
            [dt3, 0.0, dt2, 0.0],
            [0.0, dt3, 0.0, dt2],
        ]
    )


def _clamp_dt(delta: float) -> float:
    return min(DT_MAX_S, max(DT_MIN_S, delta))


# -- immutable snapshot types ----------------------------------------------- #


@dataclass(frozen=True, slots=True)
class FusionTrack:
    """One fused track at snapshot time (positions in metres)."""

    track_id: int
    x: float
    y: float
    vx: float
    vy: float
    #: 2x2 position covariance, row-major (xx, xy, yx, yy).
    position_covariance: tuple[float, float, float, float]
    confirmed: bool
    coasting: bool
    #: Seconds since this track's last LD2450 hit (0 = fresh fix). The UI
    #: dims a dot once this exceeds :data:`COAST_FLAG_S`.
    age_s: float

    @property
    def range_m(self) -> float:
        """Distance from the sensor (metres)."""
        return math.hypot(self.x, self.y)

    @property
    def bearing_deg(self) -> float:
        """Bearing from the sensor boresight (degrees, +right)."""
        if math.hypot(self.x, self.y) < 1e-9:
            return 0.0
        return math.degrees(math.atan2(self.x, self.y))


@dataclass(frozen=True, slots=True)
class FusionVitals:
    """The vitals side of a snapshot."""

    hr: float | None
    br: float | None
    distance_m: float | None
    assigned_track_id: int | None
    age_s: float | None
    provenance: str


@dataclass(frozen=True, slots=True)
class FusionSnapshot:
    """Immutable view of the fusion state (GUI reads only this)."""

    t_mono: float
    tracks: tuple[FusionTrack, ...]
    vitals: FusionVitals
    ld2450_age_s: float | None
    ld6002_age_s: float | None
    ld2450_rate_hz: float
    ld6002_rate_hz: float


# -- internal track --------------------------------------------------------- #


class _Track:
    """Mutable KF state for one track (engine-internal)."""

    __slots__ = ("tid", "state", "P", "window", "last_hit_t", "coasting", "confirmed")

    def __init__(self, tid: int, x: float, y: float, t: float) -> None:
        self.tid = tid
        self.state = np.array([x, y, 0.0, 0.0])
        self.P = np.diag(_P0_DIAG)
        self.window: deque[bool] = deque([True], maxlen=CONFIRM_N)
        self.last_hit_t = t
        self.coasting = False
        self.confirmed = False

    def predict(self, dt: float) -> None:
        F = _F(dt)
        Q = _Q(dt)
        self.state = F @ self.state
        self.P = F @ self.P @ F.T + Q

    def hit(self, t: float) -> None:
        self.window.append(True)
        self.last_hit_t = t
        self.coasting = False
        self.confirmed = sum(self.window) >= CONFIRM_M

    def miss(self, t: float) -> None:
        self.window.append(False)
        self.coasting = (t - self.last_hit_t) > COAST_FLAG_S
        self.confirmed = sum(self.window) >= CONFIRM_M


class FusionEngine:
    """CV Kalman tracker + LD6002 range-only vitals association.

    Called from the GUI thread only (the workers hand over parsed data
    through queued signals), so no locking is required.
    """

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._next_id = 0
        self._tracks: list[_Track] = []
        self._t2450: float | None = None
        self._vitals: tuple[float | None, float | None, float | None, int | None, float | None] = (
            None,
            None,
            None,
            None,
            None,
        )
        self._assigned: int | None = None
        self._provenance: str = PROVENANCE_NO_VITALS
        self._rv_times: deque[float] = deque(maxlen=256)
        self._lv_times: deque[float] = deque(maxlen=256)

    # -- lifecycle ---------------------------------------------------------- #

    def reset(self) -> None:
        """Forget every track and every vitals sample."""
        self._tracks.clear()
        self._t2450 = None
        self._vitals = (None, None, None, None, None)
        self._assigned = None
        self._provenance = PROVENANCE_NO_VITALS
        self._rv_times.clear()
        self._lv_times.clear()

    # -- ingestion ---------------------------------------------------------- #

    def ingest_ld2450(
        self, points_m: Iterable[Sequence[float]], t_mono: float
    ) -> None:
        """Fold one LD2450 frame (list of ``(x, y)`` in metres) into the tracks.

        NaN/inf detections are dropped. Unassigned detections birth new
        tracks while there is capacity.
        """
        t = float(t_mono)
        dets: list[tuple[float, float]] = []
        for point in points_m:
            try:
                x = float(point[0])
                y = float(point[1])
            except (TypeError, ValueError, IndexError):
                continue
            if not (math.isfinite(x) and math.isfinite(y)):
                continue
            dets.append((x, y))

        if self._t2450 is not None:
            dt = _clamp_dt(t - self._t2450)
            for track in self._tracks:
                track.predict(dt)
        self._t2450 = t

        # -- association: greedy nearest over the gated pairs --------------- #
        pairs: list[tuple[float, int, int, np.ndarray, np.ndarray]] = []
        for ti, track in enumerate(self._tracks):
            Pxy = _H_POS @ track.P @ _H_POS.T
            for di, (dx, dy) in enumerate(dets):
                r = math.hypot(dx, dy)
                if r < 1e-6:
                    continue  # degenerate: sensor origin, no bearing info
                ux, uy = dx / r, dy / r
                vx_, vy_ = -uy, ux
                sigma_c = SIGMA_CROSS_SLOPE * r + SIGMA_CROSS_M
                R = (SIGMA_RADIAL_M**2) * np.outer((ux, uy), (ux, uy)) + (
                    sigma_c**2
                ) * np.outer((vx_, vy_), (vx_, vy_))
                S = Pxy + R
                innov = np.array([dx - track.state[0], dy - track.state[1]])
                try:
                    Sinv = np.linalg.inv(S)
                except np.linalg.LinAlgError:
                    continue  # singular covariance: skip this pair
                d2 = float(innov @ Sinv @ innov)
                if not math.isfinite(d2):
                    continue
                if d2 <= CHI2_GATE and math.hypot(dx - track.state[0], dy - track.state[1]) <= EUCLIDEAN_GATE_M:
                    pairs.append((d2, ti, di, innov, Sinv))
        pairs.sort(key=lambda pair: pair[0])

        used_tracks: set[int] = set()
        used_dets: set[int] = set()
        for _d2, ti, di, innov, Sinv in pairs:
            if ti in used_tracks or di in used_dets:
                continue
            used_tracks.add(ti)
            used_dets.add(di)
            self._update_position(self._tracks[ti], innov, Sinv)
            self._tracks[ti].hit(t)

        for ti, track in enumerate(self._tracks):
            if ti not in used_tracks:
                track.miss(t)

        # -- births ---------------------------------------------------------- #
        for di, (dx, dy) in enumerate(dets):
            if di in used_dets:
                continue
            if len(self._tracks) >= MAX_TRACKS:
                break
            self._next_id += 1
            self._tracks.append(_Track(self._next_id, dx, dy, t))

        # -- deaths ---------------------------------------------------------- #
        self._expire(t)
        self._rv_times.append(t)

    def _expire(self, t: float) -> None:
        """Drop tracks with no LD2450 hit for :data:`DELETE_S` seconds.

        Runs from both ingest paths and from :meth:`snapshot`: when the radar
        stream stops, the prediction path is never reached again, and without
        this the last tracks would sit on screen as phantom targets forever.
        """
        kept: list[_Track] = []
        for track in self._tracks:
            age = t - track.last_hit_t
            if age > DELETE_S:
                continue
            track.coasting = age > COAST_FLAG_S
            kept.append(track)
        self._tracks = kept

    def _update_position(
        self, track: _Track, innov: np.ndarray, Sinv: np.ndarray
    ) -> None:
        """Standard KF position update with a pre-inverted innovation covariance."""
        PHt = track.P @ _H_POS.T
        K = PHt @ Sinv
        track.state = track.state + K @ innov
        track.P = (_I4 - K @ _H_POS) @ track.P
        track.P = (track.P + track.P.T) / 2.0

    def ingest_ld6002(
        self,
        hr: float | None,
        br: float | None,
        dist_m: float | None,
        status: int | None,
        t_mono: float,
    ) -> None:
        """Fold one LD6002 vitals sample into the engine.

        The range-only update runs only when the module reports *Measuring*
        and the distance is valid, and only when exactly one track is
        plausible (range band, bearing cone, innovation gate). Otherwise the
        vitals are marked RANGE-ONLY or UNASSIGNED and the tracks are left
        untouched.
        """
        t = float(t_mono)
        dist: float | None = None
        if dist_m is not None:
            try:
                candidate = float(dist_m)
            except (TypeError, ValueError):
                candidate = None
            if candidate is not None and math.isfinite(candidate):
                dist = candidate
        self._vitals = (
            float(hr) if hr is not None else None,
            float(br) if br is not None else None,
            dist,
            int(status) if status is not None else None,
            t,
        )
        self._assigned = None
        self._lv_times.append(t)

        vitals_valid = (
            (dist is not None and dist > 0.0)
            or (self._vitals[0] is not None and self._vitals[0] > 0.0)
            or (self._vitals[1] is not None and self._vitals[1] > 0.0)
        )
        if not vitals_valid:
            self._provenance = PROVENANCE_NO_VITALS
            return
        if not self._tracks:
            self._provenance = PROVENANCE_UNASSIGNED
            return
        if status != 2 or dist is None or dist <= 0.0:
            self._provenance = PROVENANCE_UNASSIGNED
            return

        # Advance the tracks to the vitals time so the range comparison is
        # against the predicted position, not the last LD2450 fix.
        if self._t2450 is not None and t > self._t2450:
            dt = _clamp_dt(t - self._t2450)
            for track in self._tracks:
                track.predict(dt)
            self._t2450 = t

        plausible: list[_Track] = []
        for track in self._tracks:
            x, y = float(track.state[0]), float(track.state[1])
            r = math.hypot(x, y)
            if r < 1e-6:
                continue
            if not (RANGE_MIN_M <= r <= RANGE_MAX_M):
                continue
            if abs(math.degrees(math.atan2(x, y))) > BEARING_MAX_DEG:
                continue
            if abs(r - dist) > max(0.5, 3.0 * SIGMA_RANGE_M):
                continue
            plausible.append(track)

        if len(plausible) == 1:
            track = plausible[0]
            self._update_range(track, dist)
            self._assigned = track.tid
            # The vitals are only *fused* with a fresh Cartesian fix; a track
            # carried by its motion model plus the range update is range-only.
            fresh = (t - track.last_hit_t) <= COAST_FLAG_S
            self._provenance = PROVENANCE_FUSED if fresh else PROVENANCE_RANGE_ONLY
        elif not plausible:
            self._provenance = PROVENANCE_UNASSIGNED
        else:
            self._provenance = PROVENANCE_UNASSIGNED

    def _update_range(self, track: _Track, dist: float) -> None:
        """Range-only KF update: ``h = sqrt(x^2 + y^2)``."""
        x, y = float(track.state[0]), float(track.state[1])
        r = math.hypot(x, y)
        if r < 1e-6:
            return
        H = np.array([x / r, y / r, 0.0, 0.0])
        S = float(H @ track.P @ H) + SIGMA_RANGE_M * SIGMA_RANGE_M
        if not math.isfinite(S) or S <= 1e-12:
            return  # singular innovation covariance: skip the update
        K = (track.P @ H) / S
        track.state = track.state + K * (dist - r)
        track.P = track.P - np.outer(K, H @ track.P)
        track.P = (track.P + track.P.T) / 2.0

    # -- reading ------------------------------------------------------------ #

    def snapshot(self, now: float | None = None) -> FusionSnapshot:
        """An immutable snapshot of the fusion state."""
        t = self._clock() if now is None else float(now)
        self._expire(t)
        tracks = tuple(
            FusionTrack(
                track_id=track.tid,
                x=float(track.state[0]),
                y=float(track.state[1]),
                vx=float(track.state[2]),
                vy=float(track.state[3]),
                position_covariance=(
                    float(track.P[0, 0]),
                    float(track.P[0, 1]),
                    float(track.P[1, 0]),
                    float(track.P[1, 1]),
                ),
                confirmed=track.confirmed,
                coasting=track.coasting,
                age_s=t - track.last_hit_t,
            )
            for track in self._tracks
        )
        # Provenance is recomputed HERE, not latched from the last LD6002
        # ingest: the badge must describe the track set that exists right
        # now, so it can never outlive its track (the "FUSED while both
        # console rows coast" contradiction).
        self._provenance = self._recompute_provenance(t)
        hr, br, dist, _status, vt = self._vitals
        vitals = FusionVitals(
            hr=hr,
            br=br,
            distance_m=dist,
            assigned_track_id=self._assigned,
            age_s=(t - vt) if vt is not None else None,
            provenance=self._provenance,
        )
        return FusionSnapshot(
            t_mono=t,
            tracks=tracks,
            vitals=vitals,
            ld2450_age_s=(t - self._t2450) if self._t2450 is not None else None,
            ld6002_age_s=(t - vt) if vt is not None else None,
            ld2450_rate_hz=self._rate(self._rv_times, t),
            ld6002_rate_hz=self._rate(self._lv_times, t),
        )

    def _recompute_provenance(self, t: float) -> str:
        """Derive provenance from the *current* track set + vitals validity.

        Runs at every :meth:`snapshot` with the same :data:`COAST_FLAG_S`
        threshold that drives the coasting flag, so ``FUSED`` and
        ``not coasting`` can never disagree. An assignment whose track has
        expired (deleted after :data:`DELETE_S`) is cleared here.
        """
        hr, br, dist, _status, _vt = self._vitals
        vitals_valid = (
            (dist is not None and dist > 0.0)
            or (hr is not None and hr > 0.0)
            or (br is not None and br > 0.0)
        )
        if not vitals_valid:
            self._assigned = None
            return PROVENANCE_NO_VITALS
        if self._assigned is not None and not any(
            track.tid == self._assigned for track in self._tracks
        ):
            # The assigned track was deleted: the badge dies with it.
            self._assigned = None
        if self._assigned is None:
            return PROVENANCE_UNASSIGNED
        track = next(
            track for track in self._tracks if track.tid == self._assigned
        )
        if (t - track.last_hit_t) <= COAST_FLAG_S:
            return PROVENANCE_FUSED
        return PROVENANCE_RANGE_ONLY

    @staticmethod
    def _rate(times: Iterable[float], now: float) -> float:
        """Ingestion rate over the last :data:`_RATE_WINDOW_S` seconds."""
        recent = [t for t in times if (now - t) <= _RATE_WINDOW_S]
        if len(recent) < 2:
            return 0.0
        span = now - recent[0]
        if span <= 0.0:
            return 0.0
        return (len(recent) - 1) / span
