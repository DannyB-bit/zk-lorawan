#!/usr/bin/env python3
"""Gateway instruction arguments must match the Rust Anchor ABI exactly."""
import logging
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from gateway.gateway import Chirp, GatewayConfig, SolanaSubmitter, ZKVerifier, load_idl_or_fallback  # noqa: E402
from solders.keypair import Keypair  # noqa: E402
from solders.pubkey import Pubkey  # noqa: E402

EXPECTED = [
    "proof_a", "proof_b", "proof_c", "nullifier", "attestation", "identity",
    "ciphertext", "deposit", "firmware", "payload_commitment", "payload_sha",
    "timestamp", "merkle_proof", "leaf_index",
]


class Builder:
    def __init__(self, calls, name, args):
        self.calls, self.name, self.args = calls, name, args
        self.accounts_map = None

    def accounts(self, accounts):
        self.accounts_map = accounts
        return self

    def signers(self, signers):
        return self

    def remaining_accounts(self, accounts):
        return self

    async def rpc(self):
        self.calls.append((self.name, self.args, self.accounts_map))
        return "real-builder-signature"


class Methods:
    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        def method(*args):
            return Builder(self.calls, name, args)
        return method


class AccountNamespace:
    def __init__(self):
        self.account = self
        self.methods = Methods()

    def __getitem__(self, _name):
        return self

    async def fetch(self, _pda):
        return type("Registry", (), {"next_batch_id": 0})()


class GatewaySubmissionABITests(unittest.IsolatedAsyncioTestCase):
    def submitter(self, mode="single"):
        submitter = SolanaSubmitter.__new__(SolanaSubmitter)
        submitter.config = GatewayConfig(mode=mode, keypair_path="unused")
        submitter.logger = logging.getLogger("abi-test")
        submitter.keypair = Keypair()
        submitter.program_id = Pubkey.from_string(submitter.config.program_id)
        submitter.verifier = ZKVerifier()
        submitter.program = AccountNamespace()
        return submitter

    def chirp(self):
        return Chirp(
            raw_bytes=b"rf", nullifier_hash=bytes([1]) * 32,
            attestation_hash=bytes([2]) * 32, zk_vde_proof_hash=bytes([3]) * 32,
            ciphertext_hash=bytes([4]) * 32, payload_hash=bytes([9]) * 32,
            payload_commitment=bytes([5]) * 32, payload_sha256=bytes([6]) * 32,
            proof_a=bytes(64), proof_b=bytes(128), proof_c=bytes(64), timestamp=123,
        )

    def test_fallback_idl_has_exact_rust_argument_layout(self):
        with patch("gateway.gateway.os.path.exists", return_value=False):
            idl = load_idl_or_fallback()
        for instruction_name in ("verifySingle", "addChirp"):
            instruction = next(i for i in idl.instructions if i.name == instruction_name)
            self.assertEqual(len(instruction.args), 14)
            self.assertNotIn("gatewayAddress", [a.name for a in instruction.args])
            self.assertNotIn("depositValue", [a.name for a in instruction.args])
            self.assertEqual(instruction.args[7].name, "depositCommitment")

    async def test_single_uses_deposit_commitment_and_no_gateway_or_fee_args(self):
        submitter = self.submitter()
        deposit = bytes([7]) * 32
        with patch("gateway.gateway.ZKVerifier.derive_deposit_commitment", return_value=deposit):
            await submitter.submit_single(self.chirp())
        name, args, _ = submitter.program.methods.calls[0]
        self.assertEqual(name, "verifySingle")
        self.assertEqual(len(args), len(EXPECTED))
        self.assertEqual(args[6], list(bytes([4]) * 32))
        self.assertEqual(args[7], list(deposit))
        self.assertNotIn(list(bytes(submitter.keypair.pubkey())), args)
        self.assertNotIn(submitter.config.fee_total, args)

    async def test_batch_preserves_ciphertext_hash_and_deposit_commitment(self):
        from gateway.gateway import Batch
        submitter = self.submitter("batch")
        deposit = bytes([7]) * 32
        batch = Batch(chirps=[self.chirp()])
        with patch("gateway.gateway.ZKVerifier.derive_deposit_commitment", return_value=deposit):
            await submitter.submit_batch(batch)
        name, args, _ = next(c for c in submitter.program.methods.calls if c[0] == "addChirp")
        self.assertEqual(len(args), len(EXPECTED))
        self.assertEqual(args[6], list(bytes([4]) * 32))
        self.assertEqual(args[7], list(deposit))
        self.assertNotEqual(args[6], list(bytes([9]) * 32))


if __name__ == "__main__":
    unittest.main(verbosity=2)
