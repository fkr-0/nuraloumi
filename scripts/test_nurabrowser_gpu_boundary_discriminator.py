import unittest

from scripts.nurabrowser_gpu_boundary_discriminator import classify


def receipt(source=(1, 1, 1), display=(1, 1, 1), renderer="grate"):
    def samples(values):
        return [{"monotonic_seconds": i / 24, "nonblack_pixels": value,
                 "roi_sha256": str(i if value else 0)} for i, value in enumerate(values)]
    return {"source_probe": "glReadPixels", "display_probe": "sway_roi_capture",
            "renderer": renderer, "source": samples(source), "display": samples(display)}


class BoundaryTests(unittest.TestCase):
    def test_positive_animated_control_is_not_a_video_pass(self):
        self.assertEqual(classify(receipt())["result"], "BOTH_ANIMATED")

    def test_falsifying_source_black(self):
        self.assertEqual(classify(receipt(source=(0, 0, 0)))["result"], "SOURCE_BLACK")

    def test_falsifying_sway_black(self):
        self.assertEqual(classify(receipt(display=(0, 0, 0)))["result"], "IMPORT_OR_PRESENTATION_BLACK")

    def test_software_is_not_grate(self):
        self.assertEqual(classify(receipt(renderer="llvmpipe"))["result"], "NON_GPU")

    def test_missing_provenance(self):
        data = receipt()
        del data["source_probe"]
        self.assertEqual(classify(data)["result"], "INSUFFICIENT")


if __name__ == "__main__":
    unittest.main()
