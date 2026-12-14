#!/usr/bin/env python3
"""Mode-preserving transport for immutable browser runtime files.

Actions upload/download does not retain Unix mode bits. Transfer a plain tar
containing exactly the listed regular files, plus a pinned runtime.json
sidecar for package admission. Never extract links or special files.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import tarfile
import tempfile

if __package__:
    from .verify_nurabrowser_runtime import DIGEST, TARGETS, require, verify_receipt
else:
    from verify_nurabrowser_runtime import DIGEST, TARGETS, require, verify_receipt


def inventory(entries):
    require(isinstance(entries, list) and entries, "missing runtime inventory")
    result = {}
    for entry in entries:
        require(isinstance(entry, dict), "invalid runtime inventory entry")
        name, digest = entry.get("path"), entry.get("sha256")
        require(isinstance(name, str) and name and
                isinstance(digest, str) and DIGEST.fullmatch(digest),
                "invalid runtime inventory path or hash")
        path = PurePosixPath(name)
        require(not path.is_absolute() and path.as_posix() == name and
                all(part not in ("", ".", "..") for part in name.split("/")) and
                name not in result and name != "runtime.json",
                "unsafe or duplicate runtime archive path")
        result[name] = digest
    return result


def file_hash(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def extract_exact(archive, dest, expected):
    """Extract only the admitted inventory into an empty private directory."""
    archive, dest = Path(archive), Path(dest)
    require(archive.is_file() and not archive.is_symlink(), "missing runtime.tar")
    require(dest.is_dir() and not any(dest.iterdir()), "runtime extraction destination not empty")
    seen = set()
    with tarfile.open(archive, "r:") as tar:
        for member in tar:
            name = member.name
            require(name in expected and name not in seen,
                    f"unlisted or duplicate runtime archive member: {name}")
            require(member.isfile() and not member.issparse() and
                    not member.mode & ~0o777,
                    f"unsafe runtime archive member: {name}")
            path = dest / name
            path.parent.mkdir(parents=True, exist_ok=True)
            source = tar.extractfile(member)
            require(source is not None, f"unreadable runtime archive member: {name}")
            with source, path.open("xb") as output:
                shutil.copyfileobj(source, output, length=1024 * 1024)
            require(file_hash(path) == expected[name],
                    f"runtime archive SHA256 mismatch: {name}")
            path.chmod(member.mode)
            seen.add(name)
    require(seen == set(expected), "missing runtime archive inventory members")


def pack(tree, out):
    tree, out = Path(tree), Path(out)
    require(tree.is_dir() and not tree.is_symlink(), "invalid runtime archive source tree")
    manifest_path = tree / "runtime.json"
    require(manifest_path.is_file() and not manifest_path.is_symlink(), "missing runtime.json")
    manifest = json.loads(manifest_path.read_text())
    entries = inventory(manifest["files"])
    entries["runtime.json"] = file_hash(manifest_path)
    require(not out.exists() and not out.is_symlink(), "runtime archive output already exists")
    with tempfile.TemporaryDirectory(prefix=".runtime-export-", dir=out.parent) as tmp:
        stage = Path(tmp) / "artifact"
        stage.mkdir()
        with tarfile.open(stage / "runtime.tar", "w", dereference=True) as tar:
            for name, digest in sorted(entries.items()):
                path = tree / name
                require(path.is_file() and not path.is_symlink() and
                        all(not parent.is_symlink() for parent in path.parents if parent != tree) and
                        file_hash(path) == digest, f"runtime archive source mismatch: {name}")
                mode = stat.S_IMODE(path.stat().st_mode)
                require(not mode & ~0o777, f"unsafe runtime archive mode: {name}")
                info = tar.gettarinfo(str(path), arcname=name)
                info.uid = info.gid = info.mtime = 0
                info.uname = info.gname = ""
                with path.open("rb") as stream:
                    tar.addfile(info, stream)
        shutil.copyfile(manifest_path, stage / "runtime.json")
        stage.rename(out)


def unpack(artifact, out, manifest_sha, source_sha, target, *, allow_fixture=False):
    artifact, out = Path(artifact), Path(out)
    manifest_path = artifact / "runtime.json"
    require(manifest_path.is_file() and not manifest_path.is_symlink(),
            "missing runtime.json")
    require(DIGEST.fullmatch(manifest_sha) and file_hash(manifest_path) == manifest_sha,
            "runtime manifest SHA256 mismatch")
    manifest = json.loads(manifest_path.read_text())
    require(isinstance(manifest, dict), "invalid runtime manifest")
    require(manifest.get("source_sha") == source_sha and
            manifest.get("producer_revision") == source_sha, "wrong browser source or producer revision")
    require(target in TARGETS and manifest.get("target") == target and
            manifest.get("abi") == TARGETS[target], "wrong browser target ABI")
    verify_receipt(manifest.get("qualification_receipt"), manifest, allow_fixture=allow_fixture)
    entries = inventory(manifest["files"])
    entries["runtime.json"] = manifest_sha
    require(not out.exists() and not out.is_symlink(), "runtime extraction output already exists")
    with tempfile.TemporaryDirectory(prefix=".runtime-import-", dir=out.parent) as tmp:
        stage = Path(tmp) / "runtime"
        stage.mkdir()
        extract_exact(artifact / "runtime.tar", stage, entries)
        stage.rename(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="command", required=True)
    p = subs.add_parser("pack")
    p.add_argument("--tree", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p = subs.add_parser("unpack")
    p.add_argument("--artifact", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    for name in ("manifest-sha256", "source-sha", "target"):
        p.add_argument("--" + name, required=True)
    args = parser.parse_args()
    try:
        if args.command == "pack":
            pack(args.tree, args.out)
        else:
            unpack(args.artifact, args.out, args.manifest_sha256, args.source_sha, args.target)
    except (ValueError, KeyError, TypeError, OSError, tarfile.TarError) as exc:
        parser.exit(1, f"BROWSER_RUNTIME=UNQUALIFIED: {exc}\n")


if __name__ == "__main__":
    main()
