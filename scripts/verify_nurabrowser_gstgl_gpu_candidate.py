#!/usr/bin/env python3
"""Validate offline evidence receipts; never authenticate synthetic hardware claims."""
import argparse
import json
import re
from pathlib import Path

FEATURES = ("ENABLE_VIDEO", "USE_GSTREAMER", "USE_GSTREAMER_GL")
SOFTWARE = re.compile("llvmpipe|softpipe|swrast|software rasterizer|lavapipe", re.I)

def verify(r):
    errors = []
    def gate(ok, label):
        if not ok:
            errors.append(label)
    gate(r.get("evidence_kind") == "device_observation", "not-device-observation")
    gate(r.get("device_identity_verified") is True, "identity-unverified")
    gate(bool(r.get("collector")) and r.get("collector") != "synthetic", "collector-unverified")
    features = r.get("cmake_features") or {}
    for feature in FEATURES:
        gate(features.get(feature) == "ON", "disabled-feature:" + feature)
    egl = r.get("egl") or {}
    display = egl.get("display")
    gate(egl.get("platform") in ("gbm", "drm_gbm"), "WRONG_EGL_PLATFORM")
    gate(egl.get("native_display") == "GBM_DRM", "wrong-native-display")
    gate(display not in (None, "", "0x0", "EGL_NO_DISPLAY"), "EGL_NO_DISPLAY")
    gate(egl.get("initialized") is True and type(egl.get("major")) is int
         and egl["major"] >= 1, "eglInitialize-failed")
    gate(egl.get("api") == "OpenGL_ES" and egl.get("client_version") == 2, "not-GLES2")
    gate(egl.get("context") not in (None, "", "0x0", "EGL_NO_CONTEXT"), "EGL_NO_CONTEXT")
    gate(egl.get("current") is True and egl.get("current_display") == display,
         "context-not-current-on-display")
    renderer = r.get("gl_renderer")
    gate(isinstance(renderer, str) and bool(renderer.strip()), "renderer-missing")
    if isinstance(renderer, str):
        gate(not SOFTWARE.search(renderer), "software-GL-renderer")
    gst = r.get("gst") or {}
    gate(gst.get("gl_context_display") == display and
         gst.get("gl_context_current") is True, "gst-gl-context-mismatch")
    factories = gst.get("factories") or []
    gate(isinstance(factories, list) and
         {"glupload", "glcolorconvert", "gldownload"}.issubset(set(map(str, factories))),
         "gst-gl-factories-missing")
    samples = r.get("samples")
    if not isinstance(samples, list) or len(samples) < 2:
        return errors + ["insufficient-frame-samples"]
    gate(len(samples) <= 120, "unbounded-frame-samples")
    try:
        points = [(float(s["elapsed_s"]), int(s["decoded"]), int(s["presented"])) for s in samples]
        gate(all(0 <= t <= 120 and d >= 0 and p >= 0 for t, d, p in points),
             "invalid-frame-counters")
        gate(all(b[0] > a[0] and b[1] >= a[1] and b[2] >= a[2]
                 for a, b in zip(points, points[1:])), "nonmonotonic-samples")
        gate(points[-1][0] - points[0][0] <= 60, "sample-window-too-long")
        gate(points[-1][1] > points[0][1], "stagnant-decoded-frames")
        gate(points[-1][2] > points[0][2], "stagnant-presented-frames")
    except (KeyError, TypeError, ValueError, OverflowError):
        errors.append("invalid-frame-samples")
    return errors

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.receipt.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("root must be object")
        errors = verify(data)
    except (OSError, ValueError) as exc:
        errors = ["invalid-receipt:" + str(exc)]
    print(json.dumps({"ok": not errors, "failures": errors}, sort_keys=True))
    return int(bool(errors))

if __name__ == "__main__":
    raise SystemExit(main())
