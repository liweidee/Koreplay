#!/usr/bin/env python3
"""Tests for the semantic Fork contract guard."""
import importlib.util
from pathlib import Path
import unittest


spec = importlib.util.spec_from_file_location(
    "verify_fork_contract", Path(__file__).with_name("verify-fork-contract.py")
)
contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(contract)


class ForkContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = contract.load_contents(staged=False)

    def validate(self, changes=None, paths=None):
        content = dict(self.baseline)
        content.update(changes or {})
        return contract.validate(content, list(paths or ()), staged=False)

    def test_current_repository_satisfies_contract(self):
        self.assertEqual(self.validate(), [])

    def test_compatible_upstream_jobs_and_steps_are_allowed(self):
        release = ".github/workflows/release.yml"
        market = ".github/workflows/sync-public-market.yml"
        errors = self.validate({
            release: self.baseline[release] + "\n# upstream compatible release extension\n",
            market: self.baseline[market] + "\n# upstream compatible market extension\n",
        })
        self.assertEqual(errors, [])

    def test_official_owned_identity_rules_are_not_duplicated_by_fork_guard(self):
        self.assertNotIn("app-mobile/build.gradle", contract.REQUIRED)

    def test_fork_workflow_cannot_be_renamed(self):
        path = ".github/workflows/release.yml"
        changed = self.baseline[path].replace(
            "name: Build self-signed fork release", "name: Build upstream release", 1
        )
        self.assertTrue(any("工作流名称" in error for error in self.validate({path: changed})))

    def test_release_workflow_cannot_drop_contract_gate(self):
        path = ".github/workflows/release.yml"
        changed = self.baseline[path].replace(
            "run: python3 tools/ci/verify-fork-contract.py",
            "run: echo skipped-contract",
        )
        self.assertTrue(any("发布前必须调用 Fork 合同检查" in error for error in self.validate({path: changed})))

    def test_fork_pkcs12_path_cannot_revert_to_jks(self):
        path = "tools/ci/prepare-signing.py"
        changed = self.baseline[path].replace("koreplay-release.p12", "koreplay-release.jks")
        self.assertTrue(any("PKCS12" in error for error in self.validate({path: changed})))

    def test_official_signing_internal_checks_are_not_duplicated(self):
        path = "tools/ci/prepare-signing.py"
        changed = (
            self.baseline[path]
            .replace("validate=True", "validate=False")
            .replace("O_EXCL", "O_TRUNC")
        )
        self.assertEqual(self.validate({path: changed}), [])

    def test_market_certificate_binding_cannot_be_removed(self):
        path = "tools/ci/sync-public-market.py"
        changed = self.baseline[path].replace(
            "def bind_market_certificate(data, pin):",
            "def bind_any_certificate(data, pin):",
        )
        self.assertTrue(any("市场首次证书绑定" in error for error in self.validate({path: changed})))

    def test_market_scan_cannot_drop_explicit_certificate(self):
        path = "tools/ci/market-compatibility.py"
        changed = self.baseline[path].replace(
            "report = make_report(host_paths, plugin_paths, certificate=certificate)",
            "report = make_report(host_paths, plugin_paths)",
        )
        self.assertTrue(any("自有证书传给兼容报告" in error for error in self.validate({path: changed})))

    def test_fork_release_metadata_test_cannot_be_replaced(self):
        path = "tools/ci/test-release-metadata.py"
        changed = self.baseline[path].replace("next_fork_number", "next_build_number")
        self.assertTrue(any("fork 序号" in error for error in self.validate({path: changed})))

    def test_upgrade_gate_cannot_restore_official_archive(self):
        path = "tools/ci/verify-upgrade.py"
        changed = self.baseline[path] + "\nOFFICIAL_ARCHIVE = 'Koreplay-site'\n"
        self.assertTrue(any("官方签名历史插件" in error for error in self.validate({path: changed})))

    def test_remote_guard_cannot_request_write_permissions(self):
        path = ".github/workflows/fork-guard.yml"
        changed = self.baseline[path].replace("contents: read", "contents: write")
        self.assertTrue(any("只读权限" in error for error in self.validate({path: changed})))

    def test_official_market_cannot_replace_default(self):
        path = (
            "app-mobile/src/main/java/com/github/tvbox/osc/mobile/plugins/market/"
            "MarketRepository.kt"
        )
        changed = self.baseline[path].replace(
            "https://liweidee.github.io/Koreplay-market/market/catalog.json",
            "https://ingriddaleusag-dotcom.github.io/Koreplay-site/market/catalog.json",
        )
        self.assertTrue(any("默认市场" in error for error in self.validate({path: changed})))

    def test_upstream_supported_ui_policy_is_rejected(self):
        path = "tools/plugin-api/supported-ui.json"
        changed = '{"release":"v1.6.0-build.13","version":"1.0.12","sha256":{}}'
        self.assertTrue(any("mode 必须保持 none" in error for error in self.validate({path: changed})))

    def test_secret_containers_are_rejected(self):
        errors = self.validate(paths=["secrets/release.p12"])
        self.assertTrue(any("禁止提交" in error for error in errors))


if __name__ == "__main__":
    unittest.main()
