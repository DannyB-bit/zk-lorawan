#!/usr/bin/env python3
"""Regenerate the Solana development VK from the reproducible native setup."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / "programs/zk_lorawan/src/lib.rs"
LINE = re.compile(r"^(vk_(?:alpha|beta|gamma|delta)|vk_ic\[(\d+)\]):\s*([0-9a-f]+)$")


def rust_array(name: str, size: int, value: str, indent: str = "    ") -> str:
    raw = bytes.fromhex(value)
    if len(raw) != size:
        raise ValueError(f"{name}: got {len(raw)} bytes, expected {size}")
    rows = []
    for offset in range(0, len(raw), 12):
        chunk = ", ".join(f"0x{byte:02x}" for byte in raw[offset:offset + 12])
        rows.append(f"{indent}    {chunk},")
    return f"{indent}let {name}: [u8; {size}] = [\n" + "\n".join(rows) + f"\n{indent}];"


def main() -> None:
    env = os.environ.copy()
    env["ZK_LORAWAN_REPRODUCIBLE_SETUP"] = "1"
    binary_name = "zk_lorawan_prove.exe" if os.name == "nt" else "zk_lorawan_prove"
    binary = ROOT / "target" / "release" / binary_name
    if not binary.is_file():
        subprocess.run(
            ["cargo", "build", "--release", "-p", "zk-lorawan-groth16"],
            cwd=ROOT, check=True, timeout=600,
        )
    result = subprocess.run(
        [str(binary), "print-vk"],
        cwd=ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
        timeout=120,
    )
    points = {}
    for line in result.stdout.splitlines():
        match = LINE.fullmatch(line.strip())
        if match:
            points[match.group(1)] = match.group(3)
    expected = ["vk_alpha", "vk_beta", "vk_gamma", "vk_delta"] + [f"vk_ic[{i}]" for i in range(11)]
    if sorted(points) != sorted(expected):
        raise RuntimeError(f"unexpected VK points: {sorted(points)}")

    source = PROGRAM.read_text()
    for name, size in (("vk_alpha", 64), ("vk_beta", 128), ("vk_gamma", 128), ("vk_delta", 128)):
        replacement = rust_array(name, size, points[name])
        source, count = re.subn(
            rf"    let {name}: \[u8; {size}\] = \[.*?\n    \];",
            lambda _match, value=replacement: value,
            source,
            count=1,
            flags=re.S,
        )
        if count != 1:
            raise RuntimeError(f"could not replace {name}")

    ic_arrays = []
    for index in range(11):
        array = rust_array("ignored", 64, points[f"vk_ic[{index}]"], "        ")
        array = array.replace("let ignored: [u8; 64] = ", "", 1)
        array = array[:array.rfind("];")] + "],"
        ic_arrays.append(f"        // vk_ic[{index}]\n" + array)
    ic_block = "    // IC points for 10 public inputs (reproducible development setup)\n    let vk_ic: [[u8; 64]; 11] = [\n" + "\n".join(ic_arrays) + "\n    ];"
    source, count = re.subn(
        r"    // IC points.*?\n    let vk_ic: \[\[u8; 64\]; \d+\] = \[.*?\n    \];",
        lambda _match: ic_block,
        source,
        count=1,
        flags=re.S,
    )
    if count != 1:
        raise RuntimeError("could not replace vk_ic")
    PROGRAM.write_text(source)
    print("Updated programs/zk_lorawan/src/lib.rs with 4 VK points and 11 IC points")


if __name__ == "__main__":
    main()
