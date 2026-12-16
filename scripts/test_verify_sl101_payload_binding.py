"""Synthetic bytes and metadata; never a real GitHub/device qualification."""
import hashlib
from pathlib import Path
import tempfile
import unittest

from scripts.test_verify_sl101_github_artifacts import fixture, SHA, NAME
from scripts.verify_sl101_payload_binding import verify


class ArchiveBindingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "fixture.zip"
        self.path.write_bytes(b"synthetic-archive")
        self.rust, self.wpe, self.listing = fixture()
        artifact = self.listing["artifacts"][0]
        artifact["size_in_bytes"] = self.path.stat().st_size
        artifact["digest"] = "sha256:" + hashlib.sha256(self.path.read_bytes()).hexdigest()

    def check(self):
        return verify(SHA, self.rust, self.wpe, self.listing, NAME, self.path)

    def test_positive_is_only_byte_binding(self):
        self.assertEqual(self.check()["verdict"],
                         "ARCHIVE_BYTES_BOUND_MEDIA_AND_DEVICE_UNQUALIFIED")

    def test_tamper_rejected_even_same_size(self):
        self.path.write_bytes(b"synthetic-ARCHIVE")
        with self.assertRaisesRegex(ValueError, "archive-digest-mismatch"):
            self.check()

    def test_truncated_archive_rejected(self):
        self.path.write_bytes(b"short")
        with self.assertRaisesRegex(ValueError, "archive-size-mismatch"):
            self.check()

    def test_wrong_run_and_sha_rejected(self):
        self.listing["artifacts"][0]["workflow_run"]["id"] = 999
        with self.assertRaisesRegex(ValueError, "artifact-run-or-sha-mismatch"):
            self.check()
        self.listing["artifacts"][0]["workflow_run"]["id"] = self.wpe["id"]
        self.wpe["head_sha"] = "b" * 40
        with self.assertRaisesRegex(ValueError, "wpe-wrong-sha"):
            self.check()

    def test_unqualified_label_rejected(self):
        name = "nurabrowser-wpe-musl-unqualified-" + SHA
        self.listing["artifacts"][0]["name"] = name
        with self.assertRaisesRegex(ValueError, "unqualified-artifact"):
            verify(SHA, self.rust, self.wpe, self.listing, name, self.path)


if __name__ == "__main__":
    unittest.main()
