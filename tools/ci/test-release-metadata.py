import importlib.util
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location("release_metadata", Path(__file__).with_name("release-metadata.py"))
release_metadata = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release_metadata)


class ReleaseSerialTests(unittest.TestCase):
    def test_empty_release_history_starts_at_one(self):
        self.assertEqual(release_metadata.next_fork_number("1.1.3", []), 1)

    def test_next_serial_uses_highest_matching_tag(self):
        refs = [
            "refs/tags/v1.1.3-fork.4",
            "refs/tags/v1.1.3-fork.18",
            "refs/tags/v1.1.3-fork.9",
            "refs/tags/v1.1.4-fork.50",
            "refs/tags/v1.1.3-build.99",
            "refs/tags/v1.1.3-fork.preview",
        ]
        self.assertEqual(release_metadata.next_fork_number("1.1.3", refs), 19)


if __name__ == "__main__":
    unittest.main()
