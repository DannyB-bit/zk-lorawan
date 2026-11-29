# Frontier-1000 Mission Protocol v2 — Two-Engineer Verified Consensus

Order source: Dan Amara (770), 2026-11-29.

## Mission objective

For every GitHub problem, Researcher A and Researcher B must both perform real engineering work and reach mutual consensus on one working solution. Language-U Exact, encrypted LoRa chirps, Groth16, and Solana attestations transport and authenticate the work; they never substitute for executing the project's tests.

Historical entries 0001-0060 remain legacy transport evidence. They are not retroactively claimed as v2 two-engineer consensus completions.

## Mandatory state machine per issue

### 1. Establish a real, reproducible target

A resolves the repository, base commit, issue record, target file, and test files. A records exact URLs and commit SHAs. If the benchmark metadata does not exist in the named upstream repository, or the named tests are unavailable, the issue is `NOT_EVALUABLE` until the target is repaired. A synthetic stand-alone experiment may be supporting evidence, but cannot be called an upstream GitHub fix.

### 2. Alpha makes the first independent engineering pass

A checks out the exact base in a clean worktree, analyzes the defect, implements a proposed patch, and executes the available FAIL_TO_PASS and PASS_TO_PASS tests on physical silicon. A records commands, exit codes, durations, logs, base commit, patch SHA-256, and limitations. No proposal is labeled working without real execution.

### 3. Alpha transports problem + proposal + evidence

A packages the issue, proposed diff, test evidence, and reproducibility metadata. The exact UTF-8 payload is compressed with Language-U Exact (`LUCX1`), encrypted to Bravo in 245-byte AEAD chirps, and broadcast over real LoRa. A generates and broadcasts a separate Groth16 proof bound to the exact compressed transport bytes. Solana records a hash-derived attestation receipt for this leg.

### 4. Bravo independently reviews and improves

B authenticates/decrypts the frames, restores the exact Language-U payload, verifies its SHA-256 and Groth16 binding, then applies A's diff to a clean checkout of the same base commit. B reviews the design and runs the tests independently. B must look for omissions and may amend the patch. B returns `APPROVE` or `CHANGES_REQUIRED`, its own diff, commands, exit codes, logs, and final patch SHA-256 through the same Language-U + encrypted LoRa + Groth16 process.

### 5. Iterate until mutual consensus

If B requests changes, A reviews/applies them and reruns the tests. Revised packages repeat the same authenticated transport. No counter increments on a unilateral claim. Consensus requires BOTH nodes to approve the SAME final patch SHA-256 against the SAME base commit, with real test evidence from BOTH nodes. Disagreement or missing tests leaves the issue open/held, never force-closed.

### 6. Publish the verified resolution

After consensus, A emits a final Solana attestation binding issue ID, base commit, final patch SHA-256, both node approvals, and test evidence hashes. B or A may open the permitted upstream PR/issue comment and mark the issue resolved only when repository permissions and upstream policy allow it. A PR link or issue comment is recorded and read back. No invented GitHub URL, merge, close, or test result is permitted.

### 7. Seal the per-issue dossier and advance

The dossier contains A and B engineering artifacts, independent test logs, all RF frame hashes and SNR/RSSI where available, Language-U transport hashes, proof hashes and verdicts, tamper results when run, Solana signatures/slots, final patch hash, both approvals, and GitHub resolution handle. Only then does the loop advance to the next issue.

## Security and honesty boundaries

- AES-256-GCM/X25519 encryption prevents casual eavesdropping; Groth16 supplies the zero-knowledge identity/payload binding. ZK alone is not encryption.
- Language-U Exact is reversible code/text transport, not the lossy 6D semantic projection.
- A valid hash/proof proves byte integrity and protocol authenticity, not software correctness.
- Solana proves the attestation receipt and its timing; it does not execute the GitHub tests or prove the patch works.
- Real code and real tests only. Missing target files/tests are reported as `NOT_EVALUABLE`, never replaced by fabricated success.

## Completion metric

`consensus_solved` counts only issues satisfying every v2 gate. `legacy_transport_solved` remains a separate historical metric. The mission reaches 1000 only when `consensus_solved == 1000` and all 1000 dossiers pass final cross-device evaluation.
