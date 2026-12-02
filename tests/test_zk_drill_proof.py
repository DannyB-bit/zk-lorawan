"""Real Groth16 drill-packet tests; no prover/verifier mocks."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.serialization import (
    Encoding, NoEncryption, PrivateFormat, PublicFormat,
)


REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))
from chirp_raw_tx import CHUNK_MAX, PLAINTEXT_LEN, seal_frame
from verify_frontier_rf_capture import parse_capture, sha256

MODULE_PATH = REPO / "tools" / "zk_drill_proof.py"
SPEC = importlib.util.spec_from_file_location("zk_drill_proof", MODULE_PATH)
zk_drill_proof = importlib.util.module_from_spec(SPEC)
assert SPEC.loader is not None
SPEC.loader.exec_module(zk_drill_proof)

LOOP_PATH = REPO / "evidence" / "frontier_drill_20261121" / "frontier_loop.py"
LOOP_SPEC = importlib.util.spec_from_file_location("frontier_loop", LOOP_PATH)
assert LOOP_SPEC is not None
frontier_loop = importlib.util.module_from_spec(LOOP_SPEC)
assert LOOP_SPEC.loader is not None
LOOP_SPEC.loader.exec_module(frontier_loop)


def test_packet_codec_is_exact_and_fail_closed() -> None:
    fields = {
        "proof_a_compressed": bytes(range(32)),
        "proof_b_compressed": bytes(range(64)),
        "proof_c_compressed": bytes(range(32, 64)),
        "identity_hash": bytes(range(32)),
        "nullifier_hash": bytes(reversed(range(32))),
        "attestation_hash": bytes([7]) * 32,
        "ciphertext_hash": bytes([8]) * 32,
        "payload_sha256": bytes([9]) * 32,
        "payload_commitment": bytes([10]) * 32,
    }

    packet = zk_drill_proof.pack_proof_packet(fields)
    assert len(packet) == 326
    assert packet[:4] == zk_drill_proof.MAGIC
    assert packet[4] == zk_drill_proof.VERSION
    assert zk_drill_proof.unpack_proof_packet(packet) == fields

    with pytest.raises(ValueError):
        zk_drill_proof.unpack_proof_packet(packet[:-1])
    with pytest.raises(ValueError):
        zk_drill_proof.unpack_proof_packet(b"BAD!" + packet[4:])
    with pytest.raises(ValueError):
        zk_drill_proof.unpack_proof_packet(packet[:4] + b"\xff" + packet[5:])


def test_frontier_loop_import_does_not_read_production_secrets() -> None:
    probe = r'''
import os
import runpy
from pathlib import Path
os.environ.pop("FLEET_FAST_TOKEN", None)
original = Path.read_text
secret = Path("/home/researcher-alpha/.config/solana/chirp245_alpha_sk.key")
def guarded(self, *args, **kwargs):
    if self == secret:
        raise AssertionError("production secret read during import")
    return original(self, *args, **kwargs)
Path.read_text = guarded
runpy.run_path(sys.argv[1], run_name="frontier_loop_import_probe")
print("IMPORT_SAFE_NO_SECRETS")
'''
    result = subprocess.run(
        [sys.executable, "-c", "import sys\n" + probe, str(LOOP_PATH)],
        capture_output=True, text=True, timeout=30,
        env={key: value for key, value in os.environ.items() if key != "FLEET_FAST_TOKEN"},
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "IMPORT_SAFE_NO_SECRETS" in result.stdout


def test_equal_chunk_count_solution_and_proof_streams_stay_separate(tmp_path: Path) -> None:
    identity = x25519.X25519PrivateKey.generate()
    secret_hex = identity.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()).hex()
    recipient = identity.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()

    def seal_stream(payload: bytes) -> list[bytes]:
        chunks = [payload[i:i + CHUNK_MAX] for i in range(0, len(payload), CHUNK_MAX)]
        assert len(chunks) == 2
        return [
            seal_frame(
                (bytes([2, len(chunks), index]) + chunk).ljust(PLAINTEXT_LEN, b"\x00"),
                recipient,
                len(chunks),
            )
            for index, chunk in enumerate(chunks)
        ]

    solution = b"LUCX1" + bytes(range(176))  # 181 bytes -> two chunks
    proof = b"ZKDP" + bytes(range(256)) + bytes(66)  # 326 bytes -> two chunks
    solution_frames = seal_stream(solution)
    proof_frames = seal_stream(proof)
    interleaved = [solution_frames[0], proof_frames[0], solution_frames[1], proof_frames[1]]
    rx_log = tmp_path / "equal-count-streams.log"
    rx_log.write_text("".join(
        "----- LoRa packet -----\nstatus:   0x10\ncrc: 0x0\n"
        + frame.hex() + "\nReceived\n"
        for frame in interleaved
    ))

    unique, groups = parse_capture(
        rx_log,
        secret_hex,
        declared_frame_sets=[
            [sha256(frame) for frame in solution_frames],
            [sha256(frame) for frame in proof_frames],
        ],
    )
    assert len(unique) == 4
    assert len(groups) == 2
    assert groups[0]["payload"][:len(solution)] == solution
    assert groups[1]["payload"][:len(proof)] == proof


def test_real_bound_proof_packet_round_trip_and_tamper_rejection(tmp_path: Path) -> None:
    payload = bytes(range(245))
    payload_file = tmp_path / "language_u_transport.bin"
    payload_file.write_bytes(payload)

    # Deliberately nonsecret test identity; production defaults read the real key file.
    identity_bytes = bytes(range(64))
    identity_file = tmp_path / "test_identity.key"
    identity_file.write_text(json.dumps(list(identity_bytes)), encoding="utf-8")
    packet_file = tmp_path / "drill.proofpacket"
    proof_file = tmp_path / "drill_proof.json"

    started = time.perf_counter()
    generated = zk_drill_proof.generate_proof_packet(
        payload_file,
        59,
        packet_file,
        proof_file,
        private_key_file=identity_file,
        gateway_address=frontier_loop.ALPHA_PUB,
    )
    generation_seconds = time.perf_counter() - started
    assert packet_file.stat().st_size == 326
    assert generated["issue_number"] == 59
    assert generated["payload_sha256"] == hashlib.sha256(payload).hexdigest()
    assert json.loads(proof_file.read_text(encoding="utf-8")) == generated
    assert identity_bytes.hex() not in proof_file.read_text(encoding="utf-8")
    assert hashlib.sha256(identity_bytes).hexdigest() not in proof_file.read_text(encoding="utf-8")

    expected_vk_sha = hashlib.sha256((REPO / "keys" / "verifying_key.bin").read_bytes()).hexdigest()
    firmware_sha256 = frontier_loop.validate_peer_proof_metadata(
        generated, payload_file, 59, expected_vk_sha,
    )
    assert firmware_sha256 == generated["firmware_sha256"]
    for field, bad_value in [
        ("verifying_key_sha256", "00" * 32),
        ("transport_sha256", "00" * 32),
        ("payload_sha256", "00" * 32),
        ("firmware_sha256", "not-a-sha"),
        ("issue_number", 60),
    ]:
        invalid = dict(generated)
        invalid[field] = bad_value
        with pytest.raises(ValueError):
            frontier_loop.validate_peer_proof_metadata(
                invalid, payload_file, 59, expected_vk_sha,
            )

    started = time.perf_counter()
    assert frontier_loop.verify_declared_proof_packet(
        packet_file, payload_file, generated, 59, expected_vk_sha,
    ) is True
    # The verifier hashes the actual committed VK, not just declaration strings.
    assert zk_drill_proof.verify_proof_packet(
        packet_file, payload_file,
        gateway_address=frontier_loop.ALPHA_PUB,
        firmware_sha256=generated["firmware_sha256"],
        expected_verifying_key_sha256="00" * 32,
    ) is False
    verification_seconds = time.perf_counter() - started
    print(
        f"real-proof generation={generation_seconds:.3f}s "
        f"verification={verification_seconds:.3f}s packet={packet_file.stat().st_size}B"
    )

    tampered_packet = bytearray(packet_file.read_bytes())
    tampered_packet[102] ^= 0x01
    tampered_packet_file = tmp_path / "tampered.proofpacket"
    tampered_packet_file.write_bytes(tampered_packet)
    assert zk_drill_proof.verify_proof_packet(tampered_packet_file, payload_file) is False

    tampered_payload_file = tmp_path / "tampered_transport.bin"
    tampered_payload_file.write_bytes(payload + b"x")
    assert zk_drill_proof.verify_proof_packet(packet_file, tampered_payload_file) is False
