"""Deterministic positive and falsifying artifact-handoff tests."""
import hashlib
import tempfile
from pathlib import Path
import unittest

from verify_wpe_artifact_handoff import verify

SOURCE = "d16a486" + "0" * 33  # fixture SHA only; never a claimed full commit


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.artifact = Path(self.temp.name) / "artifact.zip"
        self.artifact.write_bytes(b"synthetic fixture; not a real WPE artifact")
        self.receipt = {
            "source_sha": SOURCE, "target": "armv7-linux-musleabihf",
            "wpe_version": "2.54.2", "ci_run_id": 46192624297,
            "artifact_id": 15287407665,
            "artifact_size": self.artifact.stat().st_size,
            "artifact_sha256": hashlib.sha256(self.artifact.read_bytes()).hexdigest(),
        }

    def test_valid_immutable_handoff(self):
        self.assertEqual(verify(self.receipt, self.artifact, SOURCE), [])

    def test_wrong_source(self):
        self.receipt["source_sha"] = "a" * 40
        self.assertIn("wrong-source-sha", verify(self.receipt, self.artifact, SOURCE))

    def test_wrong_abi(self):
        self.receipt["target"] = "arm-linux-gnueabihf"
        self.assertIn("wrong-target-abi", verify(self.receipt, self.artifact, SOURCE))

    def test_wrong_wpe_version(self):
        self.receipt["wpe_version"] = "2.54.0-2"
        self.assertIn("wrong-wpe-version", verify(self.receipt, self.artifact, SOURCE))

    def test_missing_or_modified_artifact(self):
        self.artifact.write_bytes(b"modified")
        self.assertIn("digest-mismatch", verify(self.receipt, self.artifact, SOURCE))
        self.artifact.unlink()
        self.assertIn("artifact-missing", verify(self.receipt, self.artifact, SOURCE))


if __name__ == "__main__":
    unittest.main()
