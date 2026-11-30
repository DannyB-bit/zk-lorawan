#!/usr/bin/env python3
"""Chunk-boundary regressions for raw 245-byte chirp reassembly."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from chirp_raw_rx import extract_chunk  # noqa: E402


class RawChunkTests(unittest.TestCase):
    def test_preserves_significant_trailing_zero_bytes(self):
        chunk = b"payload-with-zero-tail" + bytes(7)
        plaintext = b"\x02\x01\x00" + chunk
        plaintext = plaintext.ljust(183, b"\x00")
        extracted = extract_chunk(plaintext, {"chunk_bytes": len(chunk)})
        self.assertEqual(extracted, chunk)

    def test_rejects_declared_length_overflow(self):
        with self.assertRaises(ValueError):
            extract_chunk(bytes(10), {"chunk_bytes": 11})


if __name__ == "__main__":
    unittest.main(verbosity=2)
