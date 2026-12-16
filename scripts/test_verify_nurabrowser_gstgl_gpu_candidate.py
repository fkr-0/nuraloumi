#!/usr/bin/env python3
"""Synthetic positive and falsifying CLI negatives; not physical SL101 proof."""
import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).with_name("verify_nurabrowser_gstgl_gpu_candidate.py")
spec = importlib.util.spec_from_file_location("gpu_oracle", SCRIPT)
oracle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(oracle)

def fixture():
    return {
        "evidence_kind": "device_observation", "device_identity_verified": True,
        "collector": "private-collector-example",
        "cmake_features": {feature: "ON" for feature in oracle.FEATURES},
        "egl": {"platform": "gbm", "native_display": "GBM_DRM", "display": "0x1234",
                "initialized": True, "major": 1, "api": "OpenGL_ES", "client_version": 2,
                "context": "0xbeef", "current": True, "current_display": "0x1234"},
        "gl_renderer": "Tegra Grate",
        "gst": {"gl_context_display": "0x1234", "gl_context_current": True,
                "factories": ["glupload", "glcolorconvert", "gldownload"]},
        "samples": [{"elapsed_s": 0, "decoded": 1, "presented": 1},
                    {"elapsed_s": 2, "decoded": 48, "presented": 45}],
    }

class OracleTests(unittest.TestCase):
    def cli(self, data):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            result = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                                    capture_output=True, text=True, timeout=5)
            return result.returncode, json.loads(result.stdout)

    def test_synthetic_positive(self):
        self.assertEqual(self.cli(fixture()), (0, {"ok": True, "failures": []}))

    def test_negative_matrix(self):
        cases = [
            ("WRONG_EGL_PLATFORM", ("egl", "platform"), "surfaceless"),
            ("EGL_NO_DISPLAY", ("egl", "display"), "EGL_NO_DISPLAY"),
            ("EGL_NO_CONTEXT", ("egl", "context"), "EGL_NO_CONTEXT"),
            ("software-GL-renderer", ("gl_renderer",), "llvmpipe"),
            ("disabled-feature:USE_GSTREAMER_GL", ("cmake_features", "USE_GSTREAMER_GL"), "OFF"),
            ("stagnant-decoded-frames", ("samples", 1, "decoded"), 1),
            ("stagnant-presented-frames", ("samples", 1, "presented"), 1),
            ("context-not-current-on-display", ("egl", "current_display"), "0x9999"),
            ("gst-gl-factories-missing", ("gst", "factories"), []),
            ("identity-unverified", ("device_identity_verified",), False),
        ]
        for label, path, value in cases:
            with self.subTest(label=label):
                data = copy.deepcopy(fixture())
                node = data
                for part in path[:-1]:
                    node = node[part]
                node[path[-1]] = value
                code, result = self.cli(data)
                self.assertNotEqual(code, 0)
                self.assertIn(label, result["failures"])

if __name__ == "__main__":
    unittest.main()
