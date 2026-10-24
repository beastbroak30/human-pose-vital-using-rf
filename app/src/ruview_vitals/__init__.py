"""RuView Vitals -- HLK-LD6002 60 GHz vitals radar desktop app.

Phase 1 exposes the stdlib-only protocol layer (:mod:`ruview_vitals.protocol`):
TinyFrame framing, streaming parsing and typed payload decoders.
"""

from __future__ import annotations

from ruview_vitals.protocol import (
    Frame,
    FrameParser,
    decode_breath_rate,
    decode_distance,
    decode_frame,
    decode_heart_rate,
    decode_person_block,
    decode_phase_block,
    decode_phase_pair,
    decode_quality,
    decode_state,
    decode_status,
    decode_text,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "Frame",
    "FrameParser",
    "decode_breath_rate",
    "decode_distance",
    "decode_frame",
    "decode_heart_rate",
    "decode_person_block",
    "decode_phase_block",
    "decode_phase_pair",
    "decode_quality",
    "decode_state",
    "decode_status",
    "decode_text",
]
