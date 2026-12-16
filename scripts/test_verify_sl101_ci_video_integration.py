"""Synthetic inputs test rejection logic; they are never physical evidence."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from scripts.verify_sl101_ci_video_integration import evaluate


SHA = "a" * 40
DIGEST = "sha256:" + "b" * 64


def fixture(root):
    rows = []
    for i in range(60):
        rows.append({"t_monotonic": i, "media_time": i, "presented_frames": i,
                     "pixel_sha256": format(i % 4, "064x"), "candidate_pid": 10,
                     "sway_pid": 11, "wayvnc_pid": 12, "release": "unchanged",
                     "play_event": i == 1, "play_source": "programmatic",
                     "uri": "https://www.tagesschau.de/", "capture_origin": "independent-grim",
                     "media_origin": "webprocess-dom"})
    raw = "".join(json.dumps(r) + "\n" for r in rows).encode()
    (root / "device.jsonl").write_bytes(raw)
    return {"source_sha": SHA, "runs": {
        "rust": {"id": 1, "headSha": SHA, "status": "completed", "conclusion": "success", "workflowName": "CI"},
        "wpe": {"id": 2, "headSha": SHA, "status": "completed", "conclusion": "success", "workflowName": "NuraBrowser WPE ARMv7 musl candidate"}},
        "artifact": {"run_id": 2, "source_sha": SHA, "name": "wpe-qualified-" + SHA,
                     "github_digest": DIGEST, "expired": False, "runtime_qualification": "QUALIFIED",
                     "abi": "armv7-musleabihf", "vfp": "VFPv3-D16", "neon": False,
                     "loader_closure": "PASS", "plugin_closure": "PASS", "media_decode": "PASS"},
        "video": {"source_sha": SHA, "artifact_digest": DIGEST,
                  "receipts_path": "device.jsonl", "receipts_sha256": hashlib.sha256(raw).hexdigest(),
                  "device_identity_verified": True, "exclusive_session_verified": True,
                  "rollback_verified": True, "resource_thermal_abort_checked": True,
                  "raw_frame_manifest_verified": True, "process_origin_verified": True}}


class IntegrationTests(unittest.TestCase):
    def test_positive_structural_fixture_only(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(evaluate(fixture(Path(d)), Path(d))["samples"], 60)

    def test_negative_variants(self):
        for label, mutate in (
            ("wrong_sha", lambda x: x["runs"]["wpe"].update(headSha="c" * 40)),
            ("ci_red", lambda x: x["runs"]["rust"].update(conclusion="failure")),
            ("unqualified", lambda x: x["artifact"].update(runtime_qualification="UNQUALIFIED")),
            ("abi", lambda x: x["artifact"].update(abi="armv7-gnueabihf")),
            ("missing_media", lambda x: x["artifact"].update(media_decode="UNKNOWN")),
            ("wrong_digest", lambda x: x["video"].update(artifact_digest="sha256:" + "0" * 64)),
            ("no_frame_proof", lambda x: x["video"].update(raw_frame_manifest_verified=False)),
        ):
            with self.subTest(label=label), tempfile.TemporaryDirectory() as d:
                item = copy.deepcopy(fixture(Path(d)))
                mutate(item)
                with self.assertRaises(ValueError):
                    evaluate(item, Path(d))

    def test_missing_video(self):
        with tempfile.TemporaryDirectory() as d:
            item = fixture(Path(d))
            (Path(d) / "device.jsonl").unlink()
            with self.assertRaises(FileNotFoundError):
                evaluate(item, Path(d))


if __name__ == "__main__":
    unittest.main()
