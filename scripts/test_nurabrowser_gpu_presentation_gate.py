import unittest

from scripts.nurabrowser_gpu_presentation_gate import evaluate


PAGE = "https://www.tagesschau.de/multimedia/livestreams/livestream1"


def sample(fps=24, duration=60, renderer="grate", buffer="dmabuf"):
    return [dict(monotonic_seconds=str(i / fps), video_roi_sha256=str(i),
                 gpu_renderer=renderer, buffer_type=buffer, source_page=PAGE,
                 session_id="physical-sl101-test") for i in range(fps * duration + 1)]


class GateTests(unittest.TestCase):
    def test_sustained_gpu_pass(self):
        self.assertTrue(evaluate(sample())["pass"])

    def test_one_frame_every_ten_seconds_fails(self):
        self.assertFalse(evaluate(sample(fps=1)[::10])["pass"])

    def test_software_fails(self):
        self.assertFalse(evaluate(sample(renderer="softpipe", buffer="wl_shm"))["pass"])

    def test_static_roi_fails(self):
        frames = sample()
        for frame in frames:
            frame["video_roi_sha256"] = "unchanged"
        self.assertFalse(evaluate(frames)["pass"])

    def test_short_run_fails(self):
        self.assertFalse(evaluate(sample(duration=25))["pass"])

    def test_session_switch_fails(self):
        frames = sample()
        frames[-1]["session_id"] = "unexpected-restart"
        self.assertFalse(evaluate(frames)["pass"])


if __name__ == "__main__":
    unittest.main()
