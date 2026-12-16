#!/usr/bin/env python3
"""Fail-closed browser runtime closure gate for ordinary ARMv7 release packages.

This verifies a producer's immutable inventory; it does not itself qualify
WebKit sandbox operation, dynamic dlopen coverage or real-device pixels.
"""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROLES = {"engine", "webprocess", "networkprocess", "gpuprocess",
         "bwrap", "xdg-dbus-proxy", "loader", "library", "module",
         "resource"}
EXECUTABLE_ROLES = {"engine", "webprocess", "networkprocess", "gpuprocess",
                    "bwrap", "xdg-dbus-proxy", "loader"}
ELF_ROLES = EXECUTABLE_ROLES | {"library", "module"}
REQUIRED = EXECUTABLE_ROLES - {"gpuprocess"}  # GPUProcess may be disabled at build time.
PROCESS_NAMES = {"webprocess": "WPEWebProcess",
                 "networkprocess": "WPENetworkProcess",
                 "gpuprocess": "WPEGPUProcess"}
TARGETS = {
    "armv7-unknown-linux-musleabihf": "musl",
    "armv7-unknown-linux-gnueabihf": "glibc",
}
SHA = re.compile(r"[0-9a-f]{40}\Z")
DIGEST = re.compile(r"[0-9a-f]{64}\Z")


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


# ELF attributes alone cannot certify the Tegra 2 register file. LLVM and
# hand-written assembly can emit d16-d31 despite a VFPv3-D16 attribute.
UPPER_VFP = re.compile(r"(?:^|[\s,{])d(?:1[6-9]|2[0-9]|3[01])(?=[^a-zA-Z0-9_]|$)", re.I)
NEON_Q = re.compile(r"(?:^|[\s,{])q[0-9]+(?=[^a-zA-Z0-9_]|$)", re.I)
FORBIDDEN_OPCODE = re.compile(
    r"\b(?:sdiv|udiv|vld[1-4]|vst[1-4]|vdup|vext|vtbl|vtbx|"
    r"vzip|vuzp|vtrn|vrev(?:16|32|64)?|vswp|vq[a-z0-9.]+)\b", re.I
)


def verify_decoded_isa(disassembly):
    """Reject incompatible decoded ARM/Thumb instructions and register usage."""
    require(not UPPER_VFP.search(disassembly),
            "upper VFP register d16-d31 detected")
    require(not NEON_Q.search(disassembly),
            "NEON q-register detected")
    require(not FORBIDDEN_OPCODE.search(disassembly),
            "forbidden ARM/NEON/hardware-division instruction detected")


def verify_dynamic_abi(dynamic, abi):
    """Reject libc-family mixing even for shared objects without PT_INTERP."""
    needed = re.findall(r"Shared library: \[([^\]]+)\]", dynamic)
    if abi == "musl":
        require(not any(name in ("libc.so.6", "ld-linux-armhf.so.3", "libm.so.6",
                                     "libresolv.so.2", "libutil.so.1", "libanl.so.1",
                                     "libnsl.so.1") or
                        name.startswith(("libc-2.", "ld-linux", "libpthread.so.0",
                                         "libdl.so.2", "librt.so.1")) for name in needed),
                "glibc dependency in musl runtime")
    else:
        require(not any(name.startswith(("libc.musl-", "ld-musl-")) for name in needed),
                "musl dependency in glibc runtime")


def inspect_elf(path, abi):
    """Production inspector: verify ELF target, loader and basic ISA attributes."""
    def readelf(*options):
        return subprocess.run(["readelf", *options, str(path)], check=True,
                              capture_output=True, text=True, timeout=30).stdout

    header = readelf("-h")
    require("ELF32" in header and "ARM" in header and "hard-float ABI" in header,
            f"non-ARMv7 hardfloat ELF: {path}")
    attrs = readelf("-A")
    require("Tag_ABI_VFP_args: VFP registers" in attrs and
            "Tag_FP_arch: VFPv3-D16" in attrs and
            not re.search(r"NEON|Advanced_SIMD", attrs, re.I), f"wrong ARM ISA: {path}")
    program = readelf("-l")
    if "INTERP" in program:
        expected = "/lib/ld-musl-armhf.so.1" if abi == "musl" else "/lib/ld-linux-armhf.so.3"
        require(expected in program, f"wrong ELF interpreter: {path}")
    dynamic = readelf("-d")
    require("NEEDED" in dynamic or "There is no dynamic section" in dynamic,
            f"unreadable DT_NEEDED closure: {path}")
    verify_dynamic_abi(dynamic, abi)
    disassembly = subprocess.run(["llvm-objdump", "-d", str(path)], check=True,
                                 capture_output=True, text=True, timeout=60).stdout
    verify_decoded_isa(disassembly)
    return set(re.findall(r"Shared library: \\[([^\\]]+)\\]", dynamic))


