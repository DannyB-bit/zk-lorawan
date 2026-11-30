# Frontier-1000 per-issue Groth16 key experiment

Operator rule (Dan, 2026-11-29): every GitHub problem receives a distinct Groth16
setup. Even-numbered issue proving/verifying keys are public; odd-numbered issue
proving/verifying keys are withheld from GitHub.

## Fail-closed storage

`tools/frontier_issue_keys.py` creates each setup beneath
`~/.config/zk-lorawan/frontier-1000/FRONTIER-GH-NNNN/` before any publication.
The issue directory is mode `0700`; both key files and its private manifest are
mode `0600`. It refuses to continue from an incomplete setup and refuses an odd
issue if a public key directory unexpectedly exists. No setup entropy or device
identity private key is accepted or persisted by this tool.

For even issues only, copies of `proving_key.bin`, `verifying_key.bin`, and
`setup_manifest.json` are published here. Odd key directories are additionally
blocked by the repository `.gitignore`.

## Proof selection

The prover accepts `ZK_LORAWAN_KEY_DIR`; `tools/zk_drill_proof.py` supplies that
directory through its `key_dir` argument. Proof metadata records the issue ID,
publication policy, proving-key SHA-256, and verifying-key SHA-256. Verification
must use the same issue's setup. A proof under a different issue key or the old
shared key must fail.

## Reproduce 0060/0061

```sh
cargo build --release --manifest-path groth16/Cargo.toml
python3 tools/frontier_issue_keys.py FRONTIER-GH-0060 FRONTIER-GH-0061
python3 -m pytest tests/test_frontier_issue_keys.py -q
```

`EXPERIMENT_RESULTS.json` records real proofs over the existing LUCX1 transport
payloads. Even 0060 verifies with both its private setup and published copy.
Odd 0061 verifies only with its withheld setup. Wrong-issue key, legacy shared
key, payload tamper, and proof tamper all reject. These results prove setup
separation and key/publication policy; they do not mark either target patch
correct and do not resume the held engineering loop.
