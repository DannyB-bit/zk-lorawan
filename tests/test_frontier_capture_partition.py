import hashlib
import importlib.util
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, NoEncryption, PrivateFormat, PublicFormat

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "tools"))


def load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "tools" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_same_chunk_count_messages_partition_and_preserve_zeroes(tmp_path: Path) -> None:
    tx = load("chirp_raw_tx")
    capture = load("verify_frontier_rf_capture")
    identity = X25519PrivateKey.generate()
    recipient = identity.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex()
    secret = identity.private_bytes(Encoding.Raw, PrivateFormat.Raw, NoEncryption()).hex()

    payloads = [
        b"LUCX" + bytes((i % 251 for i in range(320))) + b"\x00\x00",
        b"ZKDP" + bytes(((i * 7) % 251 for i in range(320))) + b"\x00\x00",
    ]
    assert [len(p) for p in payloads] == [326, 326]
    manifests = []
    log_lines = []
    interleaved = []
    for label, payload in enumerate(payloads):
        chunks = [payload[:180], payload[180:]]
        frames = []
        for idx, chunk in enumerate(chunks):
            plaintext = (b"\x02" + bytes([2, idx]) + chunk).ljust(183, b"\x00")
            frame = tx.seal_frame(plaintext, recipient, 2)
            frames.append(frame)
            interleaved.append((idx, label, frame))
        manifests.append({
            "total_chunks": 2,
            "frames": [
                {"idx": idx, "frame_sha256": hashlib.sha256(frame).hexdigest(), "chunk_bytes": len(chunks[idx])}
                for idx, frame in enumerate(frames)
            ],
        })
    # Deliberately interleave the two same-total streams.
    ordered = [interleaved[0], interleaved[2], interleaved[1], interleaved[3]]
    for n, (idx, label, frame) in enumerate(ordered, 1):
        log_lines.append(
            "----- LoRa packet -----\n"
            f"packet: {n}\nstatus:   0x10\nsnr_avg: 7.0\n"
            f"rssi_sig: -10.0\ndatr: 9\ncrc:\n{frame.hex()}\nReceived\n"
        )
    log = tmp_path / "capture.log"
    log.write_text("".join(log_lines))

    unique, groups = capture.parse_capture(
        log, secret,
        declared_frame_sets=[
            [entry["frame_sha256"] for entry in manifests[0]["frames"]],
            [entry["frame_sha256"] for entry in manifests[1]["frames"]],
        ])
    assert len(unique) == 4
    assert len(groups) == 2
    for manifest, payload in zip(manifests, payloads):
        matching = [group for group in groups if {f["frame_sha256"] for f in group["frames"]} == {f["frame_sha256"] for f in manifest["frames"]}]
        assert len(matching) == 1
        padded = matching[0]["payload"]
        assert padded[:len(payload)] == payload
        assert not any(padded[len(payload):])
