#!/usr/bin/env python3
"""Offline Soie-only candidate; never executes target binaries or installs packages."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import shutil
import subprocess
import sys
import tarfile
import tempfile

CONTRACT = Path(__file__).resolve().parents[1] / "packaging/soie-armhf/contract.json"
SHA = re.compile(r"[0-9a-f]{64}")
VERSION = re.compile(r"[0-9][A-Za-z0-9.+:~\-]*")
PACKAGE = re.compile(r"[a-z0-9][a-z0-9+.-]+")
SONAME = re.compile(r"[A-Za-z0-9_+.-]+\.so(?:\.[0-9]+)*")
LOADER = "ld-linux-armhf.so.3"
DOC = "usr/share/doc/nuraloumi-soie"
MAX = 128 * 1024 * 1024
MAX_ARCHIVE = 512 * 1024 * 1024


class Hold(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise Hold(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def filehash(path):
    require(path.is_file() and not path.is_symlink(), f"missing regular file: {path.name}")
    require(path.stat().st_size <= MAX_ARCHIVE, f"input too large: {path.name}")
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def checked(path, expected):
    require(isinstance(expected, str) and SHA.fullmatch(expected), "invalid SHA-256 pin")
    require(filehash(path) == expected, f"hash mismatch: {path.name}")
    return path


def json_load(data):
    def pairs(items):
        result = {}
        for k, v in items:
            require(k not in result, f"duplicate JSON key: {k}")
            result[k] = v
        return result
    return json.loads(data, object_pairs_hook=pairs)


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT, timeout=60,
                                   env={**os.environ, "LC_ALL": "C"}).decode().strip()


def tar_member(archive, name):
    """Read exact regular member, never extract or follow tar links."""
    with tarfile.open(archive, "r:*") as t:
        members = [m for m in t if m.name in (name, "./" + name)]
        require(len(members) == 1, f"missing/duplicate sealed member: {name}")
        m = members[0]
        require(m.isfile() and 0 < m.size <= MAX, f"unsafe sealed member: {name}")
        return t.extractfile(m).read()


def audit_armhf(path, executable):
    hdr = run("readelf", "-hW", str(path))
    attrs = run("readelf", "-AW", str(path))
    prog = run("readelf", "-lW", str(path))
    require(re.search(r"Class:\s+ELF32", hdr) and
            re.search(r"Data:.*little endian", hdr) and
            re.search(r"Machine:\s+ARM\s*$", hdr, re.M) and
            "Version5 EABI" in hdr and "hard-float ABI" in hdr,
            f"not Debian ARM EABI5 hardfloat: {path.name}")
    require(re.search(r"Tag_CPU_arch:\s+v7\s*$", attrs, re.M) and
            re.search(r"Tag_ABI_VFP_args:\s+VFP registers\s*$", attrs, re.M) and
            re.search(r"Tag_FP_arch:\s+VFPv3-D16\s*$", attrs, re.M) and
            "Tag_Advanced_SIMD_arch" not in attrs,
            f"not ARMv7 VFPv3-D16/no-NEON attributes: {path.name}")
    interp = re.findall(r"Requesting program interpreter: ([^\]]+)", prog)
    require(interp == (["/lib/" + LOADER] if executable else []),
            f"wrong interpreter: {path.name}")


def audit_elf(path, executable):
    audit_armhf(path, executable)
    dyn = run("readelf", "-dW", str(path))
    needed = re.findall(r"\(NEEDED\).*?\[([^\]]+)\]", dyn)
    require((needed or not executable) and len(needed) == len(set(needed)) and
            all(SONAME.fullmatch(x) for x in needed),
            f"invalid DT_NEEDED: {path.name}")
    sonames = re.findall(r"\(SONAME\).*?\[([^\]]+)\]", dyn)
    require(sonames == ([] if executable else [path.name]), f"wrong SONAME: {path.name}")
    paths = re.findall(r"\((?:RPATH|RUNPATH)\).*?\[([^\]]+)\]", dyn)
    allowed = "$ORIGIN/lib" if executable else "$ORIGIN"
    require(paths in ([], [allowed]), f"unbounded loader search path: {path.name}; exact relocated ABI evidence required")
    require("(TEXTREL)" not in dyn, f"text relocations: {path.name}")
    return needed, paths


def pins(policy, store):
    missing, found = [], {}
    for key, (sha, filename) in policy["sealed"].items():
        try:
            found[key] = checked(store / sha / filename, sha)
        except (Hold, OSError) as exc:
            missing.append(f"{key}: {exc}")
    return found, missing


def receipt(policy, inputs, pin):
    require(pin, "independently reviewed linked-target receipt SHA-256 required")
    rpath = checked(inputs / "target-receipt.json", pin)
    require(rpath.stat().st_size <= 1024 * 1024, "receipt too large")
    r = json_load(rpath.read_bytes())
    require(set(r) == {"schema", "status", "profile", "source", "sealed", "observations",
                       "version", "base_version", "engine_sha256", "target_evidence_sha256",
                       "base_deb_sha256", "chrome_sha256", "private", "proofs", "system", "system_data"},
            "unknown or missing linked receipt fields")
    require(r["schema"] == "nuraloumi-soie-linked-target-v1" and r["status"] == "qualified",
            "S3 linked target not qualified")
    require(r["profile"] == policy["profile"] and r["source"] == policy["source"] and
            r["sealed"] == policy["sealed"], "wrong target/source/evidence identity")
    expected = {"linked_armhf": True, "no_neon_d32": True,
                "ordinary_env_clear_launch": True, "loader_closure": True,
                "chrome_rpc_wayland": True, "generic_x86_independence": True,
                "wpe_default_unchanged": True, "s1_s4_image_review": True,
                "javascript": False, "downloads": False, "external_modules": False}
    require(r["observations"] == expected and
            all(type(v) is bool for v in r["observations"].values()),
            "missing or incompatible linked-target observations")
    evidence = checked(inputs / "target-evidence.tar", r["target_evidence_sha256"])
    proofs = r["proofs"]
    require(isinstance(proofs, dict) and set(proofs) == set(policy["required_proofs"]),
            "missing linked-target proof inventory")
    for name in policy["required_proofs"]:
        require(digest(tar_member(evidence, name)) == proofs[name], f"proof hash mismatch: {name}")
    require(VERSION.fullmatch(r["base_version"]) and VERSION.fullmatch(r["version"]),
            "invalid Debian version")
    engine = checked(inputs / "nurasoie-core", r["engine_sha256"])
    require(0 < engine.stat().st_size <= MAX, "invalid engine size")
    checked(inputs / "nuraloumi-base.deb", r["base_deb_sha256"])
    require(SHA.fullmatch(r["chrome_sha256"]), "invalid chrome SHA-256")
    return r


def payload(policy, r, inputs, sealed):
    engine = inputs / "nurasoie-core"
    require(engine.stat().st_size <= MAX, "invalid engine size")
    data = {policy["engine_path"]: engine.read_bytes()}
    require(0 < len(data[policy["engine_path"]]) <= MAX, "invalid engine size")
    require(digest(data[policy["engine_path"]]) == r["engine_sha256"], "engine changed")
    private = r["private"]
    require(isinstance(private, dict) and set(private) <= set(policy["private_libraries"]),
            "private library outside Soie allowlist")
    root = str(Path(policy["engine_path"]).parent)
    for name, sha in private.items():
        src = "usr/lib/nurasoie-d16/" + policy["private_libraries"][name]
        blob = tar_member(sealed["runtime"], src)
        require(digest(blob) == sha, f"private library hash mismatch: {name}")
        data[root + "/lib/" + name] = blob
    for name, source in (
        ("copyright", "usr/share/licenses/soie/LICENSE"),
        ("AUTHORS", "usr/share/licenses/soie/AUTHORS"),
        ("webp-COPYING", "usr/share/licenses/nurasoie-webp/COPYING"),
    ):
        data[DOC + "/" + name] = tar_member(sealed["runtime"], source)
    data[DOC + "/NuraLoumi-LICENSE"] = (CONTRACT.parents[2] / "LICENSE").read_bytes()
    return data


def closure(policy, r, data):
    """Recheck packaged ELF edges; system edges are from independently reviewed target evidence."""
    root = str(Path(policy["engine_path"]).parent)
    system = r["system"]
    private = r["private"]
    require(isinstance(system, dict) and len(system) <= 256 and not set(system) & set(private),
            "ambiguous or excessive system closure")
    require(not set(system) & set(policy["private_libraries"]),
            "stock WebP/sharpyuv cannot substitute for D16 libraries")
    deps = {"nuraloumi": r["base_version"]}
    edges = {}
    for name, entry in system.items():
        require(SONAME.fullmatch(name) and SHA.fullmatch(entry["sha256"]) and
                PACKAGE.fullmatch(entry["package"]) and VERSION.fullmatch(entry["version"]) and
                entry["architecture"] == "armhf",
                "invalid system closure identity")
        locations = {f"/lib/arm-linux-gnueabihf/{name}", f"/usr/lib/arm-linux-gnueabihf/{name}"}
        if name == LOADER:
            locations.add("/lib/" + LOADER)
        require(entry["resolved_path"] in locations, "unbounded system loader path")
        pkg, ver = entry["package"], entry["version"]
        require(pkg not in (policy["package"], "nuraloumi"), "invalid system dependency")
        require(deps.setdefault(pkg, ver) == ver, "inconsistent dependency versions")
        needed = entry["needed"]
        require(isinstance(needed, list) and all(SONAME.fullmatch(n) for n in needed),
                "invalid system closure edges")
        edges[name] = needed
    # Non-ELF runtime inputs (fonts, keymaps, CA data, etc.) are recorded
    # by the target reviewer; only conventional system paths are admitted.
    resources = r["system_data"]
    require(isinstance(resources, dict) and len(resources) <= 1024, "invalid runtime data inventory")
    for path, entry in resources.items():
        require(path.startswith(("/usr/share/", "/etc/ssl/certs/", "/etc/fonts/", "/usr/lib/locale/"))
                and re.fullmatch(r"/[A-Za-z0-9_+./@~\-]+", path)
                and all(part not in ("", ".", "..") for part in path[1:].split("/")),
                "unbounded runtime data path")
        require(SHA.fullmatch(entry["sha256"]) and PACKAGE.fullmatch(entry["package"]) and
                VERSION.fullmatch(entry["version"]) and entry["architecture"] in ("armhf", "all"),
                "invalid runtime data identity")
        pkg, ver = entry["package"], entry["version"]
        require(pkg not in (policy["package"], "nuraloumi"), "invalid runtime data dependency")
        require(deps.setdefault(pkg, ver) == ver, "inconsistent dependency versions")
    with tempfile.TemporaryDirectory(prefix="soie-elf-") as tmp:
        tmp = Path(tmp)
        for name in ["nurasoie-core", *sorted(private)]:
            main = name == "nurasoie-core"
            p = tmp / name
            p.write_bytes(data[policy["engine_path"] if main else root + "/lib/" + name])
            needed, paths = audit_elf(p, main)
            if main and private:
                require(paths == ["$ORIGIN/lib"], "private D16 libraries not reachable with cleared env")
            if not main and set(needed) & set(private):
                require(paths == ["$ORIGIN"], "private transitive dependency lacks scoped RUNPATH")
            edges[name] = needed + ([LOADER] if main else [])
    reachable, todo = set(), ["nurasoie-core"]
    while todo:
        n = todo.pop()
        if n in reachable:
            continue
        require(n in edges, f"unresolved target dependency: {n}")
        reachable.add(n)
        todo.extend(edges[n])
    require(reachable == set(edges), "unreferenced closure member")
    # DT_RUNPATH is non-transitive. Do not rely on the engine RUNPATH to
    # satisfy a system DSO loading a private library. Require a reviewed
    # engine directly loading every such private SONAME as well.
    for name in system:
        require((set(edges[name]) & set(private)) <= set(edges["nurasoie-core"]),
                "system DSO requires private library not directly loaded by engine")
    require(LOADER in system and system[LOADER]["package"] == "libc6", "untrusted loader package")
    return ", ".join(f"{p} (= {v})" for p, v in sorted(deps.items()))


def fields(deb, *names):
    return [run("dpkg-deb", "--field", str(deb), n) for n in names]


def deb_tar(deb, control=False):
    """Bounded subprocess, in-memory tar inspection, never install/extract to host."""
    flag = "--ctrl-tarfile" if control else "--fsys-tarfile"
    with tempfile.TemporaryFile() as f:
        def limit_output():
            resource.setrlimit(resource.RLIMIT_FSIZE, (MAX_ARCHIVE, MAX_ARCHIVE))
        subprocess.run(["dpkg-deb", flag, str(deb)], stdout=f, check=True, timeout=60,
                       preexec_fn=limit_output)
        require(f.tell() <= MAX_ARCHIVE, "package tar too large")
        f.seek(0)
        with tarfile.open(fileobj=f, mode="r:") as t:
            yield from ((m, t.extractfile(m).read() if m.isfile() and m.size <= MAX else None)
                        for m in t)


def normalized(m):
    name = m.name.removeprefix("./").rstrip("/")
    if name == ".":
        name = ""
    require(not name.startswith("/") and all(x not in ("", ".", "..") for x in name.split("/"))
            if name else m.isdir(), "unsafe package path")
    return name


def audit_base(deb, r, policy):
    require(fields(deb, "Package", "Architecture", "Version") ==
            ["nuraloumi", "armhf", r["base_version"]], "wrong rollback/base package identity")
    seen = set()
    chrome = False
    root = str(Path(policy["engine_path"]).parent)
    ancestors = {str(p) for dest in (root, DOC) for p in Path(dest).parents} - {"."}
    for m, blob in deb_tar(deb):
        name = normalized(m)
        require(name not in seen, "duplicate base member")
        seen.add(name)
        require(name != root and not name.startswith(root + "/") and
                name != DOC and not name.startswith(DOC + "/"), "base owns Soie path")
        if name in ancestors:
            require(m.isdir() and m.uid == m.gid == 0 and not m.mode & 0o022,
                    "untrusted shared base directory")
        if name == "usr/bin/nuraloumi-browser":
            require(m.isfile() and m.uid == m.gid == 0 and m.mode == 0o755 and
                    blob is not None and digest(blob) == r["chrome_sha256"],
                    "base browser differs from linked qualification")
            with tempfile.TemporaryDirectory(prefix="soie-chrome-") as tmp:
                path = Path(tmp) / "nuraloumi-browser"
                path.write_bytes(blob)
                audit_armhf(path, True)
            chrome = True
    require(chrome, "base browser absent")
    checked(deb, r["base_deb_sha256"])


def validate_payload(data, policy):
    root = str(Path(policy["engine_path"]).parent)
    allowed = {policy["engine_path"], *[root + "/lib/" + n for n in policy["private_libraries"]],
               *[DOC + "/" + n for n in ("copyright", "AUTHORS", "webp-COPYING",
                                           "NuraLoumi-LICENSE", "candidate.json")]}
    require(policy["engine_path"] in data and set(data) <= allowed and
            all(isinstance(b, bytes) and 0 < len(b) <= MAX for b in data.values()) and
            sum(map(len, data.values())) <= MAX_ARCHIVE, "out-of-scope package payload")


def candidate_control(policy, r, depends):
    return (
        f'Package: {policy["package"]}\nVersion: {r["version"]}\nArchitecture: armhf\n'
        f'Depends: {depends}\nSection: utils\nPriority: optional\n'
        'Maintainer: NuraLoumi maintainers <26308101+fkr-0@users.noreply.github.com>\n'
        'Description: Optional NuraSoie engine for NuraLoumi\n'
        ' Explicit Soie backend; no default selection or maintainer scripts.\n').encode()


def audit_candidate(deb, data, policy, r, depends):
    validate_payload(data, policy)
    require(fields(deb, "Package", "Architecture", "Version", "Depends") ==
            [policy["package"], "armhf", r["version"], depends], "wrong candidate metadata")
    seen = set()
    dirs = {str(p) for name in data for p in Path(name).parents} - {"."}
    for m, blob in deb_tar(deb):
        name = normalized(m)
        require(name not in seen and m.uid == m.gid == 0, "duplicate or non-root package member")
        seen.add(name)
        if m.isdir():
            require(name in dirs | {""} and m.mode == 0o755, "unsafe package directory")
        else:
            mode = 0o755 if name == policy["engine_path"] else 0o644
            require(m.isfile() and name in data and m.mode == mode and blob == data[name],
                    f"unsafe or unexpected payload: {name}")
    require(set(data) <= seen, "missing payload")
    control = set()
    for m, blob in deb_tar(deb, control=True):
        name = normalized(m)
        require(name not in control and m.uid == m.gid == 0 and
                ((name == "" and m.isdir() and m.mode == 0o755) or
                 (name == "control" and m.isfile() and m.mode == 0o644)),
                "unexpected control member/maintainer hook")
        if name == "control":
            require(blob == candidate_control(policy, r, depends), "unexpected control fields")
        control.add(name)
    require("control" in control, "missing control")


def build(out, data, policy, r, depends):
    validate_payload(data, policy)
    out.mkdir(parents=True, exist_ok=True)
    name = f'{policy["package"]}_{r["version"].replace(":", "%3a")}_armhf.deb'
    dest = out / name
    require(not dest.exists() and not dest.is_symlink(), "candidate already exists")
    with tempfile.TemporaryDirectory(prefix=".soie-", dir=out) as tmp:
        tmp = Path(tmp)
        pkg = tmp / "pkg"
        for name, blob in data.items():
            p = pkg / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(blob)
            p.chmod(0o755 if name == policy["engine_path"] else 0o644)
        control = pkg / "DEBIAN/control"
        control.parent.mkdir()
        control.write_bytes(candidate_control(policy, r, depends))
        control.chmod(0o644)
        for d in [pkg, *[p for p in pkg.rglob("*") if p.is_dir()]]:
            d.chmod(0o755)
        candidate = tmp / "candidate.deb"
        env = {**os.environ, "LC_ALL": "C", "SOURCE_DATE_EPOCH": "0"}
        subprocess.run(["dpkg-deb", "--root-owner-group", "--uniform-compression",
                        "-Zxz", "-z6", "--threads-max=1", "--build", str(pkg), str(candidate)],
                       env=env, timeout=120, check=True)
        audit_candidate(candidate, data, policy, r, depends)
        # No overwrite even if another process created the destination.
        os.link(candidate, dest)
    return {"file": dest.name, "sha256": filehash(dest)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["plan", "build"])
    parser.add_argument("--store", type=Path, required=True, help="sealed SHA-256 store")
    parser.add_argument("--inputs", type=Path, required=True, help="linked qualification inputs")
    parser.add_argument("--receipt-sha256", help="independently reviewed receipt digest; never derive from unreviewed inputs")
    parser.add_argument("--out", type=Path, help="new candidate output directory (build only)")
    a = parser.parse_args()
    policy = json_load(CONTRACT.read_bytes())
    sealed, missing = pins(policy, a.store)
    result = {"status": "HOLD", "profile": policy["profile"],
              "verified_sealed": sorted(sealed), "deployment": "NOT_AUTHORIZED",
              "default_backend": "wpe", "selected_backend": "soie",
              "missing": missing,
              "candidate_package": policy["package"],
              "rollback_design": {"remove_only": policy["package"], "backend": "wpe",
                                  "keep_base_and_profiles": True, "executed": False},
              "required_linked_inputs": ["independently reviewed target-receipt.json SHA-256",
                                          "target-evidence.tar: linked armhf ordinary launch and review",
                                          "nurasoie-core: exact linked ARMv7 glibc executable",
                                          "nuraloumi-base.deb: exact S2-compatible chrome and rollback base"]}
    have_dpkg = bool(shutil.which("dpkg-deb"))
    have_readelf = bool(shutil.which("readelf"))
    if not have_dpkg:
        missing.append("host dpkg-deb required; no installation attempted")
    if not have_readelf:
        missing.append("host readelf required")
    for name in ("target-receipt.json", "target-evidence.tar", "nurasoie-core", "nuraloumi-base.deb"):
        p = a.inputs / name
        if not p.is_file() or p.is_symlink():
            missing.append(f"linked input missing: {name}")
    try:
        r = receipt(policy, a.inputs, a.receipt_sha256)
        if len(sealed) == len(policy["sealed"]) and have_readelf:
            data = payload(policy, r, a.inputs, sealed)
            depends = closure(policy, r, data)
            result["elf_closure_verified"] = True
        if have_dpkg:
            audit_base(a.inputs / "nuraloumi-base.deb", r, policy)
            result["base_inspected"] = True
        if not missing:
            manifest = {"contract": policy, "receipt": r,
                        "receipt_sha256": a.receipt_sha256, "depends": depends,
                        "payload_sha256": {p: digest(b) for p, b in sorted(data.items())}}
            data[DOC + "/candidate.json"] = (json.dumps(manifest, sort_keys=True, indent=2) + "\n").encode()
            result.update(status="READY_LOCAL_BUILD", depends=depends,
                          payload=sorted(data), rollback={
                              "action": "remove only nuraloumi-soie (operator-owned; not executed)",
                              "base_version": r["base_version"],
                              "base_deb_sha256": r["base_deb_sha256"],
                              "backend": "wpe", "preserve_profiles": True})
            if a.action == "build":
                require(a.out is not None, "build requires --out")
                result["candidate"] = build(a.out, data, policy, r, depends)
                result["status"] = "BUILT_INSPECTED_NOT_DEPLOYED"
    except (Hold, KeyError, TypeError, ValueError, AttributeError, OSError, tarfile.TarError,
            subprocess.SubprocessError) as exc:
        missing.append(str(exc))
        result["status"] = "HOLD"
    print(json.dumps(result, sort_keys=True, indent=2))
    return 2 if result["status"] == "HOLD" else 0


if __name__ == "__main__":
    sys.exit(main())