def verify_needed_closure(dependencies, entries):
    """Check every decoded DT_NEEDED name against the private file inventory.

    This is a conservative static name-resolution check, not a substitute for
    the independently observed loader/dlopen and WebProcess startup receipts.
    """
    libraries = {PurePosixPath(entry["path"]).name for entry in entries
                 if entry["role"] in {"library", "module", "loader"}}
    for path, needed in dependencies.items():
        missing = sorted(needed - libraries)
        require(not missing, f"missing private DT_NEEDED closure for {path}: {', '.join(missing)}")


QUALIFICATIONS = {"sandbox", "instruction_closure", "dlopen_closure", "webprocess", "review"}
RECEIPT_SCHEMA = "nuraloumi-browser-qualification-receipt-v1"


def verify_receipt(receipt, manifest, *, allow_fixture=False):
    """Check receipt binding, not the authenticity of its issuer.

    The producer must obtain its receipt from independently trusted custody
    and pin its digest; the package workflow pins the resulting manifest.
    The receipt format does not turn a self-reported PASS into an observation.
    """
    require(isinstance(receipt, dict), "missing sandbox qualification receipt")
    require(set(receipt) == {"schema", "kind", "source_sha", "producer_revision",
                            "target", "abi", "qualification", "files",
                            "sandbox_startup"}, "invalid qualification receipt fields")
    require(receipt["schema"] == RECEIPT_SCHEMA, "invalid qualification receipt schema")
    require(receipt["kind"] == "observed" or
            (allow_fixture and receipt["kind"] == "fixture"),
            "fixture or unobserved qualification receipt forbidden")
    require(receipt["source_sha"] == manifest["source_sha"] and
            receipt["producer_revision"] == manifest["producer_revision"],
            "qualification receipt source mismatch")
    require(receipt["target"] == manifest["target"] and receipt["abi"] == manifest["abi"],
            "qualification receipt target ABI mismatch")
    require(receipt["qualification"] == manifest["qualification"],
            "qualification receipt results mismatch")
    require(receipt["files"] == manifest["files"], "qualification receipt inventory mismatch")
    startup = receipt["sandbox_startup"]
    require(isinstance(startup, dict) and
            set(startup) == {"sandbox_enabled", "webprocess_started", "log_sha256"} and
            startup["sandbox_enabled"] is True and startup["webprocess_started"] is True and
            isinstance(startup["log_sha256"], str) and DIGEST.fullmatch(startup["log_sha256"]),
            "missing sandbox-enabled startup receipt evidence")


def verify_producer_inventory(root, manifest, expected=None):
    """Check receipt-owned profile metadata and exact producer ELF identity.

    This binds a profile to bytes, not a new media or startup observation.
    """
    entries = manifest["files"]
    resource = next((e for e in entries if e["path"] == "producer-capabilities.txt"), None)
    if resource is None and expected is None:
        return
    require(resource is not None and resource["role"] == "resource",
            "missing receipt-bound producer capability inventory")
    path = root / "producer-capabilities.txt"
    require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 8192,
            "invalid producer capability inventory")
    raw = path.read_bytes()
    if expected is not None:
        require(raw == Path(expected).read_bytes(), "producer capability inventory mismatch")
    values = {}
    for line in raw.decode("ascii").splitlines():
        key, sep, value = line.partition("=")
        require(sep and key and key not in values and value, "malformed producer capability inventory")
        values[key] = value
    require(values.get("schema") == "nuraloumi-wpe-producer-capabilities-v1" and
            values.get("source_sha") == manifest["source_sha"] and
            values.get("target") == manifest["target"], "producer capability source/target mismatch")
    profile = values.get("producer_profile")
    require(profile in {"browser-only", "sl101-media"}, "invalid producer profile")
    if manifest["abi"] == "musl":
        feature = "ON" if profile == "sl101-media" else "OFF"
        for key in ("cmake_media", "ENABLE_VIDEO", "ENABLE_WEB_AUDIO",
                    "USE_GSTREAMER", "USE_GSTREAMER_GL"):
            require(values.get(key) == feature, "producer capability/profile mismatch: " + key)
        gbm = values.get("cmake_gbm")
        require(gbm in {"ON", "OFF"} and (feature == "ON" or gbm == "OFF"),
                "invalid producer GBM policy")
        for key in ("USE_GBM", "USE_LIBDRM"):
            require(values.get(key) == gbm, "producer capability/profile mismatch: " + key)
        require(values.get("upstream") == "2.54.2", "wrong musl WPE version")
    else:
        require(values.get("upstream") == "2.54.0-2" and all(
            values.get(k) == "ON" for k in ("linked_gstreamer", "linked_gstgl", "linked_gbm", "linked_libdrm")),
            "wrong pinned Debian WPE linkage or version")
        require(values.get("factory_inventory") == "UNOBSERVED_CROSS_SDK",
                "unexpected Debian factory claim")
    for role, key in (("engine", "engine_sha256"), ("webprocess", "webprocess_sha256"),
                      ("networkprocess", "networkprocess_sha256"), ("library", "webkit_sha256")):
        digest = values.get(key, "")
        require(DIGEST.fullmatch(digest) and any(
            e["role"] == role and e["sha256"] == digest and
            (role != "library" or PurePosixPath(e["path"]).name.startswith("libWPEWebKit-2.0.so"))
            for e in entries), "producer ELF identity mismatch: " + role)


