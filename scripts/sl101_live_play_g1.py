#!/usr/bin/env python3
"""Fail-closed G1 evidence verifier. Does not manufacture a Play action or run a device."""
import argparse
import json
from pathlib import Path


class EvidenceFailure(ValueError):
    pass


def require(ok, reason):
    if not ok:
        raise EvidenceFailure(reason)


def verify(records):
    require(len(records) == 60, "expected_60_one_hz_receipts")
    required = ("t_monotonic", "media_time", "presented_frames", "pixel_sha256",
                "candidate_pid", "sway_pid", "wayvnc_pid", "release", "play_event",
                "play_source", "uri", "capture_origin", "media_origin")
    for i, item in enumerate(records):
        require(isinstance(item, dict) and all(k in item for k in required),
                "missing_fields_at_%d" % i)
        require(item["uri"].startswith("https://www.tagesschau.de/"),
                "not_actual_tagesschau_page")
        require(item["capture_origin"] == "independent-grim" and
                item["media_origin"] == "webprocess-dom", "unproven_origin")
        require(item["play_source"] in ("programmatic", "pointer", "touch", "keyboard"),
                "unlabelled_play_source")
        require(type(item["play_event"]) is bool, "invalid_play_event")
        require(type(item["t_monotonic"]) in (int, float) and
                type(item["media_time"]) in (int, float) and
                type(item["presented_frames"]) is int, "invalid_numeric_telemetry")
        require(len(item["pixel_sha256"]) == 64 and
                all(c in "0123456789abcdef" for c in item["pixel_sha256"]),
                "invalid_frame_hash")
        for k in ("candidate_pid", "sway_pid", "wayvnc_pid"):
            require(type(item[k]) is int and item[k] > 0, "invalid_pid")
    first = records[0]
    require(any(r["play_event"] for r in records), "missing_actual_play")
    require(all(r["candidate_pid"] == first["candidate_pid"] and
                r["sway_pid"] == first["sway_pid"] and
                r["wayvnc_pid"] == first["wayvnc_pid"] and
                r["release"] == first["release"] for r in records),
            "session_or_release_changed")
    for a, b in zip(records, records[1:]):
        delta = b["t_monotonic"] - a["t_monotonic"]
        require(0.75 <= delta <= 1.25, "not_one_hz")
        require(b["media_time"] >= a["media_time"], "media_time_reversed")
        require(b["presented_frames"] >= a["presented_frames"], "frames_reversed")
    require(records[-1]["media_time"] - first["media_time"] >= 40,
            "frozen_media_clock")
    require(records[-1]["presented_frames"] > first["presented_frames"],
            "frozen_decoded_frames")
    require(len({r["pixel_sha256"] for r in records}) >= 3,
            "frozen_compositor_pixels")
    return {"verdict": "RECEIPTS_CONSISTENT_UNATTESTED",
            "samples": 60, "duration": records[-1]["t_monotonic"] - first["t_monotonic"],
            "play_source": next(r["play_source"] for r in records if r["play_event"]),
            "unique_compositor_hashes": len({r["pixel_sha256"] for r in records})}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("jsonl", type=Path)
    args = parser.parse_args()
    try:
        rows = [json.loads(line) for line in args.jsonl.read_text().splitlines() if line]
        print(json.dumps(verify(rows), sort_keys=True))
    except (EvidenceFailure, ValueError, OSError) as exc:
        print(json.dumps({"verdict": "FAIL", "reason": str(exc)}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
