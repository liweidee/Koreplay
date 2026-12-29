#!/usr/bin/env python3
"""Unit tests for tools/ci/sync-public-market.py."""
import importlib.util
import json
import os
from pathlib import Path
import unittest
from unittest import mock


def load_module():
    path = Path(__file__).with_name("sync-public-market.py")
    spec = importlib.util.spec_from_file_location("sync_public_market", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


MOD = load_module()


class SyncPublicMarketTest(unittest.TestCase):
    def test_release_uses_its_own_signing_certificate(self):
        pin = "a" * 64
        self.assertEqual(MOD.release_signing_pin({"signerSha256": pin}), pin)
        with self.assertRaises(ValueError):
            MOD.release_signing_pin({})
        with mock.patch.dict(os.environ, {"KOREPLAY_RELEASE_CERT_SHA256": "b" * 64}):
            with self.assertRaises(ValueError):
                MOD.release_signing_pin({"signerSha256": pin})

    def test_market_binds_first_certificate_and_rejects_rotation(self):
        pin = "a" * 64
        data = {"currentEntries": [{"id": "host", "versions": []}]}
        MOD.bind_market_certificate(data, pin)
        self.assertEqual(data["releaseCertificateSha256"], pin)
        MOD.bind_market_certificate(data, pin)
        with self.assertRaises(ValueError):
            MOD.bind_market_certificate(data, "b" * 64)

    def test_unbound_nonempty_market_requires_explicit_migration(self):
        data = {"currentEntries": [{"id": "host", "versions": [{"version": "1.0.0"}]}]}
        with self.assertRaises(ValueError):
            MOD.bind_market_certificate(data, "a" * 64)

    def test_legacy_clients_get_apk_updates_but_keep_original_plugin_inventory(self):
        catalog = {"entries": [{"id": "host", "kind": "host", "versions": ["old"]},
                               {"id": "ui", "kind": "plugin", "versions": ["old"]}]}
        for version in ("new", "next"):
            entries = MOD.upgrade_catalog_entries(catalog)
            for name in ("host", "ui", "novel"):
                entries[name]["versions"].insert(0, version)
            catalog = json.loads(json.dumps(catalog))
            self.assertEqual(catalog["entries"][0]["versions"][0], version)
            self.assertEqual(catalog["entries"][1]["versions"], ["old"])
            self.assertEqual(len(catalog["entries"]), 2)
        self.assertEqual(entries["ui"]["versions"], ["next", "new", "old"])

    def test_select_latest_product_release_filters_and_orders(self):
        releases = [
            {"tag_name": "toolchain-llvm14-pluto", "draft": False, "prerelease": False, "published_at": "2026-12-10T00:00:00Z"},
            {"tag_name": "v2.0.0-fork.2", "draft": True, "prerelease": False, "published_at": "2026-12-10T01:00:00Z"},
            {"tag_name": "v2.0.0-fork.3", "draft": False, "prerelease": True, "published_at": "2026-12-10T02:00:00Z"},
            {"tag_name": "v2.0.0-build.15", "draft": False, "prerelease": False, "published_at": "2026-12-10T02:30:00Z"},
            {"tag_name": "v2.0.0-fork.1", "draft": False, "prerelease": False, "published_at": "2026-12-09T08:00:18Z"},
            {"tag_name": "v2.0.0-fork.2", "draft": False, "prerelease": False, "published_at": "2026-12-09T11:21:48Z"},
            {"tag_name": "v2.0.0-fork.0", "draft": False, "prerelease": False, "published_at": "2026-12-11T00:00:00Z"},
        ]
        chosen = MOD.select_latest_product_release(releases)
        self.assertEqual(chosen["tag_name"], "v2.0.0-fork.2")

    def test_no_formal_release_has_a_distinct_skip_signal(self):
        with self.assertRaises(MOD.NoProductRelease):
            MOD.select_latest_product_release([
                {"tag_name": "v2.0.0-fork.1", "draft": True, "prerelease": False, "published_at": "2026-12-09T11:21:48Z"},
            ])

    def test_select_latest_product_release_rejects_ties(self):
        releases = [
            {"tag_name": "v2.0.0-fork.1", "draft": False, "prerelease": False, "published_at": "2026-12-09T11:21:48Z"},
            {"tag_name": "v2.0.0-fork.2", "draft": False, "prerelease": False, "published_at": "2026-12-09T11:21:48Z"},
        ]
        with self.assertRaises(ValueError):
            MOD.select_latest_product_release(releases)

    def test_expected_release_inventory_host_and_plugins(self):
        plan = {
            "releaseVersion": "1.0.12",
            "changedHostContent": True,
            "changedPlugins": [
                {"id": "ui", "abi": "arm64-v8a", "version": "1.0.15"},
                {"id": "ui", "abi": "armeabi-v7a", "version": "1.0.15"},
            ],
            "files": [
                "Koreplay-mobile-universal-v1.0.12.apk",
                "plugins/ui/arm64-v8a/ui-arm64-v8a-v1.0.15.koreplugin",
                "plugins/ui/armeabi-v7a/ui-armeabi-v7a-v1.0.15.koreplugin",
            ],
        }
        inv = MOD.expected_release_inventory(plan)
        self.assertEqual(inv["Koreplay-mobile-universal-v1.0.12.apk"], ("host", "1.0.12", "all"))
        self.assertEqual(inv["ui-arm64-v8a-v1.0.15.koreplugin"], ("ui", "1.0.15", "arm64-v8a"))
        self.assertEqual(len(inv), 3)

    def test_expected_release_inventory_empty_change(self):
        plan = {"releaseVersion": "1.0.12", "changedHostContent": False, "changedPlugins": [], "files": []}
        self.assertEqual(MOD.expected_release_inventory(plan), {})

    def test_expected_release_inventory_rejects_mismatch(self):
        plan = {
            "releaseVersion": "1.0.12",
            "changedHostContent": False,
            "changedPlugins": [{"id": "ui", "abi": "arm64-v8a", "version": "1.0.15"}],
            "files": ["Koreplay-mobile-universal-v1.0.12.apk"],
        }
        with self.assertRaises(ValueError):
            MOD.expected_release_inventory(plan)

    def test_validate_staged_market_changes_strict_whitelist(self):
        plan = {
            "releaseVersion": "1.0.12",
            "changedHostContent": True,
            "changedPlugins": [{"id": "ui", "abi": "arm64-v8a", "version": "1.0.15"}],
        }
        MOD.validate_staged_market_changes(
            [
                "market/catalog.json",
                "market/SHA256SUMS",
                "market/packages/host/1.0.12/all/Koreplay-mobile-universal-v1.0.12.apk",
                "market/packages/ui/1.0.15/arm64-v8a/ui-arm64-v8a-v1.0.15.koreplugin",
            ],
            [],
            [],
            plan,
        )
        with self.assertRaises(ValueError):
            MOD.validate_staged_market_changes(["data/latest.json"], [], [], plan)
        with self.assertRaises(ValueError):
            MOD.validate_staged_market_changes(
                ["market/catalog.json"],
                ["market/packages/host/1.0.11/all/Koreplay-mobile-universal-v1.0.11.apk"],
                [],
                plan,
            )
        with self.assertRaises(ValueError):
            MOD.validate_staged_market_changes(["market/catalog.json"], [], ["market/packages/demo/1.0.1/arm64-v8a/demo-arm64-v8a-v1.0.1.koreplugin"], plan)

    def test_git_env_with_token_uses_scoped_basic_auth(self):
        env = MOD.git_env_with_token("secret_pat", "https://github.com/org/repo.git")
        idx = int(env["GIT_CONFIG_COUNT"]) - 1
        self.assertEqual(env[f"GIT_CONFIG_KEY_{idx}"], "http.https://github.com/org/repo.git.extraheader")
        self.assertTrue(env[f"GIT_CONFIG_VALUE_{idx}"].startswith("Authorization: Basic "))
        self.assertNotIn("secret_pat", env[f"GIT_CONFIG_VALUE_{idx}"])


if __name__ == "__main__":
    unittest.main()
