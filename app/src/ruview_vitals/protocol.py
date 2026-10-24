"""TinyFrame protocol layer for the HLK-LD6002 60 GHz vitals radar.

Pure stdlib. No serial, no Qt, no numpy -- this module is the single source of
truth for framing so that the serial worker, the model and the GUI all agree.

Frame layout (verified on hardware, 115200 8N1, FTDI FT232RL -> COM11)::

    SOF 0x01 | ID u16 BE | LEN u16 BE | TYPE u16 BE | HCK | payload[LEN] | PCK

* ``HCK`` = ``~XOR`` of the first 7 header bytes (SOF..TYPE), i.e. ``x ^ 0xFF``.
* ``PCK`` = ``~XOR`` of the payload bytes. For ``LEN == 0`` that is ``0xFF``.
* Header fields are **big-endian**; every payload scalar is **little-endian**
  (floats included -- distance is little-endian too).

Payload decoding notes that contradict older notes in ``docs/ld6002-notes.md``
(see module docstring of :mod:`ruview_vitals.protocol` for the full list):

* ``0x0A18`` state and ``0x0F09`` quality carry ``01 00`` for
  "person present" / "valid" -> **little-endian** ``u16`` == 1.
* ``0x0A04`` is **LEN 20** = ``u32 flag | f32 | f32 | i32 | u32`` (not 16).
* ``0x0A13`` is **LEN 12** = three little-endian ``f32``.

Performance notes (PHASE 3)
---------------------------
The parser is on the hot path of every serial read, so three things were
tuned without changing a single bit of its behaviour:

* the header checksum is one unrolled expression over the seven header bytes
  instead of a Python loop over a slice copy;
* the payload checksum uses :func:`_xor_bytes`, a big-integer lane fold with a
  fixed number of rounds, instead of a Python loop over every payload byte;
* the retained buffer is compacted through a *cursor* instead of deleting the
  consumed prefix on every call, which turns the per-call ``O(n)`` memmove
  into an amortised ``O(1)`` one.  The cursor never changes which frames are
  accepted -- see :class:`FrameParser`.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Final

__all__ = [
    "SOF",
    "HEADER_SIZE",
    "MIN_FRAME_SIZE",
    "MAX_PAYLOAD",
    "MAX_BUFFER",
    "TYPE_STATUS",
    "TYPE_STATE",
    "TYPE_QUALITY",
    "TYPE_DISTANCE",
    "TYPE_HEART_RATE",
    "TYPE_BREATH_RATE",
    "TYPE_PHASE_PAIR",
    "TYPE_PERSON_BLOCK",
    "TYPE_PHASE_BLOCK",
    "TYPE_TEXT",
    "STATUS_NAMES",
    "Frame",
    "FrameParser",
    "decode_status",
    "decode_state",
    "decode_quality",
    "decode_distance",
    "decode_heart_rate",
    "decode_breath_rate",
    "decode_phase_pair",
    "decode_person_block",
    "decode_phase_block",
    "decode_text",
    "decode_frame",
]

# --------------------------------------------------------------------------- #
# Framing constants
# --------------------------------------------------------------------------- #

SOF: Final[int] = 0x01
#: SOF(1) + ID(2) + LEN(2) + TYPE(2) + HCK(1)
HEADER_SIZE: Final[int] = 8
#: Smallest legal frame: header + empty payload + PCK.
MIN_FRAME_SIZE: Final[int] = HEADER_SIZE + 1
#: Largest payload we will believe. The module never sends more than ~24 B.
MAX_PAYLOAD: Final[int] = 512
#: Hard cap on the streaming buffer; oldest bytes are dropped past this.
MAX_BUFFER: Final[int] = 64 * 1024

# --------------------------------------------------------------------------- #
# Message types (all observed on the live unit)
# --------------------------------------------------------------------------- #

TYPE_STATUS: Final[int] = 0x0A38        # LEN 1  : 0=empty, 1=person, 2=measuring
TYPE_STATE: Final[int] = 0x0A18         # LEN 2  : u16 LE, 1 = person present
TYPE_QUALITY: Final[int] = 0x0F09       # LEN 2  : u16 LE signal quality
TYPE_DISTANCE: Final[int] = 0x0A16      # LEN 8  : u32 LE flag + f32 LE cm
TYPE_HEART_RATE: Final[int] = 0x0A15    # LEN 4  : f32 LE bpm
TYPE_BREATH_RATE: Final[int] = 0x0A14   # LEN 4  : f32 LE rpm
TYPE_PHASE_PAIR: Final[int] = 0x0A17    # LEN 8  : 2 x f32 LE
TYPE_PERSON_BLOCK: Final[int] = 0x0A04  # LEN 20 : u32 + 2 x f32 + i32 + u32
TYPE_PHASE_BLOCK: Final[int] = 0x0A13   # LEN 12 : 3 x f32 LE
TYPE_TEXT: Final[int] = 0x0100          # LEN var: ASCII module text

#: Human labels for the ``0x0A38`` status byte.
STATUS_NAMES: Final[dict[int, str]] = {0: "empty", 1: "person", 2: "measuring"}


@dataclass(frozen=True, slots=True)
class Frame:
    """One validated TinyFrame.

    Only frames that passed *both* checksums are ever constructed, so
    ``payload`` is trustworthy.
    """

    id: int
    type: int
    payload: bytes

    def __len__(self) -> int:
        return len(self.payload)

    @property
    def type_hex(self) -> str:
        """``0x0A15`` style rendering of :attr:`type`."""
        return f"0x{self.type:04X}"


# --------------------------------------------------------------------------- #
# Fast frame construction
#
# A frozen dataclass builds its ``__init__`` from three ``object.__setattr__``
# calls, which costs ~570 ns per frame -- more than the whole checksum work
# and ~12 % of the total parse time.  Filling the three slot descriptors
# directly costs ~310 ns while the class stays a frozen, slotted dataclass:
# it is still immutable, still hashable and still compares by value.
# --------------------------------------------------------------------------- #

_FRAME_NEW = Frame.__new__
_FRAME_SET_ID = Frame.__dict__["id"].__set__
_FRAME_SET_TYPE = Frame.__dict__["type"].__set__
_FRAME_SET_PAYLOAD = Frame.__dict__["payload"].__set__


def _new_frame(frame_id: int, frame_type: int, payload: bytes) -> Frame:
    """Build a :class:`Frame` without paying for the dataclass ``__init__``."""
    frame = _FRAME_NEW(Frame)
    _FRAME_SET_ID(frame, frame_id)
    _FRAME_SET_TYPE(frame, frame_type)
    _FRAME_SET_PAYLOAD(frame, payload)
    return frame


# --------------------------------------------------------------------------- #
# Checksum helpers
# --------------------------------------------------------------------------- #

#: Payloads longer than this fall back to the plain per-byte loop inside
#: :func:`_xor_bytes`.  The LD6002 never sends more than 24 payload bytes.
_XOR_FOLD_MAX: Final[int] = 64


def _xor_bytes(payload: bytes) -> int:
    """Return the XOR of every byte of ``payload``.

    The TinyFrame payload checksum is ``0xFF ^ xor(payload)``; this helper
    returns the raw XOR so the caller can apply the inversion once.

    The payload is loaded into a single big integer and folded lane by lane
    (``n ^= n >> 8``, then ``n ^= n >> 16`` and so on).  Each round doubles the
    number of bytes covered by the lowest lane, so a fixed number of rounds
    -- depending only on the payload length, never on its content -- yields
    the XOR of every byte in the lowest lane.  The cost is therefore
    independent of the payload length instead of a Python-level loop over
    every byte.

    Payloads longer than :data:`_XOR_FOLD_MAX` bytes (the module never sends
    those) fall back to the plain loop.
    """
    size = len(payload)
    if size > _XOR_FOLD_MAX:
        total = 0
        for byte in payload:
            total ^= byte
        return total

    value = int.from_bytes(payload, "little")
    if size > 1:
        value ^= value >> 8
    if size > 2:
        value ^= value >> 16
    if size > 4:
        value ^= value >> 32
    if size > 8:
        value ^= value >> 64
    if size > 16:
        value ^= value >> 128
    if size > 32:
        value ^= value >> 256
    return value & 0xFF


# --------------------------------------------------------------------------- #
# Streaming parser
# --------------------------------------------------------------------------- #


class FrameParser:
    """Streaming TinyFrame parser.

    The parser is a byte-oriented state machine that is fed arbitrary chunks;
    it buffers across chunk boundaries, so the caller can hand it whatever a
    serial read returns (1 byte or 4096 bytes) and get identical results.

    Recovery rule: on *any* framing failure the parser advances the buffer by
    exactly one byte and retries. A single corrupt byte therefore costs at
    most one byte of stream, never the remainder of the capture.

    The retained buffer is bounded at :data:`MAX_BUFFER`; past that the oldest
    *unconsumed* bytes are discarded and counted in :attr:`dropped_bytes`. In
    practice the residue never exceeds one partial frame, because :meth:`feed`
    parses greedily and only bounds what it *keeps* -- never the bytes it has
    not looked at yet.

    Buffer handling
    ---------------
    The consumed prefix is not deleted from the front of the buffer after
    every call -- that memmove is ``O(len(buffer))`` and would make a
    byte-at-a-time feed quadratic.  Instead a *cursor* (:attr:`_scan`) marks
    how far the parser has already looked, and the prefix is only removed once
    it is worth the memmove (the buffer is fully consumed, or the cursor has
    passed the middle of the buffer).  The cursor is an implementation detail:
    it never changes which frames are accepted nor the counters.
    """

    __slots__ = (
        "_buf",
        "_scan",
        "_bytes_in",
        "_frames_ok",
        "_frames_bad_hck",
        "_frames_bad_pck",
        "_frames_bad_len",
        "_dropped_bytes",
    )

    def __init__(self) -> None:
        self._buf = bytearray()
        self._scan = 0
        self._bytes_in = 0
        self._frames_ok = 0
        self._frames_bad_hck = 0
        self._frames_bad_pck = 0
        self._frames_bad_len = 0
        self._dropped_bytes = 0

    # -- counters ---------------------------------------------------------- #

    @property
    def bytes_in(self) -> int:
        """Total bytes handed to :meth:`feed`."""
        return self._bytes_in

    @property
    def frames_ok(self) -> int:
        """Frames that passed both the header and the payload checksum."""
        return self._frames_ok

    @property
    def frames_bad_hck(self) -> int:
        """Header checksum failures (the 7 header bytes did not agree)."""
        return self._frames_bad_hck

    @property
    def frames_bad_pck(self) -> int:
        """Payload checksum failures."""
        return self._frames_bad_pck

    @property
    def frames_bad_len(self) -> int:
        """Frames whose header checksum was valid but whose LEN was impossible."""
        return self._frames_bad_len

    @property
    def dropped_bytes(self) -> int:
        """Bytes discarded while resyncing or because the buffer overflowed."""
        return self._dropped_bytes

    @property
    def buffered_bytes(self) -> int:
        """Bytes currently held back waiting for the rest of a frame."""
        return len(self._buf) - self._scan

    # -- API --------------------------------------------------------------- #

    def reset(self) -> None:
        """Drop the buffer and zero every counter."""
        self._buf.clear()
        self._scan = 0
        self._bytes_in = 0
        self._frames_ok = 0
        self._frames_bad_hck = 0
        self._frames_bad_pck = 0
        self._frames_bad_len = 0
        self._dropped_bytes = 0

    def feed(self, data: bytes) -> list[Frame]:
        """Consume ``data`` and return every frame completed by it.

        Args:
            data: Raw bytes from the UART. May be empty or any length.

        Returns:
            The frames that became complete during this call, in stream order.
        """
        if not data:
            return []

        buf = self._buf
        buf += data
        self._bytes_in += len(data)

        frames: list[Frame] = []
        append = frames.append
        i = self._scan
        n = len(buf)

        # The counters are accumulated in locals and written back once: an
        # attribute round trip costs about as much as the checksum itself.
        dropped = 0
        bad_hck = 0
        bad_pck = 0
        bad_len = 0
        ok = 0

        find = buf.find
        while i < n:
            # --- locate SOF ------------------------------------------------ #
            start = find(SOF, i)
            if start < 0:
                # Nothing that could start a frame: discard the rest.
                dropped += n - i
                i = n
                break
            if start > i:
                dropped += start - i
                i = start

            # --- need at least a full header + PCK ------------------------- #
            if n - i < MIN_FRAME_SIZE:
                break

            # --- header checksum ------------------------------------------- #
            # ~XOR of the seven header bytes, unrolled: no slice copy, no
            # Python-level loop.
            calc_hck = (
                0xFF
                ^ buf[i]
                ^ buf[i + 1]
                ^ buf[i + 2]
                ^ buf[i + 3]
                ^ buf[i + 4]
                ^ buf[i + 5]
                ^ buf[i + 6]
            )
            if calc_hck != buf[i + 7]:
                bad_hck += 1
                dropped += 1
                i += 1
                continue

            frame_id, length, frame_type = struct.unpack_from(">HHH", buf, i + 1)

            # --- payload length sanity ------------------------------------- #
            if length > MAX_PAYLOAD:
                # Header checksum was fine but LEN is impossible -> corrupt
                # stream, not a real frame.
                bad_len += 1
                dropped += 1
                i += 1
                continue

            total = HEADER_SIZE + length + 1
            if n - i < total:
                break  # wait for the rest of the payload

            payload = bytes(buf[i + HEADER_SIZE:i + HEADER_SIZE + length])
            if (0xFF ^ _xor_bytes(payload)) != buf[i + HEADER_SIZE + length]:
                bad_pck += 1
                dropped += 1
                i += 1
                continue

            append(_new_frame(frame_id, frame_type, payload))
            ok += 1
            i += total

        # --- write the counters back -------------------------------------- #
        if dropped:
            self._dropped_bytes += dropped
        if bad_hck:
            self._frames_bad_hck += bad_hck
        if bad_pck:
            self._frames_bad_pck += bad_pck
        if bad_len:
            self._frames_bad_len += bad_len
        if ok:
            self._frames_ok += ok

        # --- compaction ---------------------------------------------------- #
        # Only move the buffer when it pays off: fully consumed, or the
        # cursor has passed the middle.  Otherwise the consumed prefix stays
        # put and the cursor keeps the parse position.
        if i:
            if i == n or i * 2 >= len(buf):
                del buf[:i]
                i = 0

        self._scan = i

        # The cap applies to the *retained residue*, never to raw input:
        # frames that are already present in ``data`` must not be thrown
        # away, so we parse greedily first and only then bound what we keep.
        if len(buf) - i > MAX_BUFFER:
            self._enforce_buffer_cap()

        return frames

    def _enforce_buffer_cap(self) -> None:
        """Keep the retained residue under :data:`MAX_BUFFER`.

        Greedy parsing already bounds the residue to one partial frame
        (``MIN_FRAME_SIZE + MAX_PAYLOAD`` bytes); this is the safety net for
        the case where a partial frame is never completed.  The oldest
        *unconsumed* bytes are dropped -- the consumed prefix is not counted
        as dropped, exactly as before the cursor was introduced.
        """
        buf = self._buf
        scan = self._scan
        overflow = (len(buf) - scan) - MAX_BUFFER
        if overflow > 0:
            del buf[scan:scan + overflow]
            self._dropped_bytes += overflow


# --------------------------------------------------------------------------- #
# Payload decoders
#
# Every decoder is defensive: a payload of the wrong length yields ``None``
# instead of raising ``struct.error``. Callers (GUI/model) can then simply
# treat ``None`` as "not available right now".
# --------------------------------------------------------------------------- #


def decode_status(frame: Frame) -> int | None:
    """``0x0A38`` -> status byte (0 empty, 1 person, 2 measuring)."""
    if frame.type != TYPE_STATUS or len(frame.payload) != 1:
        return None
    return frame.payload[0]


def decode_state(frame: Frame) -> int | None:
    """``0x0A18`` -> ``u16`` LE state (1 = person present)."""
    if frame.type != TYPE_STATE or len(frame.payload) != 2:
        return None
    return struct.unpack("<H", frame.payload)[0]


def decode_quality(frame: Frame) -> int | None:
    """``0x0F09`` -> ``u16`` LE signal quality."""
    if frame.type != TYPE_QUALITY or len(frame.payload) != 2:
        return None
    return struct.unpack("<H", frame.payload)[0]


def decode_distance(frame: Frame) -> tuple[int, float] | None:
    """``0x0A16`` -> ``(flag, distance_cm)``.

    ``flag`` is 0 when no target is present, in which case the distance is 0
    as well (verified across every fixture: ``distance == 0`` iff ``flag == 0``).
    """
    if frame.type != TYPE_DISTANCE or len(frame.payload) != 8:
        return None
    flag = struct.unpack("<I", frame.payload[:4])[0]
    distance_cm = struct.unpack("<f", frame.payload[4:8])[0]
    return flag, distance_cm


def decode_heart_rate(frame: Frame) -> float | None:
    """``0x0A15`` -> heart rate in bpm."""
    if frame.type != TYPE_HEART_RATE or len(frame.payload) != 4:
        return None
    return struct.unpack("<f", frame.payload)[0]


def decode_breath_rate(frame: Frame) -> float | None:
    """``0x0A14`` -> breath rate in rpm."""
    if frame.type != TYPE_BREATH_RATE or len(frame.payload) != 4:
        return None
    return struct.unpack("<f", frame.payload)[0]


def decode_phase_pair(frame: Frame) -> tuple[float, float] | None:
    """``0x0A17`` -> two little-endian ``f32`` phase values."""
    if frame.type != TYPE_PHASE_PAIR or len(frame.payload) != 8:
        return None
    return struct.unpack("<2f", frame.payload)


def decode_person_block(frame: Frame) -> tuple[int, float, float, int, int] | None:
    """``0x0A04`` -> ``(flag, phase_a, phase_b, counter, reserved)``.

    LEN is 20, not 16: ``u32 | f32 | f32 | i32 | u32``, all little-endian.
    """
    if frame.type != TYPE_PERSON_BLOCK or len(frame.payload) != 20:
        return None
    flag, phase_a, phase_b, counter, reserved = struct.unpack("<IffiI", frame.payload)
    return flag, phase_a, phase_b, counter, reserved


def decode_phase_block(frame: Frame) -> tuple[float, float, float] | None:
    """``0x0A13`` -> three little-endian ``f32`` phase values (LEN 12)."""
    if frame.type != TYPE_PHASE_BLOCK or len(frame.payload) != 12:
        return None
    return struct.unpack("<3f", frame.payload)


def decode_text(frame: Frame) -> str | None:
    """``0x0100`` -> module ASCII text, stripped.

    The module emits things like ``"heart rate = 87.000000 "`` and
    ``"invalid = 14 "``. Undecodable bytes become U+FFFD rather than raising.
    """
    if frame.type != TYPE_TEXT:
        return None
    return frame.payload.decode("utf-8", errors="replace").strip()


def decode_frame(frame: Frame) -> object | None:
    """Dispatch ``frame`` to the matching decoder.

    Returns the decoded value (or ``None`` when the frame type is unknown or
    the payload length is wrong).
    """
    if frame.type == TYPE_STATUS:
        return decode_status(frame)
    if frame.type == TYPE_STATE:
        return decode_state(frame)
    if frame.type == TYPE_QUALITY:
        return decode_quality(frame)
    if frame.type == TYPE_DISTANCE:
        return decode_distance(frame)
    if frame.type == TYPE_HEART_RATE:
        return decode_heart_rate(frame)
    if frame.type == TYPE_BREATH_RATE:
        return decode_breath_rate(frame)
    if frame.type == TYPE_PHASE_PAIR:
        return decode_phase_pair(frame)
    if frame.type == TYPE_PERSON_BLOCK:
        return decode_person_block(frame)
    if frame.type == TYPE_PHASE_BLOCK:
        return decode_phase_block(frame)
    if frame.type == TYPE_TEXT:
        return decode_text(frame)
    return None
