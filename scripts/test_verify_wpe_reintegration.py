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

    @staticmethod
    def unittest_report(count, *, skipped=0, expected_failure=False):
        # Exercise the actual stdlib text runner, not a handcrafted success
        # fixture; each case uses the same runner format as discovery.
        def passed(self):
            pass

        def failed(self):
            self.fail("fixture failure")

        methods = {f"test_{i:03d}": unittest.skip("fixture")(passed) if i < skipped
                   else unittest.expectedFailure(failed) if expected_failure else passed
                   for i in range(count)}
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(
            type("Fixture", (unittest.TestCase,), methods))
        stream = io.StringIO()
        result = unittest.TextTestRunner(stream=stream).run(suite)
        return CompletedProcess([], 0 if result.wasSuccessful() else 1, "", stream.getvalue())

    def test_candidate_counts_are_explicit_and_immutable(self):
        for candidate, expected in gate.PATCHER_TEST_COUNTS.items():
            with self.subTest(candidate=candidate):
                self.assertEqual(gate.expected_patcher_tests(candidate), expected)
                self.assertEqual(gate.expected_patcher_tests(candidate, expected), expected)
                with self.assertRaises(ValueError):
                    gate.expected_patcher_tests(candidate, expected - 1)
        with self.assertRaises(ValueError):
            gate.expected_patcher_tests("unknown")
        for invalid in (0, -1, True):
            with self.assertRaises(ValueError):
                gate.expected_patcher_tests("unknown", invalid)
        self.assertEqual(gate.expected_patcher_tests("unknown", 22), 22)

    def test_actual_complete_patcher_reports_pass(self):
        for count in (1, 18, 21):
            with self.subTest(count=count):
                result = gate.patcher_unittest_result(self.unittest_report(count), count)
                self.assertEqual(result["status"], "pass")
                self.assertEqual(result["expected"], f"{count}/{count}")

    def test_actual_incomplete_or_skipped_patcher_reports_fail(self):
        for count, skipped, expected in ((1, 1, 1), (21, 21, 21), (21, 1, 21),
                                         (0, 0, 21), (1, 0, 21), (18, 0, 21),
                                         (22, 0, 21)):
            with self.subTest(count=count, skipped=skipped, expected=expected):
                report = self.unittest_report(count, skipped=skipped)
                self.assertEqual(report.returncode, 0)
                self.assertEqual(gate.patcher_unittest_result(report, expected)["status"], "fail")
        report = self.unittest_report(21, expected_failure=True)
        self.assertEqual(report.returncode, 0)
        self.assertEqual(gate.patcher_unittest_result(report, 21)["status"], "fail")

    def test_patcher_report_rejects_truncation_and_ambiguity(self):
        valid = self.unittest_report(21).stderr
        for output in (valid[:-3], valid[1:], valid.replace("Ran 21 tests", "Ran 18 tests"),
                       valid.replace("Ran 21 tests", "Ran 21 test"),
                       valid + valid, valid + "OK\n", "prefix\n" + valid,
                       valid.replace("OK\n", "OK (skipped=1)\n")):
            with self.subTest(output=output):
                self.assertEqual(gate.patcher_unittest_result(
                    CompletedProcess([], 0, "", output), 21)["status"], "fail")
        for code, stdout in ((1, ""), (0, valid)):
            self.assertEqual(gate.patcher_unittest_result(
                CompletedProcess([], code, stdout, valid), 21)["status"], "fail")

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
