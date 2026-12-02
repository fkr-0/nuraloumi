#!/usr/bin/env python3
"""Negative and positive controls for the offline WPE verification gate."""
import io
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch
from subprocess import CompletedProcess

import verify_wpe_reintegration as gate


class VerificationGateTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def archive(self, entries):
        path = self.root / "fixture.tar.xz"
        with tarfile.open(path, "w:xz") as tar:
            for name, data in entries:
                member = tarfile.TarInfo(name)
                if data is None:
                    member.type = tarfile.SYMTYPE
                    member.linkname = "/outside"
                    tar.addfile(member)
                else:
                    member.size = len(data)
                    tar.addfile(member, io.BytesIO(data))
        return path

    def test_extract_only_selected_regular_member(self):
        archive = self.archive([("wpewebkit-2.54.2/Source/a", b"yes"),
                                ("wpewebkit-2.54.2/Source/unselected", b"no"),
                                ("wpewebkit-2.54.2/../outside", b"no")])
        dest = self.root / "out"
        gate.extract_selected(archive, {"Source/a"}, dest)
        self.assertEqual((dest / "Source/a").read_bytes(), b"yes")
        self.assertEqual(list(dest.rglob("*")), [dest / "Source", dest / "Source/a"])
        self.assertFalse((self.root / "outside").exists())

    def test_reject_duplicate_missing_and_nonregular_selected_members(self):
        for entries in ([], [("wpewebkit-2.54.2/Source/a", None)],
                        [("wpewebkit-2.54.2/Source/a", b"a"),
                         ("wpewebkit-2.54.2/Source/a", b"b")]):
            with self.subTest(entries=entries), tempfile.TemporaryDirectory(dir=self.root) as out:
                with self.assertRaises(ValueError):
                    gate.extract_selected(self.archive(entries), {"Source/a"}, Path(out))

    def test_reject_traversal_and_noncanonical_paths(self):
        for path in ("Source/../outside", "/Source/a", "Source//a", "Source", "Other/a"):
            with self.subTest(path=path), self.assertRaises(ValueError):
                gate.source_path(path)

    def test_wrong_archive_rejected_before_git_or_extraction(self):
        archive = self.archive([])
        with patch.object(gate, "resolve") as resolve, self.assertRaisesRegex(ValueError, "SHA256"):
            gate.verify(self.root, "candidate", archive)
        resolve.assert_not_called()

    def test_harness_adapter_requires_exact_preimage(self):
        with self.assertRaisesRegex(ValueError, "adapter drift"):
            gate.release_gbm_harness("unrelated")

    def test_exit_zero_without_case_count_is_failure(self):
        with patch.object(gate, "command", return_value=CompletedProcess([], 0, "0/3 passed\n", "")):
            result = gate.test_result("test", [], "3/3", env={}, cwd=self.root)
        self.assertEqual(result["status"], "fail")

    def test_native_skip_is_not_pass(self):
        with patch.object(gate, "command", return_value=CompletedProcess([], 77, "SKIP\n", "")):
            result = gate.test_result("test", [], "3/3", env={}, cwd=self.root, native=True)
        self.assertEqual(result["status"], "skip")

    def test_positive_count_and_nonzero_failure(self):
        for exit_code, expected in ((0, "pass"), (1, "fail")):
            with patch.object(gate, "command", return_value=CompletedProcess([], exit_code, "3/3 native software cases passed\n", "")):
                result = gate.test_result("test", [], "3/3", env={}, cwd=self.root, native=True)
            self.assertEqual(result["status"], expected)


if __name__ == "__main__":
    unittest.main()
