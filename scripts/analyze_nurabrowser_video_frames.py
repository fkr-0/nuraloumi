#!/usr/bin/env python3
"""Inspect real compositor PNGs *within* a known video rectangle.

Whole-output hashes can change because of a clock or cursor while the video
rectangle stays black. This host-side diagnostic never starts a browser or
touches the device. ROI coordinates must be checked against the actual page;
its result is not a physical-playback attestation.

Example:
    python3 scripts/analyze_nurabrowser_video_frames.py \
      --roi 100,150,640,360 --expected-frames 60 evidence/frame-*.png
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics

try:
    from PIL import Image, ImageChops, UnidentifiedImageError
except ImportError as exc:
    raise SystemExit("Pillow is required for host-side PNG pixel analysis") from exc


def parse_roi(value: str) -> tuple[int, int, int, int]:
    try:
        numbers = tuple(int(part) for part in value.split(","))
    except ValueError as exc:
        raise ValueError("ROI must be x,y,width,height integers") from exc
    if len(numbers) != 4 or min(numbers) < 0 or numbers[2] <= 0 or numbers[3] <= 0:
        raise ValueError("ROI must have x,y >= 0 and width,height > 0")
    return numbers


def analyze(paths: list[Path], roi: tuple[int, int, int, int], *,
            expected_frames: int = 60, black_threshold: int = 20,
            motion_threshold: int = 12, min_motion_fraction: float = 0.005,
            min_nonblack_samples: int = 3, min_moving_pairs: int = 2) -> dict:
    if len(paths) != expected_frames or expected_frames < 3:
        raise ValueError(f"expected_{expected_frames}_png_frames")
    if not 0 <= black_threshold <= 255 or not 0 <= motion_threshold <= 255:
        raise ValueError("thresholds must be 0..255")
    if not 0 < min_motion_fraction <= 1 or min_nonblack_samples < 1 or min_moving_pairs < 1:
        raise ValueError("invalid activity thresholds")
    x, y, width, height = roi
    samples = []
    previous = None
    dimensions = None
    area = width * height
    for index, path in enumerate(paths):
        try:
            with Image.open(path) as opened:
                if opened.format != "PNG":
                    raise ValueError(f"non_png_frame:{index}")
                size = opened.size
                if dimensions is None:
                    dimensions = size
                if size != dimensions or x + width > size[0] or y + height > size[1]:
                    raise ValueError(f"video_roi_out_of_bounds_or_output_resized:{index}")
                region = opened.crop((x, y, x + width, y + height)).convert("RGB")
        except (OSError, UnidentifiedImageError) as exc:
            raise ValueError(f"unreadable_png_frame:{index}") from exc
        luminance = region.convert("L").histogram()
        nonblack = 1 - sum(luminance[:black_threshold + 1]) / area
        motion = None
        if previous is not None:
            difference = ImageChops.difference(previous, region).convert("L").histogram()
            motion = sum(difference[motion_threshold + 1:]) / area
        samples.append({
            "index": index,
            "file": str(path),
            "png_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "roi_sha256": hashlib.sha256(region.tobytes()).hexdigest(),
            "nonblack_fraction": round(nonblack, 6),
            "motion_fraction_from_previous": round(motion, 6) if motion is not None else None,
        })
        previous = region
    visible = sum(row["nonblack_fraction"] > 0.02 for row in samples)
    moving = sum((row["motion_fraction_from_previous"] or 0) >= min_motion_fraction
                 for row in samples)
    unique = len({row["roi_sha256"] for row in samples})
    active = (visible >= min_nonblack_samples and moving >= min_moving_pairs and unique >= 3)
    return {
        "verdict": "ROI_ACTIVITY_OBSERVED_UNATTESTED" if active else "BLACK_OR_STATIC_VIDEO_ROI",
        "frames": len(samples),
        "output_dimensions": list(dimensions),
        "video_roi": list(roi),
        "nonblack_samples": visible,
        "moving_pairs": moving,
        "unique_video_roi_hashes": unique,
        "median_nonblack_fraction": round(statistics.median(r["nonblack_fraction"] for r in samples), 6),
        "max_motion_fraction": max((r["motion_fraction_from_previous"] or 0) for r in samples),
        "samples": samples,
        "caveat": "ROI must be independently identified as the displayed video; PNGs need device provenance",
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roi", required=True, help="Video rectangle x,y,width,height in output pixels")
    parser.add_argument("--expected-frames", type=int, default=60)
    parser.add_argument("frames", type=Path, nargs="+", help="Time-ordered compositor PNGs")
    args = parser.parse_args()
    try:
        result = analyze(args.frames, parse_roi(args.roi), expected_frames=args.expected_frames)
    except ValueError as exc:
        print(json.dumps({"verdict": "INVALID_EVIDENCE", "reason": str(exc)}))
        return 2
    print(json.dumps(result, sort_keys=True))
    return 0 if result["verdict"] == "ROI_ACTIVITY_OBSERVED_UNATTESTED" else 1


if __name__ == "__main__":
    raise SystemExit(main())
