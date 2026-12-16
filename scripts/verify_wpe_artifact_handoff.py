#!/usr/bin/env python3
"""Verify the immutable CI artifact handoff, independently of ELF qualification.

This deliberately does not infer media readiness from provenance alone.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re

SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")


def verify(receipt: dict, artifact: Path, expected_sha: str) -> list[str]:
    errors = []
    if not SHA.fullmatch(expected_sha):
        errors.append("invalid-expected-source-sha")
    if receipt.get("source_sha") != expected_sha:
        errors.append("wrong-source-sha")
    if receipt.get("target") != "armv7-linux-musleabihf":
        errors.append("wrong-target-abi")
    if receipt.get("wpe_version") != "2.54.2":
        errors.append("wrong-wpe-version")
    if receipt.get("ci_run_id") != 46192624297:
        errors.append("wrong-ci-run")
    if receipt.get("artifact_id") != 15287407665:
        errors.append("wrong-artifact-id")
    if not artifact.is_file():
        errors.append("artifact-missing")
    else:
        with artifact.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if not DIGEST.fullmatch(str(receipt.get("artifact_sha256", ""))):
            errors.append("digest-missing-or-invalid")
        elif digest != receipt["artifact_sha256"]:
            errors.append("digest-mismatch")
        if artifact.stat().st_size != receipt.get("artifact_size"):
            errors.append("size-mismatch")
    # A successful handoff is NOT an ELF, GStreamer or device qualification.
    return errors


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--receipt", type=Path, required=True)
    p.add_argument("--artifact", type=Path, required=True)
    p.add_argument("--expected-source-sha", required=True)
    args = p.parse_args()
    try:
        receipt = json.loads(args.receipt.read_text())
        if not isinstance(receipt, dict):
            raise ValueError("receipt is not an object")
        errors = verify(receipt, args.artifact, args.expected_source_sha)
    except (OSError, ValueError) as e:
        errors = [f"receipt-unreadable:{e}"]
    print(json.dumps({"handoff_verified": not errors, "media_qualified": False,
                      "errors": errors}, sort_keys=True))
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
