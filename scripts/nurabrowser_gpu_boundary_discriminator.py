#!/usr/bin/env python3
"""Classify *attested* source-FBO versus compositor-ROI evidence.

This is an evidence consistency checker, not a GPU attestor. Input JSON
must come from independent source glReadPixels and Sway capture probes.
Never feed it decode callbacks or extrapolated screenshots.
"""
import argparse
import json
from pathlib import Path


def classify(receipt):
    source = receipt.get("source", [])
    display = receipt.get("display", [])
    if len(source) < 3 or len(display) < 3:
        return {"result": "INSUFFICIENT", "reason": "at least three independent samples per boundary required"}
    if receipt.get("source_probe") != "glReadPixels" or receipt.get("display_probe") != "sway_roi_capture":
        return {"result": "INSUFFICIENT", "reason": "source and compositor provenance missing"}
    if receipt.get("renderer", "").lower() in ("", "softpipe", "llvmpipe", "software"):
        return {"result": "NON_GPU", "reason": "hardware renderer unverified"}
    try:
        for series in (source, display):
            times = [float(item["monotonic_seconds"]) for item in series]
            if any(b <= a for a, b in zip(times, times[1:])):
                raise ValueError("sample times must increase")
        src_nonblack = [int(item["nonblack_pixels"]) > 0 for item in source]
        dst_nonblack = [int(item["nonblack_pixels"]) > 0 for item in display]
        src_hashes = {item["roi_sha256"] for item in source}
        dst_hashes = {item["roi_sha256"] for item in display}
    except (KeyError, TypeError, ValueError) as exc:
        return {"result": "INSUFFICIENT", "reason": f"invalid observation: {exc}"}
    if not any(src_nonblack):
        return {"result": "SOURCE_BLACK", "reason": "GPU source readback black"}
    if all(src_nonblack) and not any(dst_nonblack):
        return {"result": "IMPORT_OR_PRESENTATION_BLACK", "reason": "source color lost before compositor ROI"}
    if all(src_nonblack) and all(dst_nonblack) and len(src_hashes) > 1 and len(dst_hashes) > 1:
        return {"result": "BOTH_ANIMATED", "reason": "both boundaries vary; frame-level correlation still required"}
    return {"result": "INCONCLUSIVE", "reason": "partial, static or inconsistent observations"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipt", type=Path)
    args = parser.parse_args()
    result = classify(json.loads(args.receipt.read_text()))
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["result"] == "BOTH_ANIMATED" else 1)


if __name__ == "__main__":
    main()