def verify(root, source_sha, target, producer_revision, inspector=inspect_elf, *, allow_fixture=False):
    root = Path(root)
    require(target in TARGETS and isinstance(source_sha, str) and SHA.fullmatch(source_sha) and
            isinstance(producer_revision, str) and SHA.fullmatch(producer_revision),
            "invalid target or pinned SHA")
    require(root.is_dir() and not root.is_symlink(), "missing runtime directory")
    document = root / "runtime.json"
    require(document.is_file() and not document.is_symlink(), "missing runtime.json")
    manifest = json.loads(document.read_text())
    require(isinstance(manifest, dict), "invalid runtime document")
    require("qualification_receipt" in manifest, "missing sandbox qualification receipt")
    require(set(manifest) == {"schema", "source_sha", "producer_revision", "target", "abi", "qualification", "files", "qualification_receipt"},
            "runtime schema fields incomplete or unexpected")
    require(manifest["schema"] == "nuraloumi-browser-runtime-v1", "wrong runtime schema")
    require(manifest["source_sha"] == source_sha and
            manifest["producer_revision"] == producer_revision,
            "wrong browser source or producer revision")
    require(manifest["target"] == target and manifest["abi"] == TARGETS[target],
            "wrong browser target ABI")
    qualification = manifest["qualification"]
    require(isinstance(qualification, dict) and
            set(qualification) == QUALIFICATIONS and
            all(value == "PASS" for value in qualification.values()),
            "browser runtime qualifications missing or not PASS")
    entries = manifest["files"]
    require(isinstance(entries, list) and entries, "empty browser runtime")
    seen, roles, processes = set(), set(), {}
    elf_files = []
    for entry in entries:
        require(isinstance(entry, dict) and set(entry) == {"path", "sha256", "role"},
                "invalid browser file entry")
        name, digest, role = entry["path"], entry["sha256"], entry["role"]
        require(isinstance(name, str) and isinstance(digest, str),
                "invalid browser path/digest type")
        path = PurePosixPath(name)
        require(name and not path.is_absolute() and path.as_posix() == name and
                all(part not in (".", "..") for part in name.split("/")) and
                name not in seen and role in ROLES and DIGEST.fullmatch(digest),
                "unsafe or duplicate browser path/role/hash")
        seen.add(name)
        roles.add(role)
        if role in PROCESS_NAMES:
            require(name.endswith("/" + PROCESS_NAMES[role]) and role not in processes,
                    f"invalid or duplicate {role} executable")
            processes[role] = path.parent
        file = root.joinpath(*path.parts)
        require(file.is_file() and not file.is_symlink() and
                all(not parent.is_symlink() for parent in file.parents if parent != root),
                f"missing regular browser file: {name}")
        with file.open("rb") as stream:
            actual_digest = hashlib.file_digest(stream, "sha256").hexdigest()
        require(actual_digest == digest, f"browser SHA256 mismatch: {name}")
        if role in EXECUTABLE_ROLES:
            require(bool(file.stat().st_mode & 0o111),
                    f"browser process or loader is not executable: {name}")
        elif role == "resource":
            require(not (file.stat().st_mode & 0o111),
                    f"browser resource must not be executable: {name}")
        if role in ELF_ROLES:
            elf_files.append(file)
    require(REQUIRED <= roles and {"library", "module"} <= roles,
            "missing engine, WPE processes, sandbox helper, loader, library or dlopen module")
    require(any(e["role"] == "engine" and e["path"] == "nurabrowser-core" for e in entries),
            "engine must have stable nurabrowser-core location")
    require(len(set(processes.values())) == 1,
            "WPE process executables must share the compiled libexec directory")
    all_paths = list(root.rglob("*"))
    require(all(not path.is_symlink() for path in all_paths),
            "symlink in browser runtime tree")
    actual = {str(p.relative_to(root)) for p in all_paths if p.is_file()}
    require(actual == seen | {"runtime.json"}, "unlisted, missing or partial browser runtime")
    verify_receipt(manifest["qualification_receipt"], manifest, allow_fixture=allow_fixture)
    verify_producer_inventory(root, manifest)
    # Reject corrupt inventories and explicitly labelled fixtures before invoking
    # the potentially expensive disassembler on any runtime payload.
    dependencies = {}
    for file in elf_files:
        needed = inspector(file, TARGETS[target])
        if needed is None and allow_fixture:
            continue  # Unit-test-only synthetic inspector.
        require(isinstance(needed, set), "ELF inspector did not return DT_NEEDED inventory")
        dependencies[file.relative_to(root).as_posix()] = needed
    verify_needed_closure(dependencies, entries)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--source-sha", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--producer-revision", required=True)
    args = parser.parse_args()
    try:
        verify(args.root, args.source_sha, args.target, args.producer_revision)
    except (ValueError, OSError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        parser.exit(1, f"BROWSER_RUNTIME=FAIL: {exc}\n")
    print("BROWSER_RUNTIME=PASS (static package contract only; device qualification separate)")


if __name__ == "__main__":
    main()
