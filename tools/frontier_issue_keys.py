#!/usr/bin/env python3
"""Fail-closed per-issue Groth16 setups for Dan's Frontier-1000 experiment.

Every setup is generated privately with mode 0700/0600. Even issue keys are then
copied to the explicit public evidence root; odd issue keys are never copied.
No setup entropy or private identity key is handled or persisted by this module.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
DEFAULT_PROVER = REPO / "target" / "release" / "zk_lorawan_prove"
DEFAULT_PRIVATE_ROOT = Path.home() / ".config" / "zk-lorawan" / "frontier-1000"
DEFAULT_PUBLIC_ROOT = REPO / "evidence" / "frontier_drill_20261121" / "issue_keys"
ISSUE_RE = re.compile(r"FRONTIER-GH-(\d{4})")
KEY_NAMES = ("proving_key.bin", "verifying_key.bin")


def parse_issue_id(issue_id: str) -> int:
    match = ISSUE_RE.fullmatch(issue_id)
    if match is None:
        raise ValueError("issue_id must have canonical FRONTIER-GH-NNNN form")
    number = int(match.group(1))
    if not 1 <= number <= 1000:
        raise ValueError("Frontier issue number must be in 1..1000")
    return number


def publication_policy(issue_id: str) -> str:
    return "public" if parse_issue_id(issue_id) % 2 == 0 else "withheld"


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json_private(path: Path, value: dict[str, Any]) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, indent=2)
        handle.write("\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def _read_setup_directory(directory: Path, issue_id: str) -> dict[str, Any]:
    files = [directory / name for name in ("proving_key.bin", "verifying_key.bin", "setup_manifest.json")]
    if not all(path.is_file() for path in files):
        raise RuntimeError(f"incomplete setup for {issue_id}: {directory}")
    manifest = json.loads(files[2].read_text())
    if manifest.get("issue_id") != issue_id:
        raise RuntimeError("setup issue ID mismatch")
    if manifest.get("publication") != publication_policy(issue_id):
        raise RuntimeError("setup publication policy mismatch")
    for name, field in (("proving_key.bin", "proving_key_sha256"), ("verifying_key.bin", "verifying_key_sha256")):
        if _sha256(directory / name) != manifest.get(field):
            raise RuntimeError(f"{name} hash mismatch")
    return manifest


def ensure_issue_keys(
    issue_id: str,
    private_root: str | Path = DEFAULT_PRIVATE_ROOT,
    public_root: str | Path = DEFAULT_PUBLIC_ROOT,
    *,
    prover_binary: str | Path = DEFAULT_PROVER,
) -> dict[str, Any]:
    """Create or load one issue's setup and apply Dan's even/odd publication rule."""
    issue_number = parse_issue_id(issue_id)
    publication = publication_policy(issue_id)
    private_dir = Path(private_root) / issue_id
    public_dir = Path(public_root) / issue_id
    private_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(private_dir, 0o700)
    key_paths = [private_dir / name for name in KEY_NAMES]
    private_manifest_path = private_dir / "setup_manifest.json"
    private_complete = all(path.is_file() for path in key_paths)
    private_evidence = any(path.exists() for path in [*key_paths, private_manifest_path])
    if private_evidence and not private_complete and not public_dir.exists():
        raise RuntimeError(f"incomplete setup for {issue_id}; refusing to mix key generations")
    if private_complete:
        # Private-only odd setups need the same immutable hash validation as
        # published setups. Never bless corruption by replacing the manifest.
        _read_setup_directory(private_dir, issue_id)

    if public_dir.exists():
        if publication == "withheld":
            raise RuntimeError("withheld issue unexpectedly has public key directory")
        public_manifest = _read_setup_directory(public_dir, issue_id)
        if private_complete:
            private_manifest = _read_setup_directory(private_dir, issue_id)
            for field in ("proving_key_sha256", "verifying_key_sha256"):
                if private_manifest[field] != public_manifest[field]:
                    raise RuntimeError("private and published issue setups differ")
        else:
            # A surviving manifest must describe the same published generation.
            if private_manifest_path.exists():
                saved = json.loads(private_manifest_path.read_text(encoding="utf-8"))
                if saved.get("issue_id") != issue_id or any(
                    saved.get(field) != public_manifest[field]
                    for field in ("proving_key_sha256", "verifying_key_sha256")
                ):
                    raise RuntimeError("incomplete private setup does not match published generation")
            # Public even setups are recoverable; never replace an issued key.
            for name in KEY_NAMES:
                shutil.copy2(public_dir / name, private_dir / name)
                os.chmod(private_dir / name, 0o600)
            _write_json_private(private_manifest_path, public_manifest)

    if not all(path.is_file() for path in key_paths):
        environment = os.environ.copy()
        # Frontier setups must be unique even in shells previously used for
        # deterministic CI fixtures. Reproducible setups are forbidden here.
        environment.pop("ZK_LORAWAN_REPRODUCIBLE_SETUP", None)
        environment["ZK_LORAWAN_KEY_DIR"] = str(private_dir.resolve())
        result = subprocess.run(
            [str(prover_binary), "setup"], cwd=REPO, env=environment,
            stdin=subprocess.DEVNULL, capture_output=True, text=True,
            check=False, timeout=600,
        )
        if result.returncode != 0 or not all(path.is_file() for path in key_paths):
            raise RuntimeError(f"real Groth16 setup failed for {issue_id}")
    for path in key_paths:
        os.chmod(path, 0o600)

    manifest: dict[str, Any] = {
        "experiment": "frontier-1000-per-issue-groth16-v1",
        "issue_id": issue_id,
        "issue_number": issue_number,
        "publication": publication,
        "circuit": "ZKLoRaWANCircuitV10PayloadBound",
        "curve": "BN254",
        "proving_key_sha256": _sha256(key_paths[0]),
        "verifying_key_sha256": _sha256(key_paths[1]),
        "private_file_mode": "0600",
        "created_or_verified_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    _write_json_private(private_dir / "setup_manifest.json", manifest)

    if publication == "public":
        public_dir.mkdir(parents=True, exist_ok=True)
        for source in key_paths:
            temporary = public_dir / (source.name + ".tmp")
            shutil.copyfile(source, temporary)
            os.chmod(temporary, 0o644)
            os.replace(temporary, public_dir / source.name)
        public_manifest = public_dir / "setup_manifest.json"
        temporary = public_dir / "setup_manifest.json.tmp"
        temporary.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        os.chmod(temporary, 0o644)
        os.replace(temporary, public_manifest)
    elif public_dir.exists():
        raise RuntimeError(f"withheld key publication directory unexpectedly exists for {issue_id}")
    return manifest


def existing_issue_key_dir(
    issue_id: str,
    private_root: str | Path = DEFAULT_PRIVATE_ROOT,
    public_root: str | Path = DEFAULT_PUBLIC_ROOT,
) -> tuple[Path, dict[str, Any]]:
    """Load an existing setup without ever generating a different receiver key."""
    parse_issue_id(issue_id)
    for candidate in (Path(private_root) / issue_id, Path(public_root) / issue_id):
        paths = [candidate / name for name in KEY_NAMES]
        if not any(path.exists() for path in paths):
            continue
        if not all(path.is_file() for path in paths):
            raise RuntimeError(f"incomplete receiver setup for {issue_id}")
        manifest_path = candidate / "setup_manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("issue_id") != issue_id:
            raise RuntimeError("receiver setup issue mismatch")
        if manifest.get("proving_key_sha256") != _sha256(paths[0]):
            raise RuntimeError("receiver proving key hash mismatch")
        if manifest.get("verifying_key_sha256") != _sha256(paths[1]):
            raise RuntimeError("receiver verifying key hash mismatch")
        return candidate, manifest
    raise FileNotFoundError(f"no existing receiver setup for {issue_id}")


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue_ids", nargs="+")
    parser.add_argument("--private-root", type=Path, default=DEFAULT_PRIVATE_ROOT)
    parser.add_argument("--public-root", type=Path, default=DEFAULT_PUBLIC_ROOT)
    parser.add_argument("--prover-binary", type=Path, default=DEFAULT_PROVER)
    args = parser.parse_args()
    for issue_id in args.issue_ids:
        manifest = ensure_issue_keys(
            issue_id, args.private_root, args.public_root,
            prover_binary=args.prover_binary,
        )
        print(json.dumps(manifest, sort_keys=True))


if __name__ == "__main__":
    main()
