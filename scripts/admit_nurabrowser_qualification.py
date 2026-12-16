#!/usr/bin/env python3
"""Admit an independently authorized, exact same-source qualification run."""
import argparse
import json
from pathlib import Path
import re

if __package__:
    from .verify_nurabrowser_runtime import SHA, require
else:
    from verify_nurabrowser_runtime import SHA, require

# These workflows build candidates, assemble unqualified images, or consume
# qualified artifacts. They cannot act as the independent qualification issuer.
NOT_ISSUERS = {
    ".github/workflows/nurabrowser-engine-armhf.yml",
    ".github/workflows/nurabrowser-wpe-musl-producer.yml",
    ".github/workflows/sl101-browser-runtime-composition.yml",
    ".github/workflows/sl101-debian-armhf.yml",
    ".github/workflows/sl101-musl-armv7.yml",
}


def admit(run, run_id, repository, workflow, source_sha):
    require(re.fullmatch(r"[1-9][0-9]{0,18}", run_id), "invalid qualification run ID")
    require(SHA.fullmatch(source_sha), "invalid qualification source SHA")
    require(re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", workflow)
            and workflow not in NOT_ISSUERS,
            "no independent qualification workflow authorized")
    require(isinstance(run, dict) and run.get("id") == int(run_id),
            "qualification run identity mismatch")
    head = run.get("head_repository")
    require(isinstance(head, dict) and head.get("full_name") == repository,
            "qualification run not from this repository")
    require(run.get("path") == workflow, "qualification workflow not authorized")
    require(run.get("head_sha") == source_sha, "qualification run source mismatch")
    require(run.get("event") == "workflow_dispatch" and
            run.get("status") == "completed" and run.get("conclusion") == "success",
            "qualification run is not a successful explicit dispatch")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-json", type=Path, required=True)
    for name in ("run-id", "repository", "workflow", "source-sha"):
        parser.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        admit(json.loads(args.run_json.read_text()), args.run_id,
              args.repository, args.workflow, args.source_sha)
    except (ValueError, OSError) as exc:
        parser.exit(1, f"BROWSER_RUNTIME=UNQUALIFIED: {exc}\n")


if __name__ == "__main__":
    main()
