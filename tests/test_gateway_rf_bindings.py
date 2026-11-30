#!/usr/bin/env python3
"""Gateway regressions for the 10-input RF-bound proof bundle."""
from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gateway.gateway import ZKVerifier, generate_real_demo_proof  # noqa: E402
from proof_compression.lld_ac_encoder import LLDACEncoder  # noqa: E402


class GatewayRFBindingTests(unittest.TestCase):
    PAYLOAD = bytes(range(57))

    @classmethod
    def setUpClass(cls) -> None:
        proof = generate_real_demo_proof(payload=cls.PAYLOAD)
        cls.proof = proof
        cls.bundle = b"".join(
            bytes.fromhex(proof[name])
            for name in (
                "proof_a_compressed",
                "proof_b_compressed",
                "proof_c_compressed",
                "identity_hash",
                "nullifier_hash",
                "attestation_hash",
                "ciphertext_hash",
                "payload_sha256",
                "payload_commitment",
            )
        )
        if len(cls.bundle) != 320:
            raise AssertionError(f"proof bundle is {len(cls.bundle)} bytes, expected 320")

    @staticmethod
    def frame(bundle: bytes, compressed: bool = True) -> bytes:
        proof = LLDACEncoder().encode(bundle) if compressed else bundle
        if len(proof) >= len(bundle):
            proof = bundle
            compressed = False
        header = struct.pack("BBB", 2, 1, int(compressed))
        coords = struct.pack("BBBBBB", 42, 7, 15, 128, 200, 15)
        tag = bytes(8)
        length = struct.pack(">H", len(proof) - 1)
        return header + coords + tag + length + proof + GatewayRFBindingTests.PAYLOAD

    def test_valid_complete_bundle_verifies(self) -> None:
        verifier = ZKVerifier()
        parsed = verifier.parse_frame(self.frame(self.bundle))
        if parsed is None:
            self.fail("complete proof bundle did not parse")
        self.assertEqual(len(parsed["payload_sha256"]), 32)
        self.assertEqual(len(parsed["payload_commitment"]), 32)
        self.assertTrue(verifier.verify_proof(parsed))

    def test_tampered_payload_sha256_fails(self) -> None:
        verifier = ZKVerifier()
        tampered = bytearray(self.bundle)
        tampered[256] ^= 1
        parsed = verifier.parse_frame(self.frame(bytes(tampered)))
        if parsed is None:
            self.fail("tampered proof bundle did not parse")
        self.assertFalse(verifier.verify_proof(parsed))

    def test_tampered_payload_commitment_fails(self) -> None:
        verifier = ZKVerifier()
        tampered = bytearray(self.bundle)
        tampered[288] ^= 1
        parsed = verifier.parse_frame(self.frame(bytes(tampered)))
        if parsed is None:
            self.fail("tampered proof bundle did not parse")
        self.assertFalse(verifier.verify_proof(parsed))

    def test_received_payload_tamper_fails_even_with_untouched_proof(self) -> None:
        verifier = ZKVerifier()
        parsed = verifier.parse_frame(self.frame(self.bundle))
        if parsed is None:
            self.fail("complete proof bundle did not parse")
        parsed["payload"] = b"attacker-controlled replacement"
        self.assertFalse(verifier.verify_proof(parsed))

    def test_native_deposit_commitment_parity(self) -> None:
        derived = ZKVerifier().derive_deposit_commitment(bytes.fromhex(self.proof["identity_hash"]), 150000)
        self.assertEqual(derived.hex(), self.proof["deposit_commitment"])

    def test_legacy_256_byte_bundle_fails_closed(self) -> None:
        verifier = ZKVerifier()
        frame = self.frame(self.bundle[:256], compressed=False)
        self.assertIsNone(verifier.parse_frame(frame))


if __name__ == "__main__":
    unittest.main(verbosity=2)
