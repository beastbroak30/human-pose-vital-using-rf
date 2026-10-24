"""Serial port discovery and baud-rate probing.

Deliberately **Qt-free**: this module is pure ``pyserial`` so it can be
imported (and tested) without a display. The Qt wrapper that runs the probe
off the GUI thread lives in :mod:`ruview_vitals.serial_worker`.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Final, Sequence

import serial
from serial.tools import list_ports as _list_ports

from ruview_vitals.protocol import FrameParser

__all__ = [
    "DEFAULT_CANDIDATES",
    "PROBE_TIMEOUT_S",
    "PROBE_MIN_FRAMES",
    "PortInfo",
    "list_ports",
    "probe_baud",
    "tag_for",
]

#: Baud rates the LD6002 is known to use. 115200 first -- it is what the
#: verified hardware actually runs at; 1382400 is the vendor default some
#: units ship with.
DEFAULT_CANDIDATES: Final[tuple[int, ...]] = (115200, 1382400)

#: A candidate baud is accepted when this many checksum-valid frames arrive
#: inside the probe window.
PROBE_MIN_FRAMES: Final[int] = 20

#: Length of the probe window in seconds.
PROBE_TIMEOUT_S: Final[float] = 2.0

#: USB vendor id -> human readable tag.
_VENDOR_TAGS: Final[tuple[tuple[int, str], ...]] = (
    (0x0403, "FTDI"),
    (0x10C4, "CP210x"),
    (0x1A86, "CH340"),
    (0x2341, "Arduino"),
    (0x067B, "Prolific"),
    (0x1B4F, "SparkFun"),
    (0x303A, "Espressif"),
    (0x2E8A, "Raspberry"),
)


@dataclass(frozen=True, slots=True)
class PortInfo:
    """One enumerated serial port."""

    device: str
    description: str
    hwid: str
    vid: int | None
    pid: int | None
    tag: str

    @property
    def label(self) -> str:
        """Text shown in the port dropdown."""
        parts = [self.device]
        if self.description:
            parts.append(self.description)
        if self.tag:
            parts.append(f"[{self.tag}]")
        return "  ".join(parts)


def tag_for(vid: int | None, description: str = "") -> str:
    """Classify a USB vendor id into a short chip-family tag."""
    if vid is not None:
        for known, tag in _VENDOR_TAGS:
            if vid == known:
                return tag
        return "USB"
    text = (description or "").lower()
    for needle, tag in (
        ("ftdi", "FTDI"),
        ("cp210", "CP210x"),
        ("ch34", "CH340"),
        ("usb-serial", "USB"),
    ):
        if needle in text:
            return tag
    return ""


def list_ports() -> list[PortInfo]:
    """Enumerate the serial ports of this machine.

    Never raises: a failure to talk to the OS yields an empty list so the GUI
    can simply show "no ports".
    """
    ports: list[PortInfo] = []
    try:
        raw = list(_list_ports.comports())
    except Exception:  # pragma: no cover - depends on the OS
        return ports
    for entry in raw:
        vid = getattr(entry, "vid", None)
        pid = getattr(entry, "pid", None)
        ports.append(
            PortInfo(
                device=str(entry.device),
                description=str(entry.description or ""),
                hwid=str(entry.hwid or ""),
                vid=vid,
                pid=pid,
                tag=tag_for(vid, entry.description or ""),
            )
        )
    return ports


def probe_baud(
    port: str,
    candidates: Sequence[int] = DEFAULT_CANDIDATES,
    timeout_s: float = PROBE_TIMEOUT_S,
    min_frames: int = PROBE_MIN_FRAMES,
    should_stop: Callable[[], bool] | None = None,
) -> int | None:
    """Find the baud rate that produces valid TinyFrames on ``port``.

    A candidate is accepted when at least ``min_frames`` checksum-valid frames
    arrive within ``timeout_s`` seconds. The port is opened and closed again
    for every candidate, and is closed on **every** exit path.

    Args:
        port: Device name, for example ``COM11``.
        candidates: Baud rates to try, in order.
        timeout_s: Probe window per candidate.
        min_frames: Checksum-valid frames required to accept a candidate.
        should_stop: Optional predicate; when it returns ``True`` the probe
            aborts early and returns ``None`` (used to cancel a probe while
            the window is closing).

    Returns:
        The working baud rate, or ``None`` when no candidate produced frames.
    """
    for baud in candidates:
        if should_stop is not None and should_stop():
            return None
        parser = FrameParser()
        handle: serial.Serial | None = None
        try:
            handle = serial.Serial(
                port=port,
                baudrate=int(baud),
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.1,
                write_timeout=1.0,
                rtscts=False,
                dsrdtr=False,
                xonxoff=False,
            )
        except Exception:
            # Port missing or busy -- try the next candidate.
            continue
        try:
            deadline = time.monotonic() + timeout_s
            while time.monotonic() < deadline:
                if should_stop is not None and should_stop():
                    return None
                try:
                    data = handle.read(4096)
                except Exception:
                    break
                if data:
                    parser.feed(data)
                    if parser.frames_ok >= min_frames:
                        return int(baud)
        except Exception:
            pass
        finally:
            try:
                if handle is not None:
                    handle.close()
            except Exception:
                pass
    return None
