#!/usr/bin/env python3
"""Offline, fail-closed conjunction of SHA-pinned CI, media and Play evidence.

Input is a reviewable receipt, never a substitute for independently fetching
GitHub's run/artifact metadata and the original device capture files.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

from scripts.sl101_live_play_g1 import verify as verify_play

SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")


def require(ok, why):
    if not ok:
        raise ValueError(why)


def evaluate(receipt, root):
    sha = receipt.get("source_sha")
    require(isinstance(sha, str) and SHA.fullmatch(sha), "invalid-source-sha")
    runs = receipt.get("runs", {})
    for key, name in (("rust", "CI"), ("wpe", "NuraBrowser WPE ARMv7 musl candidate")):
        run = runs.get(key, {})
        require(run.get("headSha") == sha, f"{key}-wrong-sha")
        require(run.get("status") == "completed" and run.get("conclusion") == "success",
                f"{key}-remote-not-green")
        require(run.get("workflowName") == name and type(run.get("id")) is int
                and run["id"] > 0, f"{key}-wrong-workflow-or-id")
    artifact = receipt.get("artifact", {})
    require(artifact.get("run_id") == runs["wpe"]["id"], "artifact-wrong-run")
    require(artifact.get("source_sha") == sha, "artifact-wrong-sha")
    require(isinstance(artifact.get("name"), str) and
            artifact["name"].endswith("-" + sha), "artifact-name-not-sha-pinned")
    require(isinstance(artifact.get("github_digest"), str) and
            DIGEST.fullmatch(artifact["github_digest"]), "missing-github-artifact-digest")
    require(artifact.get("expired") is False, "artifact-expired")
    require(artifact.get("runtime_qualification") == "QUALIFIED", "artifact-unqualified")
    require(artifact.get("abi") == "armv7-musleabihf" and
            artifact.get("vfp") == "VFPv3-D16" and
            artifact.get("neon") is False, "abi-or-neon-mismatch")
    require(artifact.get("loader_closure") == "PASS" and
            artifact.get("plugin_closure") == "PASS" and
            artifact.get("media_decode") == "PASS", "media-closure-incomplete")
    video = receipt.get("video", {})
    require(video.get("source_sha") == sha and
            video.get("artifact_digest") == artifact["github_digest"], "video-provenance-mismatch")
    path = video.get("receipts_path")
    require(isinstance(path, str) and path and not Path(path).is_absolute()
            and ".." not in Path(path).parts, "unsafe-video-path")
    raw = (root / path).read_bytes()
    require(hashlib.sha256(raw).hexdigest() == video.get("receipts_sha256"),
            "video-receipts-digest-mismatch")
    records = [json.loads(line) for line in raw.splitlines() if line.strip()]
    verdict = verify_play(records)
    require(verdict["verdict"] == "RECEIPTS_CONSISTENT_UNATTESTED", "video-not-consistent")
    require(video.get("device_identity_verified") is True and
            video.get("exclusive_session_verified") is True and
            video.get("rollback_verified") is True and
            video.get("resource_thermal_abort_checked") is True,
            "device-safety-or-provenance-unverified")
    # A structurally consistent JSONL is not, by itself, physical proof.
    require(video.get("raw_frame_manifest_verified") is True and
            video.get("process_origin_verified") is True, "independent-device-evidence-missing")
    return {"verdict": "INTEGRATION_RECEIPT_CONSISTENT_REVIEW_REQUIRED",
            "sha": sha, "artifact_digest": artifact["github_digest"],
            "samples": verdict["samples"]}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("receipt", type=Path)
    args = p.parse_args()
    try:
        result = evaluate(json.loads(args.receipt.read_text()), args.receipt.parent)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"verdict": "REJECT", "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
