#!/usr/bin/env python3
"""Bind a GitHub Actions archive's actual bytes to original run metadata.

This is provenance only: successful output never certifies ELF, media or device.
"""
import argparse
import hashlib
import json
from pathlib import Path
import sys

from scripts.verify_sl101_github_artifacts import check


def verify(sha, rust, wpe, listing, name, archive):
    metadata = check(sha, rust, wpe, listing, name)
    if not archive.is_file():
        raise ValueError("archive-missing")
    if archive.stat().st_size != metadata["artifact_size"]:
        raise ValueError("archive-size-mismatch")
    with archive.open("rb") as stream:
        digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
    if digest != metadata["artifact_digest"]:
        raise ValueError("archive-digest-mismatch")
    return {**metadata, "verdict": "ARCHIVE_BYTES_BOUND_MEDIA_AND_DEVICE_UNQUALIFIED"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--metadata-dir", type=Path, required=True,
                        help="Original GitHub API rust.json, wpe.json, artifacts.json")
    parser.add_argument("--sha", required=True)
    parser.add_argument("--artifact-name", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    try:
        rust, wpe, listing = (json.loads((args.metadata_dir / (part + ".json")).read_text())
                              for part in ("rust", "wpe", "artifacts"))
        result = verify(args.sha, rust, wpe, listing, args.artifact_name, args.archive)
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"verdict": "REJECT", "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
