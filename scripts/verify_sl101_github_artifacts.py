#!/usr/bin/env python3
"""Read-only original GitHub API metadata gate; not an ELF or device PASS."""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.request import Request, urlopen

SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"sha256:[0-9a-f]{64}\Z")
WORKFLOWS = {"rust": "CI", "wpe": "NuraBrowser WPE ARMv7 musl candidate"}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def check(sha, rust, wpe, listing, name):
    require(isinstance(sha, str) and SHA.fullmatch(sha), "invalid-sha")
    for lane, run in (("rust", rust), ("wpe", wpe)):
        require(run.get("head_sha") == sha, lane + "-wrong-sha")
        require(run.get("name") == WORKFLOWS[lane], lane + "-wrong-workflow")
        require(run.get("status") == "completed" and run.get("conclusion") == "success",
                lane + "-not-green")
        require(type(run.get("id")) is int and run["id"] > 0, lane + "-invalid-id")
        require(run.get("repository", {}).get("full_name") == "fkr-0/nuraloumi",
                lane + "-wrong-repository")
    require(isinstance(listing.get("artifacts"), list), "missing-artifact-list")
    matches = [a for a in listing["artifacts"] if a.get("name") == name]
    require(len(matches) == 1, "missing-or-duplicate-artifact")
    a = matches[0]
    require(name.endswith("-" + sha), "artifact-not-sha-pinned")
    require("unqualified" not in name.lower(), "unqualified-artifact")
    require(a.get("expired") is False and type(a.get("size_in_bytes")) is int
            and a["size_in_bytes"] > 0, "expired-or-empty-artifact")
    require(a.get("workflow_run", {}).get("id") == wpe["id"] and
            a["workflow_run"].get("head_sha") == sha, "artifact-run-or-sha-mismatch")
    require(isinstance(a.get("digest"), str) and DIGEST.fullmatch(a["digest"]),
            "missing-artifact-digest")
    return {"verdict": "GITHUB_METADATA_CONSISTENT_QUALIFICATION_REQUIRED",
            "source_sha": sha, "rust_run": rust["id"], "wpe_run": wpe["id"],
            "artifact_id": a.get("id"), "artifact_name": name,
            "artifact_digest": a["digest"], "artifact_size": a["size_in_bytes"]}


def fetch(url):
    request = Request(url, headers={"Accept": "application/vnd.github+json",
                                    "User-Agent": "nuraloumi-sl101-readonly-gate"})
    with urlopen(request, timeout=15) as response:
        return json.load(response)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sha", required=True)
    p.add_argument("--rust-run", type=int, required=True)
    p.add_argument("--wpe-run", type=int, required=True)
    p.add_argument("--artifact-name", required=True)
    p.add_argument("--fixture-dir", type=Path)
    args = p.parse_args()
    try:
        if args.fixture_dir:
            rust, wpe, listing = (json.loads((args.fixture_dir / (part + ".json")).read_text())
                                  for part in ("rust", "wpe", "artifacts"))
        else:
            base = "https://api.github.com/repos/fkr-0/nuraloumi/actions"
            rust = fetch(f"{base}/runs/{args.rust_run}")
            wpe = fetch(f"{base}/runs/{args.wpe_run}")
            listing = fetch(f"{base}/runs/{args.wpe_run}/artifacts?per_page=100")
        require(rust.get("id") == args.rust_run and wpe.get("id") == args.wpe_run,
                "requested-run-id-mismatch")
        print(json.dumps(check(args.sha, rust, wpe, listing, args.artifact_name), sort_keys=True))
        return 0
    except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as exc:
        print(json.dumps({"verdict": "REJECT", "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
