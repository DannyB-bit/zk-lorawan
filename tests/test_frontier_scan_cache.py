"""Bounded Frontier declaration binding and successful-proof reuse."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "frontier_loop_scan_cache",
    ROOT / "evidence/frontier_drill_20261121/frontier_loop.py",
)
assert SPEC is not None and SPEC.loader is not None
LOOP = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(LOOP)


def declaration(issue_id: str, transport: str, proof: str) -> dict[str, object]:
    return {
        "issue_id": issue_id,
        "transport_sha256": transport,
        "zk_proof_sha256": proof,
        "firmware_sha256": "11" * 32,
        "verifying_key_sha256": "22" * 32,
    }


def payload(transport: str) -> dict[str, Any]:
    return {
        "kind": "data",
        "transport_sha256": transport,
        "transport_bytes": b"exact transport",
        "bytes": b"{}",
        "frames": [],
    }


def test_declared_proof_is_verified_once_and_reused(tmp_path, monkeypatch) -> None:
    transport = "a1" * 32
    proof_digest = "b2" * 32
    dec = declaration("FRONTIER-GH-0101", transport, proof_digest)
    proof = {"sha256": proof_digest, "bytes": bytes(128), "frames": []}
    native_calls: list[tuple[str, Path, Path]] = []
    monkeypatch.setattr(LOOP, "VERIFY", tmp_path)
    monkeypatch.setattr(
        LOOP,
        "existing_issue_key_dir",
        lambda issue_id: (tmp_path, {"verifying_key_sha256": "22" * 32}),
    )

    def verify(proof_path, transport_path, metadata, issue_number, vk, **kwargs):
        native_calls.append((metadata["issue_id"], proof_path, transport_path))
        return True

    monkeypatch.setattr(LOOP, "verify_declared_proof_packet", verify)
    if hasattr(LOOP, "_VALID_DECLARED_PROOFS"):
        LOOP._VALID_DECLARED_PROOFS.clear()

    first, same_transport = payload(transport), payload(transport)
    # Duplicate declarations must not multiply native verification.
    LOOP.bind_declared_proofs(
        tmp_path, [first, same_transport], [proof], [dec, dict(dec)]
    )
    assert [call[0] for call in native_calls] == ["FRONTIER-GH-0101"]
    assert first["zk_bindings"]["FRONTIER-GH-0101"]["zk_proof_sha256"] == proof_digest
    assert same_transport["zk_bindings"]["FRONTIER-GH-0101"][
        "zk_proof_sha256"
    ] == proof_digest

    # A later polling cycle reuses the successful exact binding.
    later = payload(transport)
    LOOP.bind_declared_proofs(tmp_path, [later], [proof], [dec])
    assert len(native_calls) == 1
    assert later["zk_bindings"]["FRONTIER-GH-0101"][
        "zk_proof_sha256"
    ] == proof_digest


def test_cache_never_crosses_issue_or_verifying_key(tmp_path, monkeypatch) -> None:
    transport = "e5" * 32
    proof_digest = "f6" * 32
    first = declaration("FRONTIER-GH-0301", transport, proof_digest)
    second = declaration("FRONTIER-GH-0302", transport, proof_digest)
    second["verifying_key_sha256"] = "33" * 32
    proof = {"sha256": proof_digest, "bytes": bytes(128), "frames": []}
    native_calls: list[str] = []
    monkeypatch.setattr(LOOP, "VERIFY", tmp_path)
    monkeypatch.setattr(
        LOOP,
        "existing_issue_key_dir",
        lambda issue_id: (
            tmp_path,
            {"verifying_key_sha256": (
                "22" * 32 if issue_id.endswith("0301") else "33" * 32
            )},
        ),
    )

    def verify(proof_path, transport_path, metadata, issue_number, vk, **kwargs):
        native_calls.append(metadata["issue_id"])
        return metadata["issue_id"].endswith("0301")

    monkeypatch.setattr(LOOP, "verify_declared_proof_packet", verify)
    LOOP._VALID_DECLARED_PROOFS.clear()
    candidate = payload(transport)
    LOOP.bind_declared_proofs(tmp_path, [candidate], [proof], [first, second])
    assert native_calls == ["FRONTIER-GH-0301", "FRONTIER-GH-0302"]
    assert set(candidate["zk_bindings"]) == {"FRONTIER-GH-0301"}


def test_invalid_declared_proof_is_never_cached(tmp_path, monkeypatch) -> None:
    transport = "c3" * 32
    proof_digest = "d4" * 32
    dec = declaration("FRONTIER-GH-0201", transport, proof_digest)
    proof = {"sha256": proof_digest, "bytes": bytes(128), "frames": []}
    native_calls: list[str] = []
    monkeypatch.setattr(LOOP, "VERIFY", tmp_path)
    monkeypatch.setattr(
        LOOP,
        "existing_issue_key_dir",
        lambda issue_id: (tmp_path, {"verifying_key_sha256": "22" * 32}),
    )

    def verify(proof_path, transport_path, metadata, issue_number, vk, **kwargs):
        native_calls.append(metadata["issue_id"])
        return False

    monkeypatch.setattr(LOOP, "verify_declared_proof_packet", verify)
    if hasattr(LOOP, "_VALID_DECLARED_PROOFS"):
        LOOP._VALID_DECLARED_PROOFS.clear()
    for _ in range(2):
        candidate = payload(transport)
        LOOP.bind_declared_proofs(tmp_path, [candidate], [proof], [dec])
        assert candidate["zk_bindings"] == {}
    assert native_calls == ["FRONTIER-GH-0201", "FRONTIER-GH-0201"]
