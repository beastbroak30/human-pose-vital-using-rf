"""Protocol tests against the real HLK-LD6002 captures.

stdlib ``unittest`` only -- no pytest, no third-party deps.

Fixtures live in the repo's ``fixtures/`` directory (``<repo>/fixtures/com11_*.bin``),
resolved relative to this test file so the suite runs from any clone location.

If that directory is missing the fixtures are skipped (not failed) so the
suite still runs on a machine without the captures.
"""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

from ruview_vitals.protocol import (
    MAX_BUFFER,
    MAX_PAYLOAD,
    MIN_FRAME_SIZE,
    TYPE_BREATH_RATE,
    TYPE_DISTANCE,
    TYPE_HEART_RATE,
    TYPE_PERSON_BLOCK,
    TYPE_PHASE_BLOCK,
    TYPE_PHASE_PAIR,
    TYPE_QUALITY,
    TYPE_STATE,
    TYPE_STATUS,
    TYPE_TEXT,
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

# <repo>/fixtures — tests/app/../.. is the repo root.
FIXTURE_DIR = Path(__file__).resolve().parents[2] / "fixtures"

#: Captures that contain a real radar stream.
STREAM_FIXTURES = (
    "com11_115200.bin",
    "com11_person.bin",
    "com11_still.bin",
    "com11_breath.bin",
    "com11_dbg.bin",
)

#: Frame counts cross-checked against tools/ld6002/monitor/tf_decode.py
#: (the checksum oracle). A regression here means the framing changed.
EXPECTED_FRAME_COUNTS = {
    "com11_115200.bin": 882,
    "com11_person.bin": 2045,
    "com11_still.bin": 4266,
    "com11_breath.bin": 5912,
    "com11_dbg.bin": 1038,
}

#: The bad-baud negative case: 32 098 bytes of 0x00.
ALL_ZERO_FIXTURE = "com11_capture.bin"

#: Chunk sizes used to prove the parser is boundary independent.
CHUNK_SIZES = (1, 7, 64, 4096)


def fixture_path(name: str) -> Path:
    return FIXTURE_DIR / name


def read_fixture(name: str) -> bytes:
    return fixture_path(name).read_bytes()


def parse_all(data: bytes, chunk: int) -> tuple[FrameParser, list[Frame]]:
    """Feed ``data`` to a fresh parser in ``chunk``-byte slices."""
    parser = FrameParser()
    frames: list[Frame] = []
    for start in range(0, len(data), chunk):
        frames.extend(parser.feed(data[start:start + chunk]))
    return parser, frames


def parse_whole(data: bytes) -> tuple[FrameParser, list[Frame]]:
    return parse_all(data, len(data) or 1)


@unittest.skipUnless(
    FIXTURE_DIR.is_dir() and any(fixture_path(n).is_file() for n in STREAM_FIXTURES),
    f"LD6002 capture fixtures not found in {FIXTURE_DIR}",
)
class TestRealCaptures(unittest.TestCase):
    """Every real capture must parse cleanly and identically at any chunking."""

    def test_stream_fixtures_parse_without_errors(self) -> None:
        for name in STREAM_FIXTURES:
            with self.subTest(fixture=name):
                data = read_fixture(name)
                parser, frames = parse_whole(data)
                self.assertGreater(parser.frames_ok, 0, "no frames decoded")
                self.assertEqual(parser.frames_bad_hck, 0, "header checksum errors")
                self.assertEqual(parser.frames_bad_pck, 0, "payload checksum errors")
                self.assertEqual(parser.frames_bad_len, 0, "impossible LEN accepted")
                self.assertEqual(len(frames), parser.frames_ok)
                self.assertEqual(parser.bytes_in, fixture_path(name).stat().st_size)
                # Cross-check against the tf_decode.py checksum oracle.
                self.assertEqual(parser.frames_ok, EXPECTED_FRAME_COUNTS[name])
                # Every capture was cut mid-frame, so a partial frame may be
                # retained awaiting the rest. It must be at most one frame.
                self.assertLessEqual(
                    parser.buffered_bytes, MIN_FRAME_SIZE + MAX_PAYLOAD
                )
                # Some captures *start* mid-frame, so the leading bytes cannot
                # form a frame and are discarded while searching for the first
                # SOF. Nothing beyond that prefix may be dropped.
                self.assertEqual(parser.dropped_bytes, data.index(b"\x01"))

    def test_chunk_sizes_are_boundary_independent(self) -> None:
        """Feeding 1, 7, 64 or 4096 bytes at a time yields the same frames."""
        for name in STREAM_FIXTURES:
            data = read_fixture(name)
            _, baseline = parse_whole(data)
            baseline_ids = [(f.id, f.type, f.payload) for f in baseline]
            self.assertGreater(len(baseline_ids), 0, name)
            for chunk in CHUNK_SIZES:
                with self.subTest(fixture=name, chunk=chunk):
                    parser, frames = parse_all(data, chunk)
                    self.assertEqual(len(frames), len(baseline_ids))
                    self.assertEqual(
                        [(f.id, f.type, f.payload) for f in frames], baseline_ids
                    )
                    self.assertEqual(parser.frames_ok, len(baseline_ids))
                    self.assertEqual(parser.frames_bad_hck, 0)
                    self.assertEqual(parser.frames_bad_pck, 0)
                    self.assertLessEqual(
                        parser.buffered_bytes, MIN_FRAME_SIZE + MAX_PAYLOAD
                    )

    def test_all_zero_capture_yields_nothing(self) -> None:
        """The 1382400-on-115200 stream: a flood of 0x00, no valid frames."""
        path = fixture_path(ALL_ZERO_FIXTURE)
        if not path.is_file():
            self.skipTest(f"{ALL_ZERO_FIXTURE} missing")
        data = path.read_bytes()
        self.assertGreater(len(data), 0)
        parser, frames = parse_whole(data)
        self.assertEqual(frames, [])
        self.assertEqual(parser.frames_ok, 0)
        self.assertEqual(parser.frames_bad_hck, 0)
        self.assertEqual(parser.frames_bad_pck, 0)
        # Every byte was skipped while searching for SOF.
        self.assertEqual(parser.dropped_bytes, len(data))
        self.assertLessEqual(parser.buffered_bytes, MAX_BUFFER)

    def test_all_zero_capture_is_bounded_across_chunk_sizes(self) -> None:
        path = fixture_path(ALL_ZERO_FIXTURE)
        if not path.is_file():
            self.skipTest(f"{ALL_ZERO_FIXTURE} missing")
        data = path.read_bytes()
        for chunk in CHUNK_SIZES:
            with self.subTest(chunk=chunk):
                parser, frames = parse_all(data, chunk)
                self.assertEqual(frames, [])
                self.assertEqual(parser.frames_ok, 0)
                self.assertLessEqual(parser.buffered_bytes, MAX_BUFFER)

    def test_buffer_stays_bounded_under_flood(self) -> None:
        """More than MAX_BUFFER bytes without a single SOF must not grow."""
        parser = FrameParser()
        flood = b"\x00" * (MAX_BUFFER + 4096)
        parser.feed(flood)
        self.assertLessEqual(parser.buffered_bytes, MAX_BUFFER)
        self.assertEqual(parser.frames_ok, 0)
        self.assertGreaterEqual(parser.dropped_bytes, MAX_BUFFER)

    def test_residue_cap_drops_oldest_and_counts(self) -> None:
        """The 64 KiB safety net on the retained residue.

        Greedy parsing bounds the residue to one partial frame, so the cap is
        only reachable by handing the parser an oversized residue directly.
        """
        parser = FrameParser()
        parser._buf.extend(b"\x00" * (MAX_BUFFER + 100))  # noqa: SLF001
        parser._enforce_buffer_cap()  # noqa: SLF001
        self.assertEqual(parser.buffered_bytes, MAX_BUFFER)
        self.assertEqual(parser.dropped_bytes, 100)


@unittest.skipUnless(
    FIXTURE_DIR.is_dir() and fixture_path("com11_breath.bin").is_file(),
    "com11_breath.bin fixture not found",
)
class TestBreathFixtureValues(unittest.TestCase):
    """Value-level assertions on the capture with a person breathing."""

    @classmethod
    def setUpClass(cls) -> None:
        _, frames = parse_whole(read_fixture("com11_breath.bin"))
        cls.frames = frames
        cls.heart = [v for v in map(decode_heart_rate, frames) if v is not None]
        cls.breath = [v for v in map(decode_breath_rate, frames) if v is not None]
        cls.dist = [v for v in map(decode_distance, frames) if v is not None]

    def test_heart_rate_range(self) -> None:
        self.assertGreater(len(self.heart), 0)
        valid = [v for v in self.heart if v > 0.0]
        self.assertGreater(len(valid), 0, "no non-zero heart rate decoded")
        self.assertGreaterEqual(min(valid), 40.0)
        self.assertLessEqual(max(valid), 180.0)
        # Zeros are the empty-room / no-target frames, and are expected.
        self.assertEqual(len(self.heart) - len(valid), self.heart.count(0.0))

    def test_breath_rate_range(self) -> None:
        self.assertGreater(len(self.breath), 0)
        valid = [v for v in self.breath if v > 0.0]
        self.assertGreater(len(valid), 0, "no non-zero breath rate decoded")
        self.assertGreaterEqual(min(valid), 0.0)
        self.assertLessEqual(max(valid), 40.0)

    def test_distance_range(self) -> None:
        self.assertGreater(len(self.dist), 0)
        flags = [f for f, _ in self.dist]
        dists = [d for _, d in self.dist]
        valid = [d for d in dists if d > 0.0]
        self.assertGreater(len(valid), 0, "no non-zero distance decoded")
        self.assertGreaterEqual(min(valid), 10.0)
        self.assertLessEqual(max(valid), 300.0)
        # Verified invariant across every capture: distance == 0 iff flag == 0.
        self.assertEqual(sum(1 for d in dists if d == 0.0), sum(1 for f in flags if f == 0))

    def test_counts_match_frame_types(self) -> None:
        n_heart = sum(1 for f in self.frames if f.type == TYPE_HEART_RATE)
        n_breath = sum(1 for f in self.frames if f.type == TYPE_BREATH_RATE)
        n_dist = sum(1 for f in self.frames if f.type == TYPE_DISTANCE)
        self.assertEqual(len(self.heart), n_heart)
        self.assertEqual(len(self.breath), n_breath)
        self.assertEqual(len(self.dist), n_dist)
        self.assertEqual(n_dist, n_breath, "distance and breath are sent together")


@unittest.skipUnless(
    FIXTURE_DIR.is_dir() and fixture_path("com11_person.bin").is_file(),
    "com11_person.bin fixture not found",
)
class TestDecoderShapes(unittest.TestCase):
    """Structural checks on the decoded payload shapes."""

    @classmethod
    def setUpClass(cls) -> None:
        _, cls.frames = parse_whole(read_fixture("com11_person.bin"))

    def test_state_and_quality_are_little_endian(self) -> None:
        """``01 00`` must decode to 1, not 256.

        The live CLI (ld6002_view.py) reads these as big-endian and therefore
        reports 256; the notes say ``01 00`` means "person present".
        """
        states = [v for v in map(decode_state, self.frames) if v is not None]
        quals = [v for v in map(decode_quality, self.frames) if v is not None]
        self.assertGreater(len(states), 0)
        self.assertGreater(len(quals), 0)
        self.assertLessEqual(max(states), 2)
        self.assertLessEqual(max(quals), 1)

    def test_status_values(self) -> None:
        statuses = [v for v in map(decode_status, self.frames) if v is not None]
        self.assertGreater(len(statuses), 0)
        self.assertTrue(set(statuses) <= {0, 1, 2}, statuses)

    def test_person_block_is_20_bytes(self) -> None:
        blocks = [v for v in map(decode_person_block, self.frames) if v is not None]
        self.assertGreater(len(blocks), 0)
        for flag, phase_a, phase_b, counter, reserved in blocks:
            self.assertIn(flag, (0, 1))
            self.assertIsInstance(phase_a, float)
            self.assertIsInstance(phase_b, float)
            self.assertIsInstance(counter, int)
            self.assertIsInstance(reserved, int)

    def test_phase_block_is_3_floats(self) -> None:
        blocks = [v for v in map(decode_phase_block, self.frames) if v is not None]
        self.assertGreater(len(blocks), 0)
        for values in blocks:
            self.assertEqual(len(values), 3)
            for value in values:
                self.assertIsInstance(value, float)

    def test_phase_pair_is_2_floats(self) -> None:
        pairs = [v for v in map(decode_phase_pair, self.frames) if v is not None]
        self.assertGreater(len(pairs), 0)
        for values in pairs:
            self.assertEqual(len(values), 2)

    def test_module_text_decodes(self) -> None:
        texts = [v for v in map(decode_text, self.frames) if v is not None]
        self.assertGreater(len(texts), 0)
        for text in texts:
            self.assertEqual(text, text.strip())
            self.assertTrue(text, "empty module text")
        self.assertTrue(any("heart rate" in t or "breath rate" in t for t in texts))

    def test_decode_frame_dispatch(self) -> None:
        seen_types = set()
        for frame in self.frames:
            value = decode_frame(frame)
            if value is not None:
                seen_types.add(frame.type)
        self.assertIn(TYPE_HEART_RATE, seen_types)
        self.assertIn(TYPE_DISTANCE, seen_types)


class TestSyntheticFrames(unittest.TestCase):
    """Hand-built frames: resync, LEN=0, wrong lengths, corruption."""

    @staticmethod
    def build(frame_id: int, frame_type: int, payload: bytes) -> bytes:
        """Build one TinyFrame exactly the way the module does."""
        header = bytes([0x01]) + frame_id.to_bytes(2, "big")
        header += len(payload).to_bytes(2, "big")
        header += frame_type.to_bytes(2, "big")
        hck = 0xFF
        for byte in header:
            hck ^= byte
        pck = 0xFF
        for byte in payload:
            pck ^= byte
        return header + bytes([hck]) + payload + bytes([pck])

    def test_round_trip_single_frame(self) -> None:
        raw = self.build(0x1234, TYPE_HEART_RATE, struct.pack("<f", 87.5))
        parser = FrameParser()
        frames = parser.feed(raw)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].id, 0x1234)
        self.assertEqual(frames[0].type, TYPE_HEART_RATE)
        self.assertEqual(decode_heart_rate(frames[0]), 87.5)
        self.assertEqual(parser.frames_ok, 1)
        self.assertEqual(parser.frames_bad_hck, 0)
        self.assertEqual(parser.frames_bad_pck, 0)

    def test_resync_after_garbage(self) -> None:
        """valid frame + 5 garbage bytes + valid frame -> both frames recovered."""
        first = self.build(0x0001, TYPE_STATUS, b"\x01")
        second = self.build(0x0002, TYPE_STATUS, b"\x02")
        garbage = b"\xde\xad\xbe\xef\x00"
        parser = FrameParser()
        frames = parser.feed(first + garbage + second)
        self.assertEqual(len(frames), 2)
        self.assertEqual(frames[0].id, 0x0001)
        self.assertEqual(frames[1].id, 0x0002)
        self.assertEqual([decode_status(f) for f in frames], [1, 2])
        self.assertEqual(parser.frames_ok, 2)
        self.assertEqual(parser.dropped_bytes, len(garbage))

    def test_resync_is_independent_of_chunking(self) -> None:
        first = self.build(0x0001, TYPE_STATUS, b"\x01")
        second = self.build(0x0002, TYPE_STATUS, b"\x02")
        garbage = b"\xde\xad\xbe\xef\x00"
        blob = first + garbage + second
        for chunk in CHUNK_SIZES:
            with self.subTest(chunk=chunk):
                parser, frames = parse_all(blob, chunk)
                self.assertEqual(len(frames), 2)
                self.assertEqual(parser.frames_ok, 2)

    def test_zero_length_payload_is_tolerated(self) -> None:
        raw = self.build(0x0042, 0x0999, b"")
        parser = FrameParser()
        frames = parser.feed(raw)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].payload, b"")
        self.assertEqual(frames[0].type, 0x0999)
        self.assertEqual(parser.frames_ok, 1)
        self.assertEqual(parser.frames_bad_pck, 0)

    def test_corrupt_header_checksum_counts_and_resyncs(self) -> None:
        raw = bytearray(self.build(0x0007, TYPE_STATUS, b"\x01"))
        raw[7] ^= 0xFF  # break HCK
        good = self.build(0x0008, TYPE_STATUS, b"\x03")
        parser = FrameParser()
        frames = parser.feed(bytes(raw) + good)
        # The broken frame may be re-entered several times while the parser
        # walks byte by byte, so only the lower bound is deterministic.
        self.assertGreaterEqual(parser.frames_bad_hck, 1)
        self.assertEqual(parser.frames_ok, 1)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].id, 0x0008)

    def test_corrupt_payload_checksum_counts_and_resyncs(self) -> None:
        raw = bytearray(self.build(0x0009, TYPE_STATUS, b"\x01"))
        raw[-1] ^= 0xFF  # break PCK
        good = self.build(0x000A, TYPE_STATUS, b"\x03")
        parser = FrameParser()
        frames = parser.feed(bytes(raw) + good)
        self.assertEqual(parser.frames_bad_pck, 1)
        self.assertEqual(parser.frames_ok, 1)
        self.assertEqual(len(frames), 1)

    def test_partial_frame_is_buffered_until_complete(self) -> None:
        raw = self.build(0x000B, TYPE_DISTANCE,
                         struct.pack("<I", 1) + struct.pack("<f", 51.7))
        parser = FrameParser()
        for i in range(len(raw) - 1):
            self.assertEqual(parser.feed(raw[i:i + 1]), [])
            self.assertEqual(parser.frames_ok, 0)
        frames = parser.feed(raw[-1:])
        self.assertEqual(len(frames), 1)
        flag, distance = decode_distance(frames[0])
        self.assertEqual(flag, 1)
        self.assertAlmostEqual(distance, 51.7, places=3)

    def test_defensive_length_checks_return_none(self) -> None:
        """Wrong-length payloads yield None, never struct.error."""
        short = Frame(id=1, type=TYPE_HEART_RATE, payload=b"\x00\x00")
        long = Frame(id=1, type=TYPE_HEART_RATE, payload=b"\x00" * 8)
        self.assertIsNone(decode_heart_rate(short))
        self.assertIsNone(decode_heart_rate(long))
        self.assertIsNone(decode_breath_rate(short))
        self.assertIsNone(decode_distance(Frame(id=1, type=TYPE_DISTANCE, payload=b"\x00" * 4)))
        self.assertIsNone(decode_state(Frame(id=1, type=TYPE_STATE, payload=b"\x00")))
        self.assertIsNone(decode_quality(Frame(id=1, type=TYPE_QUALITY, payload=b"\x00")))
        self.assertIsNone(decode_status(Frame(id=1, type=TYPE_STATUS, payload=b"")))
        self.assertIsNone(decode_phase_pair(Frame(id=1, type=TYPE_PHASE_PAIR, payload=b"\x00" * 4)))
        self.assertIsNone(decode_phase_block(Frame(id=1, type=TYPE_PHASE_BLOCK, payload=b"\x00" * 8)))
        self.assertIsNone(decode_person_block(Frame(id=1, type=TYPE_PERSON_BLOCK, payload=b"\x00" * 16)))

    def test_text_of_any_length_is_accepted(self) -> None:
        """0x0100 is variable length (12..24 B observed on the module)."""
        for payload in (b"x", b"heart rate = 87.000000 ", b"invalid = 14 "):
            with self.subTest(payload=payload):
                self.assertEqual(decode_text(Frame(id=1, type=TYPE_TEXT, payload=payload)),
                                 payload.decode().strip())
        # Wrong type -> None
        self.assertIsNone(decode_text(Frame(id=1, type=TYPE_STATUS, payload=b"x")))

    def test_wrong_type_returns_none(self) -> None:
        frame = Frame(id=1, type=TYPE_TEXT, payload=struct.pack("<f", 87.0))
        self.assertIsNone(decode_heart_rate(frame))
        self.assertIsNone(decode_distance(frame))

    def test_frame_is_frozen(self) -> None:
        frame = Frame(id=1, type=TYPE_STATUS, payload=b"\x01")
        with self.assertRaises(Exception):
            frame.id = 2  # type: ignore[misc]

    def test_reset_clears_everything(self) -> None:
        parser = FrameParser()
        parser.feed(self.build(1, TYPE_STATUS, b"\x01"))
        parser.reset()
        self.assertEqual(parser.bytes_in, 0)
        self.assertEqual(parser.frames_ok, 0)
        self.assertEqual(parser.dropped_bytes, 0)
        self.assertEqual(parser.buffered_bytes, 0)


if __name__ == "__main__":
    unittest.main()
