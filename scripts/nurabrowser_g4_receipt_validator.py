#!/usr/bin/env python3
"""Fail-closed G4 provenance gate for physical WPE -> Wayland -> Sway receipts.

Does not produce or attest receipts. A passing manifest requires independently
captured source and compositor records with explicit buffer/commit correlation.
"""
import argparse
import json
import re
from pathlib import Path

SHA = re.compile(r"^[a-f0-9]{64}$")


def validate(data):
    errors = []
    if data.get("origin") != "physical":
        errors.append("origin must be physical")
    if data.get("source_probe") != "gstgl_fbo_glReadPixels_full_roi":
        errors.append("actual GstGL source full ROI probe missing")
    if data.get("display_probe") != "sway_compositor_roi_capture":
        errors.append("independent Sway compositor ROI missing")
    if data.get("renderer", "").lower() in ("", "llvmpipe", "softpipe", "software"):
        errors.append("hardware GL identity missing")
    if not data.get("device_run_id") or not data.get("candidate_sha256"):
        errors.append("run/candidate identity missing")
    if not SHA.fullmatch(str(data.get("candidate_sha256", ""))):
        errors.append("invalid candidate SHA256")
    sources = data.get("source", [])
    displays = data.get("display", [])
    if not isinstance(sources, list) or not isinstance(displays, list) or len(sources) < 3 or len(displays) < 3:
        return {"result": "INSUFFICIENT", "errors": errors + ["three records per boundary required"]}
    by_key = {}
    for i, item in enumerate(sources):
        try:
            key = (item["pid"], item["window_id"], item["frame_nonce"])
            if key in by_key:
                errors.append("duplicate source frame identity")
            by_key[key] = item
            for required in ("fbo", "roi_sha256", "nonblack_pixels", "monotonic_ns",
                             "buffer_id", "format", "modifier", "stride", "fence_id",
                             "commit_id", "release_ns", "renderer"):
                if item.get(required) is None:
                    errors.append(f"source {i}: missing {required}")
            if not SHA.fullmatch(str(item["roi_sha256"])):
                errors.append(f"source {i}: invalid ROI hash")
            if item["release_ns"] < item["monotonic_ns"]:
                errors.append(f"source {i}: release before source")
        except (KeyError, TypeError, ValueError):
            errors.append(f"source {i}: malformed identity/timestamps")
    matched = []
    for i, item in enumerate(displays):
        try:
            key = (item["source_pid"], item["window_id"], item["frame_nonce"])
            src = by_key.get(key)
            if src is None:
                errors.append(f"display {i}: orphan frame")
                continue
            if item["buffer_id"] != src["buffer_id"] or item["commit_id"] != src["commit_id"]:
                errors.append(f"display {i}: buffer/commit mismatch")
            if not SHA.fullmatch(str(item["roi_sha256"])):
                errors.append(f"display {i}: invalid ROI hash")
            if not (src["monotonic_ns"] <= item["monotonic_ns"] <= src["release_ns"]):
                errors.append(f"display {i}: impossible timeline")
            if not item.get("sway_pid") or item.get("capture_owner") != "sway":
                errors.append(f"display {i}: no compositor ownership")
            matched.append((src, item))
        except (KeyError, TypeError, ValueError):
            errors.append(f"display {i}: malformed observation")
    if len(matched) < 3:
        errors.append("fewer than three correlated frames")
    if errors:
        return {"result": "INSUFFICIENT", "errors": sorted(set(errors))}
    src_hash = {s["roi_sha256"] for s, _ in matched}
    dst_hash = {d["roi_sha256"] for _, d in matched}
    if not any(s["nonblack_pixels"] > 0 for s, _ in matched):
        result = "SOURCE_BLACK"
    elif all(d["nonblack_pixels"] == 0 for _, d in matched):
        result = "PRESENTATION_BLACK"
    elif len(src_hash) > 1 and len(dst_hash) > 1 and all(
        s["nonblack_pixels"] > 0 and d["nonblack_pixels"] > 0 for s, d in matched
    ):
        result = "CORRELATED_ANIMATION"
    else:
        result = "INCONCLUSIVE"
    return {"result": result, "matched_frames": len(matched)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    args = parser.parse_args()
    result = validate(json.loads(args.manifest.read_text()))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["result"] == "CORRELATED_ANIMATION" else 1)


if __name__ == "__main__":
    main()
