"""Regression tests for the GitHub Actions build contract."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
STRICT = (ROOT / ".github/workflows/strict-verification.yml").read_text()
SBF_WORKFLOW = (ROOT / ".github/workflows/sbf-integration.yml").read_text()
SBF_SCRIPT = (ROOT / "scripts" / "test-sbf.sh").read_text()
LOCKFILE = (ROOT / "Cargo.lock").read_text()


class CiWorkflowContractTests(unittest.TestCase):
    def test_release_prover_is_built_before_workspace_tests(self):
        build = "cargo build --release -p zk-lorawan-groth16"
        self.assertIn(build, STRICT)
        self.assertLess(STRICT.index(build), STRICT.index("cargo test --workspace"))

    def test_frontier_base_pull_requests_trigger_both_workflows(self):
        base = "researcher-a/frontier-v2-base-20261129"
        for workflow in (STRICT, SBF_WORKFLOW):
            match = re.search(r"pull_request:\s*\n\s*branches: \[([^]]+)\]", workflow)
            self.assertIsNotNone(match)
            self.assertIn(base, match.group(1))

    def test_native_prover_toolchain_supports_locked_icu_crates(self):
        match = re.search(r"cargo \+(\d+)\.(\d+)\.0 build -p zk-lorawan-groth16", SBF_SCRIPT)
        self.assertIsNotNone(match)
        version = tuple(map(int, match.groups()))
        self.assertGreaterEqual(version, (1, 83))
        toolchain = f"{version[0]}.{version[1]}.0"
        self.assertIn(f"rustup toolchain install {toolchain}", SBF_WORKFLOW)
        self.assertIn(f"prover-{version[0]}.{version[1]}", SBF_WORKFLOW)

    def test_actions_use_node24_supported_major_versions(self):
        for workflow in (STRICT, SBF_WORKFLOW):
            self.assertIn("uses: actions/checkout@v5", workflow)
            self.assertIn("uses: actions/setup-node@v5", workflow)
        self.assertIn("uses: actions/setup-python@v6", STRICT)

    def test_verifier_generation_uses_committed_reproducible_setup(self):
        self.assertRegex(STRICT, r'(?m)^    env:\n      ZK_LORAWAN_REPRODUCIBLE_SETUP: "1"$')

    def test_legacy_sbf_cargo_receives_lockfile_v3_and_original_is_restored(self):
        downgrade = "sed -i 's/^version = 4$/version = 3/' Cargo.lock"
        self.assertIn(downgrade, SBF_SCRIPT)
        self.assertLess(SBF_SCRIPT.index(downgrade), SBF_SCRIPT.index("anchor build"))
        self.assertIn("mv Cargo.lock.bak Cargo.lock", SBF_SCRIPT)

    def test_master_harness_gateway_marker_matches_suite_size(self):
        suite = ROOT.joinpath("tests/test_gateway_rf_bindings.py").read_text()
        count = suite.count("    def test_")
        harness = ROOT.joinpath("tests/verify_all_modules.py").read_text()
        self.assertIn(f'"Ran {count} tests", "OK"', harness)

    def test_sbf_uses_reproducible_vk_and_size_safe_mode_a(self):
        self.assertIn("export ZK_LORAWAN_REPRODUCIBLE_SETUP=1", SBF_SCRIPT)
        suite = ROOT.joinpath("tests/zk_lorawan.ts").read_text()
        mode_a = suite.split("Performs single shielded chirp verification (MODE A)", 1)[1]
        mode_a = mode_a.split("\n  });", 1)[0]
        self.assertNotIn(".verifySingle(", mode_a)
        self.assertIn("verifyProofContext(", mode_a)

    def test_sbf_lockfile_excludes_edition_2024_getrandom_chain(self):
        self.assertIn('name = "cc"\nversion = "1.2.16"', LOCKFILE)
        self.assertIn('name = "jobserver"\nversion = "0.1.32"', LOCKFILE)
        self.assertNotIn('name = "getrandom"\nversion = "0.4.3"', LOCKFILE)


if __name__ == "__main__":
    unittest.main()
