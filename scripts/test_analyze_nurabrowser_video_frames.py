"""Synthetic pixel controls; never substitute these for physical SL101 evidence."""
from pathlib import Path
import tempfile
import unittest

from PIL import Image, ImageDraw

from scripts.analyze_nurabrowser_video_frames import analyze, parse_roi


class VideoRegionTests(unittest.TestCase):
    def create_frames(self, root: Path, *, video: str) -> list[Path]:
        paths = []
        for index in range(4):
            image = Image.new("RGB", (100, 70), (0, 0, 0))
            painter = ImageDraw.Draw(image)
            # Deliberately alter pixels outside the ROI on *every* frame.
            painter.rectangle((0, 0, 99, 9), fill=(index * 40, 10, 20))
            if video == "moving":
                painter.rectangle((15 + index * 6, 20, 30 + index * 6, 40), fill=(100, 180, 60))
            elif video == "static":
                painter.rectangle((15, 20, 30, 40), fill=(100, 180, 60))
            path = root / f"frame-{index}.png"
            image.save(path)
            paths.append(path)
        return paths

    def test_moving_video_roi_has_activity(self):
        with tempfile.TemporaryDirectory() as directory:
            result = analyze(self.create_frames(Path(directory), video="moving"),
                             (10, 15, 60, 40), expected_frames=4)
            self.assertEqual(result["verdict"], "ROI_ACTIVITY_OBSERVED_UNATTESTED")
            self.assertEqual(result["moving_pairs"], 3)

    def test_black_video_stays_failed_despite_changing_clock(self):
        with tempfile.TemporaryDirectory() as directory:
            result = analyze(self.create_frames(Path(directory), video="black"),
                             (10, 15, 60, 40), expected_frames=4)
            self.assertEqual(result["verdict"], "BLACK_OR_STATIC_VIDEO_ROI")
            self.assertEqual(result["unique_video_roi_hashes"], 1)

    def test_static_bright_video_stays_failed_despite_changing_clock(self):
        with tempfile.TemporaryDirectory() as directory:
            result = analyze(self.create_frames(Path(directory), video="static"),
                             (10, 15, 60, 40), expected_frames=4)
            self.assertEqual(result["verdict"], "BLACK_OR_STATIC_VIDEO_ROI")
            self.assertGreater(result["nonblack_samples"], 0)

    def test_reject_unverified_geometry_and_sample_count(self):
        with tempfile.TemporaryDirectory() as directory:
            frames = self.create_frames(Path(directory), video="moving")
            with self.assertRaisesRegex(ValueError, "out_of_bounds"):
                analyze(frames, (75, 15, 60, 40), expected_frames=4)
            with self.assertRaisesRegex(ValueError, "expected_60"):
                analyze(frames, (10, 15, 60, 40))
            with self.assertRaisesRegex(ValueError, "ROI"):
                parse_roi("1,2,0,4")


if __name__ == "__main__":
    unittest.main()
