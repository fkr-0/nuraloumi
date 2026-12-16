#!/usr/bin/env python3
"""Fail-closed evaluator of SL101 compositor-visible per-frame receipts.

Input CSV has monotonic_seconds, video_roi_sha256, gpu_renderer, buffer_type,
source_page and session_id. Each row MUST correspond to an independent
compositor-presented video frame, not decoded frames, callback counts, or a
periodically captured whole-desktop screenshot. An observer has to establish
that provenance separately; this tool cannot attest capture provenance.
"""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path


def evaluate(rows, seconds=60):
    if not rows:
        return {"pass": False, "reason": "no presentation receipts"}
    try:
        stamps = [float(r["monotonic_seconds"]) for r in rows]
        fields = ["gpu_renderer", "buffer_type", "source_page", "session_id"]
        identities = {field: {r[field] for r in rows} for field in fields}
        roi = [r["video_roi_sha256"] for r in rows]
    except (KeyError, TypeError, ValueError) as exc:
        return {"pass": False, "reason": f"invalid receipt: {exc}"}
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        return {"pass": False, "reason": "nonmonotonic or duplicate receipt times"}
    duration = stamps[-1] - stamps[0]
    bins = Counter(int(t - stamps[0]) for t in stamps if t - stamps[0] < seconds)
    counts = [bins[i] for i in range(seconds)]
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    moving = sum(a != b for a, b in zip(roi, roi[1:]))
    gpu = len(identities["gpu_renderer"]) == 1 and not any(
        token in next(iter(identities["gpu_renderer"])).lower()
        for token in ("softpipe", "llvmpipe", "software", "pixman")
    )
    dmabuf = identities["buffer_type"] == {"dmabuf"}
    page = identities["source_page"] == {"https://www.tagesschau.de/multimedia/livestreams/livestream1"}
    stable = len(identities["session_id"]) == 1 and "" not in identities["session_id"]
    rolling_min = min(sum(counts[i:i + 5]) / 5 for i in range(seconds - 4))
    result = {
        "duration_seconds": round(duration, 3),
        "average_presented_fps": round(sum(counts) / seconds, 3),
        "minimum_rolling_5s_fps": round(rolling_min, 3),
        "longest_receipt_gap_seconds": round(max(gaps, default=duration), 3),
        "distinct_adjacent_roi_changes": moving,
        "one_second_presented_counts": counts,
        "gpu_identified": gpu,
        "dmabuf_identified": dmabuf,
        "original_page_identified": page,
        "stable_session": stable,
    }
    result["pass"] = all((duration >= seconds, sum(counts) / seconds >= 20,
                          rolling_min >= 15, max(gaps, default=duration) <= 1,
                          moving >= 20 * seconds, gpu, dmabuf, page, stable))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("receipts", type=Path)
    parser.add_argument("--seconds", type=int, choices=(60, 1800), default=60)
    args = parser.parse_args()
    with args.receipts.open(newline="") as stream:
        result = evaluate(list(csv.DictReader(stream)), args.seconds)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["pass"] else 1)


if __name__ == "__main__":
    main()
