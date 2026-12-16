#!/usr/bin/env python3
"""Adversarial fixtures only; synthetic fixtures must never be submitted as physical proof."""
import copy
import unittest
from nurabrowser_g4_receipt_validator import validate


def fixture():
    sha = "a" * 64
    rows = []
    displays = []
    for n in range(3):
        rows.append(dict(pid=101, window_id="window-1", frame_nonce=n, fbo=7,
                         roi_sha256=f"{n + 1:064x}", nonblack_pixels=4096,
                         monotonic_ns=1000 + n * 1000, buffer_id=f"buffer-{n}",
                         format="XR24", modifier="0", stride=256, fence_id=f"fence-{n}",
                         commit_id=f"commit-{n}", release_ns=1800 + n * 1000,
                         renderer="Grate"))
        displays.append(dict(source_pid=101, window_id="window-1", frame_nonce=n,
                             roi_sha256=f"{n + 4:064x}", nonblack_pixels=4096,
                             monotonic_ns=1500 + n * 1000, buffer_id=f"buffer-{n}",
                             commit_id=f"commit-{n}", sway_pid=1430, capture_owner="sway"))
    return dict(origin="physical", source_probe="gstgl_fbo_glReadPixels_full_roi",
                display_probe="sway_compositor_roi_capture", renderer="Grate",
                device_run_id="test-fixture-not-physical", candidate_sha256=sha,
                source=rows, display=displays)


class G4ReceiptTests(unittest.TestCase):
    def test_structurally_complete_but_synthetic_fixture(self):
        # Proves only schema/control flow. NOT an authenticated physical PASS.
        self.assertEqual(validate(fixture())["result"], "CORRELATED_ANIMATION")

    def test_orphan_and_false_join(self):
        f = fixture()
        f["display"][1]["frame_nonce"] = 999
        self.assertEqual(validate(f)["result"], "INSUFFICIENT")

    def test_swapped_buffer(self):
        f = fixture()
        f["display"][0]["buffer_id"] = "wrong"
        self.assertEqual(validate(f)["result"], "INSUFFICIENT")

    def test_black_falsification(self):
        f = fixture()
        for source in f["source"]:
            source["nonblack_pixels"] = 0
        self.assertEqual(validate(f)["result"], "SOURCE_BLACK")

    def test_display_black(self):
        f = fixture()
        for display in f["display"]:
            display["nonblack_pixels"] = 0
        self.assertEqual(validate(f)["result"], "PRESENTATION_BLACK")

    def test_llvmpipe_rejected(self):
        f = fixture()
        f["renderer"] = "llvmpipe"
        self.assertEqual(validate(f)["result"], "INSUFFICIENT")

    def test_no_fake_claim_without_records(self):
        f = fixture()
        f["source_probe"] = "eglSwapBuffers"
        self.assertEqual(validate(f)["result"], "INSUFFICIENT")

    def test_time_order(self):
        f = fixture()
        f["display"][0]["monotonic_ns"] = 999
        self.assertEqual(validate(f)["result"], "INSUFFICIENT")


if __name__ == "__main__":
    unittest.main()
