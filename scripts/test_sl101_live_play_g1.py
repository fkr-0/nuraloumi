import copy
import importlib.util
import pathlib
import unittest

spec = importlib.util.spec_from_file_location("g1", pathlib.Path(__file__).with_name("sl101_live_play_g1.py"))
g1 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g1)


def records():
    return [dict(t_monotonic=100+i, media_time=i, presented_frames=i*24,
                 pixel_sha256=("%064x" % (i//3+1)), candidate_pid=200,
                 sway_pid=300, wayvnc_pid=400, release="unchanged",
                 play_event=(i==0), play_source="programmatic",
                 uri="https://www.tagesschau.de/", capture_origin="independent-grim",
                 media_origin="webprocess-dom") for i in range(60)]


class G1VerifierTests(unittest.TestCase):
    def test_valid_evidence_is_only_unattested(self):
        self.assertEqual(g1.verify(records())["verdict"], "RECEIPTS_CONSISTENT_UNATTESTED")

    def test_missing_play_fails(self):
        rows = records()
        rows[0]["play_event"] = False
        with self.assertRaisesRegex(g1.EvidenceFailure, "missing_actual_play"):
            g1.verify(rows)

    def test_frozen_pixels_fail(self):
        rows = records()
        for row in rows:
            row["pixel_sha256"] = "a" * 64
        with self.assertRaisesRegex(g1.EvidenceFailure, "frozen_compositor_pixels"):
            g1.verify(rows)

    def test_stale_timing_fails(self):
        rows = records()
        rows[7]["t_monotonic"] = rows[6]["t_monotonic"]
        with self.assertRaisesRegex(g1.EvidenceFailure, "not_one_hz"):
            g1.verify(rows)

    def test_false_origin_fails(self):
        rows = records()
        rows[0]["media_origin"] = "fixture"
        with self.assertRaisesRegex(g1.EvidenceFailure, "unproven_origin"):
            g1.verify(rows)


if __name__ == "__main__":
    unittest.main()
