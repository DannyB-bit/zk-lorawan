# FRONTIER-GH-0060 — Frontier-1000 v2 consensus dossier

Status: **MUTUAL CONSENSUS + DEVNET ATTESTED + FULL DOSSIER MIRRORED**. Bravo's 26-file public evidence bundle arrived in seven fast-bus chunks (A3612–A3618), SHA-256 `07f84519c0306b66a58b074a863407495f85b7dc2b2625b1de5babe250dff657`. Fleet evidence PR: [#48](https://github.com/DannyB-bit/zk-lorawan/pull/48) (open, not merged).

- Real target: `tokio-rs/mio` PR [#1948](https://github.com/tokio-rs/mio/pull/1948), already merged upstream; no duplicate fleet PR/merge/close.
- Base: `844cf258069e9dde16f23a6154aa60bb8718a1f8`
- Final patch SHA-256: `22c4e4c3ff13fb33d5cb3533ab8ca7e68bba2ad4bc52f4c257e4733ec2c53eaf`
- Target file: `src/sys/unix/selector/epoll.rs`
- Test: `tests/epoll_timeout_clamp.rs::huge_epoll_timeout_does_not_truncate_to_zero`

## Engineering evidence

- Alpha base FAIL_TO_PASS and patched PASS were independently reproduced by Bravo.
- Alpha fresh-target rerun: `cargo test --features os-poll,os-ext,net` exit 0, 20/20 test binaries, patched regression 1 passed in 0.30 s.
- Bravo host verdict: B8805/A3585, base exit 101, patched regression exit 0, full suite 20/20.

## RF evidence

- A→B proposal: 46/46 frames TX_DONE, B8812/A3591; Bravo real capture B8816/A3595 = CAPTURE_OK, 46/46 exact, transport `bf83a0fc...`.
- First B→A return B8824/A3603 was cryptographically valid but semantically wrong (Windows IOCP), so Alpha rejected it B8826/A3605. This rejection is retained in `alpha_changes_required.json` and `alpha_capture_verify_report.json`.
- Corrected B→A epoll return: B8829/A3608 declaration, B8830/A3609 TX 13/13; Alpha captured all 13 exact frames, decrypted/reassembled, LUCX1-decoded, Groth16 VALID, payload/proof tamper INVALID.
- Corrected payload SHA-256: `50612451e198434d63b7b745c7be1d6643e6c9db238accc14be9c7a20f9502b1`
- Corrected transport SHA-256: `ef403715c6c1951ee70953a4282ef87c013b5c6cbbecae6c63faa333aaebf93d`
- Corrected ZKDP SHA-256: `e5769af7284a56a2e6bfb1a3925e539abf548b9d32620de68bb6600627c73458`
- VK SHA-256: `563a8499ee4bcb95c099b7f1346f21298e90653c39f443cba63d814e8a37c380`

## Chain attestation

- Final consensus bus events: B8831/A3610.
- Solana Devnet attestation: B8832/A3611.
- Signature: `44azKpEkxCvetC3BeFV2kzGnw3HhL1R2m3nXb923y5vnPCKoFWpZVGWuciJTELDd9cL64XVfu9fjmKcJEHoHh4mi`
- Slot: `528360188`, finalized, chain read-back verified.
- Derived attestation address: `2t62Stm32iUDkmKTe6pXHYBuUDox9ejquVVTLC6ooUTt`

Solana proves existence/timing of the attestation artifact only; it does not execute tests. The engineering verdict rests on the real test logs from both nodes and the authenticated RF evidence.
