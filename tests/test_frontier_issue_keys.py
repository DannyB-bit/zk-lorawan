"""Issue-specific Groth16 setup policy and real cross-key rejection tests."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import stat
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


keys = load_module("frontier_issue_keys", REPO / "tools" / "frontier_issue_keys.py")
proof = load_module("zk_drill_proof", REPO / "tools" / "zk_drill_proof.py")
frontier_loop = load_module(
    "frontier_loop_for_issue_keys",
    REPO / "evidence" / "frontier_drill_20261121" / "frontier_loop.py",
)


def test_even_public_odd_withheld_policy() -> None:
    assert keys.parse_issue_id("FRONTIER-GH-0060") == 60
    assert keys.publication_policy("FRONTIER-GH-0060") == "public"
    assert keys.publication_policy("FRONTIER-GH-0061") == "withheld"
    with pytest.raises(ValueError):
        keys.parse_issue_id("60")
    with pytest.raises(ValueError):
        keys.parse_issue_id("FRONTIER-GH-0000")


def test_loop_import_is_portable_without_alpha_secret_or_bus_token(tmp_path: Path) -> None:
    import os
    import subprocess
    env = os.environ.copy()
    env.pop("FLEET_FAST_TOKEN", None)
    env["HOME"] = str(tmp_path)
    code = (
        "import importlib.util,pathlib;"
        f"p=pathlib.Path({str(REPO / 'evidence/frontier_drill_20261121/frontier_loop.py')!r});"
        "s=importlib.util.spec_from_file_location('portable_loop',p);"
        "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);print('IMPORT_OK')"
    )
    result = subprocess.run(["python3", "-c", code], env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "IMPORT_OK" in result.stdout


def test_real_issue_key_round_trip_and_shared_key_rejection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ZK_LORAWAN_REPRODUCIBLE_SETUP", "1")
    private_root = tmp_path / "private"
    public_root = tmp_path / "public"
    issue_id = "FRONTIER-GH-0060"
    manifest = keys.ensure_issue_keys(issue_id, private_root, public_root)
    key_dir = private_root / issue_id
    public_dir = public_root / issue_id

    assert manifest["issue_id"] == issue_id
    assert manifest["publication"] == "public"
    assert stat.S_IMODE(key_dir.stat().st_mode) == 0o700
    for name in ("proving_key.bin", "verifying_key.bin"):
        assert stat.S_IMODE((key_dir / name).stat().st_mode) == 0o600
        assert (public_dir / name).read_bytes() == (key_dir / name).read_bytes()
    assert manifest["verifying_key_sha256"] != hashlib.sha256(
        (REPO / "keys" / "verifying_key.bin").read_bytes()
    ).hexdigest()

    identity = tmp_path / "identity.json"
    identity.write_text(json.dumps(list(range(64))), encoding="utf-8")
    payload = tmp_path / "transport.lucx"
    payload.write_bytes(bytes(range(245)))
    packet = tmp_path / "proof.zkdp"
    metadata = tmp_path / "proof.json"
    generated = proof.generate_proof_packet(
        payload, 60, packet, metadata, private_key_file=identity, key_dir=key_dir,
        gateway_address=frontier_loop.ALPHA_PUB,
    )
    assert generated["verifying_key_sha256"] == manifest["verifying_key_sha256"]
    assert proof.verify_proof_packet(
        packet, payload, key_dir=key_dir, gateway_address=frontier_loop.ALPHA_PUB
    ) is True
    assert proof.verify_proof_packet(
        packet, payload, key_dir=REPO / "keys", gateway_address=frontier_loop.ALPHA_PUB
    ) is False
    firmware_sha = frontier_loop.validate_peer_proof_metadata(
        generated, payload, 60, manifest["verifying_key_sha256"],
        expected_issue_id=issue_id,
    )
    assert firmware_sha == generated["firmware_sha256"]
    assert frontier_loop.verify_declared_proof_packet(
        packet, payload, generated, 60, manifest["verifying_key_sha256"],
        key_dir=key_dir, expected_issue_id=issue_id,
    ) is True
    with pytest.raises(ValueError):
        frontier_loop.validate_peer_proof_metadata(
            generated, payload, 60, manifest["verifying_key_sha256"],
            expected_issue_id="FRONTIER-GH-0061",
        )
    withheld = keys.ensure_issue_keys("FRONTIER-GH-0061", private_root, public_root)
    assert withheld["verifying_key_sha256"] != manifest["verifying_key_sha256"]
    assert withheld["proving_key_sha256"] != manifest["proving_key_sha256"]
    assert not (public_root / "FRONTIER-GH-0061").exists()


def test_even_public_setup_is_recovered_not_regenerated(tmp_path: Path) -> None:
    private_root = tmp_path / "private"
    public_root = tmp_path / "public"
    first = keys.ensure_issue_keys("FRONTIER-GH-0060", private_root, public_root)
    public_vk = (public_root / "FRONTIER-GH-0060" / "verifying_key.bin").read_bytes()
    import shutil
    shutil.rmtree(private_root / "FRONTIER-GH-0060")
    recovered = keys.ensure_issue_keys("FRONTIER-GH-0060", private_root, public_root)
    assert recovered["verifying_key_sha256"] == first["verifying_key_sha256"]
    assert recovered["proving_key_sha256"] == first["proving_key_sha256"]
    assert (private_root / "FRONTIER-GH-0060" / "verifying_key.bin").read_bytes() == public_vk
    assert stat.S_IMODE((private_root / "FRONTIER-GH-0060").stat().st_mode) == 0o700
    for name in ["proving_key.bin", "verifying_key.bin"]:
        (private_root / "FRONTIER-GH-0060" / name).unlink()
    recovered = keys.ensure_issue_keys("FRONTIER-GH-0060", private_root, public_root)
    assert recovered["verifying_key_sha256"] == first["verifying_key_sha256"]


def test_manifest_only_private_setup_fails_closed(tmp_path: Path) -> None:
    private_root = tmp_path / "private"
    public_root = tmp_path / "public"
    keys.ensure_issue_keys("FRONTIER-GH-0061", private_root, public_root)
    private = private_root / "FRONTIER-GH-0061"
    for name in ["proving_key.bin", "verifying_key.bin"]:
        (private / name).unlink()
    manifest_before = (private / "setup_manifest.json").read_bytes()
    with pytest.raises(RuntimeError, match="incomplete setup"):
        keys.ensure_issue_keys("FRONTIER-GH-0061", private_root, public_root)
    result = subprocess.run(
        [str(keys.DEFAULT_PROVER), "setup"], cwd=REPO,
        env={**__import__("os").environ, "ZK_LORAWAN_KEY_DIR": str(private), "ZK_LORAWAN_REPRODUCIBLE_SETUP": "0"},
        capture_output=True, timeout=30,
    )
    assert result.returncode != 0
    assert (private / "setup_manifest.json").read_bytes() == manifest_before
    assert not (private / "proving_key.bin").exists()
    assert not (private / "verifying_key.bin").exists()


def test_corrupt_private_setup_fails_closed_without_regeneration(tmp_path: Path) -> None:
    private_root = tmp_path / "private"
    public_root = tmp_path / "public"
    keys.ensure_issue_keys("FRONTIER-GH-0061", private_root, public_root)
    private = private_root / "FRONTIER-GH-0061"
    manifest_before = (private / "setup_manifest.json").read_bytes()
    proving_before = (private / "proving_key.bin").read_bytes()
    verifying = private / "verifying_key.bin"
    corrupted = verifying.read_bytes()[:8]
    verifying.write_bytes(corrupted)
    with pytest.raises(RuntimeError, match="hash mismatch"):
        keys.ensure_issue_keys("FRONTIER-GH-0061", private_root, public_root)
    assert (private / "setup_manifest.json").read_bytes() == manifest_before
    result = subprocess.run(
        [str(keys.DEFAULT_PROVER), "setup"], cwd=REPO,
        env={**__import__("os").environ, "ZK_LORAWAN_KEY_DIR": str(private), "ZK_LORAWAN_REPRODUCIBLE_SETUP": "0"},
        capture_output=True, timeout=30,
    )
    assert result.returncode != 0
    assert verifying.read_bytes() == bytes(corrupted)
    assert (private / "proving_key.bin").read_bytes() == proving_before


def test_odd_setup_never_creates_public_key_files(tmp_path: Path) -> None:
    private_root = tmp_path / "private"
    public_root = tmp_path / "public"
    issue_id = "FRONTIER-GH-0061"
    manifest = keys.ensure_issue_keys(issue_id, private_root, public_root)
    assert manifest["publication"] == "withheld"
    assert (private_root / issue_id / "proving_key.bin").is_file()
    assert (private_root / issue_id / "verifying_key.bin").is_file()
    assert not (public_root / issue_id).exists()
