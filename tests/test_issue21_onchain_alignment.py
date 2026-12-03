#!/usr/bin/env python3
"""Regression tests for issue #21: 10-input identity-bound on-chain alignment."""
from __future__ import annotations

import importlib.util
import re
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


def load_verify_module():
    spec = importlib.util.spec_from_file_location(
        "verify_onchain_vk", ROOT / "tests" / "verify_onchain_vk.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Issue21OnchainAlignmentTests(unittest.TestCase):
    def test_expected_vk_uses_reproducible_setup(self):
        module = load_verify_module()
        captured = {}

        def fake_run(cmd, **kwargs):
            captured["cmd"] = cmd
            captured["env"] = kwargs.get("env", {})
            return subprocess.CompletedProcess(cmd, 0, stdout="vk_alpha: aa\n", stderr="")

        with patch.object(module, "release_prover", return_value="/bin/true"), patch.object(
            module.subprocess, "run", side_effect=fake_run
        ):
            module.expected_vk(str(ROOT))

        self.assertEqual(captured["env"].get("ZK_LORAWAN_REPRODUCIBLE_SETUP"), "1")

    def test_onchain_verifier_accepts_ten_inputs_and_11_ic_points(self):
        source = (ROOT / "programs" / "zk_lorawan" / "src" / "lib.rs").read_text()
        self.assertIn("public_inputs: &[[u8; 32]; 10]", source)
        self.assertRegex(source, r"let vk_ic: \[\[u8; 64\]; 11\]")
        self.assertIn("for i in 0..10", source)
        self.assertIn("require!(data.len() == 384, ZKLoRaError::InvalidChunkDataLength);", source)

    def test_native_circuit_exposes_exactly_ten_public_inputs(self):
        source = (ROOT / "groth16" / "src" / "circuit.rs").read_text()
        self.assertIn("// Public inputs (10):", source)
        self.assertEqual(len(re.findall(r"cs\.new_input_variable", source)), 10)
        for field in (
            "identity_hash",
            "nullifier_hash",
            "attestation_hash",
            "ciphertext_hash",
            "gateway_part1",
            "gateway_part2",
            "deposit_commitment",
            "firmware_hash_public",
            "payload_commitment",
            "payload_sha256_public",
        ):
            self.assertIn(f"pub {field}: Option<F>", source)


if __name__ == "__main__":
    unittest.main()
