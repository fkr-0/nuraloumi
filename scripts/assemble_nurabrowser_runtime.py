#!/usr/bin/env python3
"""Assemble a receipt-bound runtime from an independently qualified tree.

The caller must establish trusted receipt custody and pin its SHA256 out of
band. No receipt is generated from compiler output or synthetic startup logs.
The CI receipt transport is intentionally separate from this offline adapter.
"""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile

if __package__:
    from .nurabrowser_runtime_archive import extract_exact, inventory
    from .verify_nurabrowser_runtime import (
        DIGEST, TARGETS, inspect_elf, require, verify, verify_receipt, verify_producer_inventory,
    )
else:
    from nurabrowser_runtime_archive import extract_exact, inventory
    from verify_nurabrowser_runtime import (
        DIGEST, TARGETS, inspect_elf, require, verify, verify_receipt, verify_producer_inventory,
    )


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def regular(path, reason):
    require(path.is_file() and not path.is_symlink(), reason)


def assemble(tree, engine, receipt_path, receipt_sha, sandbox_log, out,
             source_sha, target, *, inspector=inspect_elf, allow_fixture=False, producer_inventory=None):
    tree, engine, receipt_path, sandbox_log, out = map(
        Path, (tree, engine, receipt_path, sandbox_log, out))
    regular(receipt_path, "missing sandbox qualification receipt")
    require(DIGEST.fullmatch(receipt_sha), "missing trusted receipt SHA256 pin")
    require(digest(receipt_path) == receipt_sha, "qualification receipt SHA256 mismatch")
    receipt = json.loads(receipt_path.read_text())
    require(isinstance(receipt, dict), "invalid qualification receipt")
    require(receipt.get("kind") == "observed" or
            (allow_fixture and receipt.get("kind") == "fixture"),
            "fixture or unobserved qualification receipt forbidden")
    require(target in TARGETS, "invalid target")
    require(receipt.get("source_sha") == source_sha and
            receipt.get("producer_revision") == source_sha, "qualification receipt source mismatch")
    require(receipt.get("target") == target and receipt.get("abi") == TARGETS[target],
            "qualification receipt target ABI mismatch")
    manifest = {"schema": "nuraloumi-browser-runtime-v1",
                "source_sha": source_sha, "producer_revision": source_sha,
                "target": target, "abi": TARGETS[target],
                "qualification": receipt.get("qualification"),
                "files": receipt.get("files"),
                "qualification_receipt": receipt}
    verify_receipt(receipt, manifest, allow_fixture=allow_fixture)
    regular(sandbox_log, "missing sandbox startup log")
    require(sandbox_log.stat().st_size > 0 and
            digest(sandbox_log) == receipt["sandbox_startup"]["log_sha256"],
            "sandbox startup log SHA256 mismatch or empty log")
    require(tree.is_dir() and not tree.is_symlink(), "missing qualified runtime payload tree")
    require(not (tree / "runtime.json").exists(), "input tree must not contain runtime.json")
    if producer_inventory is not None:
        regular(Path(producer_inventory), "missing producer capability inventory")
        verify_producer_inventory(tree, manifest, expected=producer_inventory)
    regular(engine, "missing freshly built producer engine")
    regular(tree / "nurabrowser-core", "missing qualified engine")
    require(digest(engine) == digest(tree / "nurabrowser-core"),
            "qualified engine differs from freshly built producer engine")
    require(not out.exists() and not out.is_symlink(), "qualified output already exists")
    require(out.parent.is_dir(), "missing output parent")
    require(not out.resolve().is_relative_to(tree.resolve()), "output must be outside input tree")
    for path in tree.rglob("*"):
        require(not path.is_symlink() and (path.is_dir() or path.is_file()),
                f"unsafe runtime payload node: {path}")
    # Publish only after the actual copied bytes pass the consumer verifier.
    with tempfile.TemporaryDirectory(prefix=".runtime-check-", dir=out.parent) as tmp:
        staged = Path(tmp) / "runtime"
        shutil.copytree(tree, staged, symlinks=True)
        (staged / "runtime.json").write_text(json.dumps(manifest, sort_keys=True, indent=2) + "\n")
        verify(staged, source_sha, target, source_sha, inspector=inspector,
               allow_fixture=allow_fixture)
        require(not out.exists() and not out.is_symlink(), "qualified output already exists")
        staged.rename(out)
    return manifest


def assemble_archive(archive, engine, receipt_path, receipt_sha, sandbox_log, out,
                     source_sha, target, *, producer_inventory=None):
    # Admit the pinned receipt before extracting any externally transported bytes.
    receipt_path, out = Path(receipt_path), Path(out)
    regular(receipt_path, "missing sandbox qualification receipt")
    require(DIGEST.fullmatch(receipt_sha) and digest(receipt_path) == receipt_sha,
            "qualification receipt SHA256 mismatch or missing trusted pin")
    receipt = json.loads(receipt_path.read_text())
    require(isinstance(receipt, dict) and receipt.get("kind") == "observed",
            "fixture or unobserved qualification receipt forbidden")
    require(receipt.get("source_sha") == source_sha and
            receipt.get("producer_revision") == source_sha, "qualification receipt source mismatch")
    require(target in TARGETS and receipt.get("target") == target and
            receipt.get("abi") == TARGETS[target], "qualification receipt target ABI mismatch")
    with tempfile.TemporaryDirectory(prefix=".qualification-input-", dir=out.parent) as tmp:
        tree = Path(tmp) / "runtime"
        tree.mkdir()
        extract_exact(archive, tree, inventory(receipt.get("files")))
        return assemble(tree, engine, receipt_path, receipt_sha, sandbox_log, out,
                        source_sha, target, producer_inventory=producer_inventory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--tree", type=Path)
    source.add_argument("--tree-archive", type=Path)
    for name in ("engine", "receipt", "sandbox-log", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    for name in ("receipt-sha256", "source-sha", "target"):
        parser.add_argument("--" + name, required=True)
    parser.add_argument("--producer-inventory", type=Path)
    args = parser.parse_args()
    try:
        action = assemble if args.tree is not None else assemble_archive
        action(args.tree or args.tree_archive, args.engine, args.receipt, args.receipt_sha256,
               args.sandbox_log, args.out, args.source_sha, args.target,
               producer_inventory=args.producer_inventory)
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError, tarfile.TarError) as exc:
        parser.exit(1, f"BROWSER_RUNTIME=UNQUALIFIED: {exc}\n")
    print("BROWSER_RUNTIME=PASS (trusted receipt input and static verification; no new startup claim)")


if __name__ == "__main__":
    main()
