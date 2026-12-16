#!/usr/bin/env python3
"""Replay the three reviewed downstream proposals without a full WebKit build.

Usage: python3 replay.py /path/to/wpewebkit-2.54.2.tar.xz
       [--docker-image sha256:...] [--source-only]

Only the explicitly selected release source files are streamed into bounded
temporary storage. All C++ harness compilation is performed in Docker, not
on the host. This is source/mock evidence, not native WebKit qualification.
The independently reviewed verifier is a separate required gate.
"""
import argparse
import ast
import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

REPO = Path(__file__).resolve().parents[3]
BASE = "66685ec2729f9363b886487206c4244530a1e902"
ARCHIVE = "f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56"
PRODUCER = "scripts/patch_wpe_egl_bootstrap.py"
TEST = "scripts/test_patch_wpe_egl_bootstrap.py"
LANES = {
    "factory": "e3ca9f5fc4eb3a2a1a2b73ff477f86321e32fc7a",
    "drm": "ddbda818402920275bdfb1d8ef636bb616b71801",
    "pbuffer": "ceb7be48b4de469416ea9e513ccffb79490ab404",
}
EGL = "Source/WebCore/platform/graphics/egl/"
DEFAULT_IMAGE = "sha256:59ad1c5ce0d00512810a28a7c0811c29378603ef7ef897b028c13de7762f126d"


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def snapshot(root):
    return {str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()}


def git(*args):
    return subprocess.check_output(["git", "-C", str(REPO), *args], timeout=30)


def run(args, cwd=None, expected=0, env=None, marker=None, timeout=120):
    result = subprocess.run(
        list(map(str, args)), cwd=cwd, env=env, capture_output=True,
        text=True, timeout=timeout,
    )
    output = result.stdout + result.stderr
    if result.returncode != expected or (marker and marker not in output):
        print(output, end="", file=sys.stderr)
        raise RuntimeError(f"unexpected result {result.returncode} (expected {expected}): {args[0]}")
    return result


def source_paths(script):
    return {
        n.args[0].value for n in ast.walk(ast.parse(script.read_text()))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
        and n.func.id == "Path" and n.args and isinstance(n.args[0], ast.Constant)
        and isinstance(n.args[0].value, str) and n.args[0].value.startswith("Source/")
    }


def export_lane(root, name, rev):
    prefix = f"docs/qualification/wpe-downstream-{name}/"
    for p in git("ls-tree", "-r", "--name-only", rev, prefix).decode().splitlines():
        # Pinned Git evidence; no branch checkout or modification.
        dest = root / p
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(git("show", rev + ":" + p))
    return root / prefix


def source_replay(scratch, archive):
    lanes = {n: export_lane(scratch, n, rev) for n, rev in LANES.items()}
    for n in ("base", "factory", "drm"):
        root = scratch / n
        (root / "scripts").mkdir(parents=True)
        for f in (PRODUCER, TEST):
            (root / f).write_bytes(git("show", BASE + ":" + f))
    assert sha(scratch / "base" / PRODUCER) == "cc170363f1f7a75492844904d966cdb26201bd6e1d28e5b15ad95b35362485a9"
    for n, patches in (
        ("factory", ["producer-edit.patch", "test-edit.patch"]),
        ("drm", ["producer-drm-policy.patch"]),
    ):
        for patch in patches:
            run(["git", "apply", "--check", lanes[n] / patch], cwd=scratch / n)
            run(["git", "apply", lanes[n] / patch], cwd=scratch / n)

    wanted = source_paths(REPO / PRODUCER) | source_paths(scratch / "base" / PRODUCER)
    wanted |= {EGL + n for n in ("GLContext.h", "GLContextWrapper.cpp", "GLContextWrapper.h")}
    # Exact factory archive audit and DRM headers/serialization.
    factory_rows = [line.split() for line in (lanes["factory"] / "source-hashes.txt").read_text().splitlines()[1:]]
    assert all(len(row) == 4 for row in factory_rows)
    wanted |= {row[3] for row in factory_rows}
    drm_manifest = json.loads((lanes["drm"] / "source-manifest.json").read_text())
    assert drm_manifest["archive_sha256"] == ARCHIVE
    wanted |= set(drm_manifest["files"])
    wanted |= {
        "Source/WebKit/UIProcess/glib/DRMMainDevice.h",
        "Source/WebCore/platform/graphics/gbm/DRMDeviceManager.h",
        "Source/WebKit/Shared/gbm/DRMDevice.serialization.in",
    }
    profile_patches = sorted((REPO / "patches/wpewebkit-2.54.2").glob("000*.patch"))
    assert len(profile_patches) == 4
    patch_members = {
        p.name: set(re.findall(r"^\+\+\+ b/(Source/[^\n]+)$", p.read_text(), re.M))
        for p in profile_patches
    }
    for members in patch_members.values():
        assert members
        wanted |= members
    assert len(wanted) <= 64
    raw = scratch / "raw"
    raw.mkdir()
    seen = set()
    total = 0
    prefix = "wpewebkit-2.54.2/"
    with tarfile.open(archive, "r|xz") as tar:
        for member in tar:
            if not member.name.startswith(prefix):
                continue
            name = member.name[len(prefix):]
            if name not in wanted:
                continue
            assert name not in seen and member.isfile() and member.size < 2 * 1024 * 1024, name
            total += member.size
            assert total < 16 * 1024 * 1024
            dest = raw / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(tar.extractfile(member).read())
            seen.add(name)
    assert seen == wanted, wanted - seen
    print(f"Archive pinned; extracted {len(seen)} members, {total} bytes", flush=True)

    for name, script in (
        ("generated", scratch / "base" / PRODUCER),
        ("factory-src", scratch / "factory" / PRODUCER),
        ("drm-src", scratch / "drm" / PRODUCER),
        ("final", REPO / PRODUCER),
    ):
        root = scratch / name
        shutil.copytree(raw, root)
        apply = runpy.run_path(str(script))["apply"]
        assert apply(root)
        before = snapshot(root)
        assert not apply(root) and snapshot(root) == before
    baseline = scratch / "generated"
    final = scratch / "final"
    pbuffer = scratch / "pbuffer-src"
    shutil.copytree(baseline, pbuffer)
    for patch in sorted(lanes["pbuffer"].glob("000*.patch")):
        run(["git", "apply", "--check", patch], cwd=pbuffer)
        run(["git", "apply", patch], cwd=pbuffer)

    # Independent DRM alternative is used only as a comparison tree.
    drm_alt = scratch / "drm-alternative"
    shutil.copytree(baseline, drm_alt)
    run(["git", "apply", "--check", lanes["drm"] / "release-drm-policy.patch"], cwd=drm_alt)
    run(["git", "apply", lanes["drm"] / "release-drm-policy.patch"], cwd=drm_alt)
    assert snapshot(drm_alt) == snapshot(scratch / "drm-src")

    for pristine, generated, candidate, name in factory_rows:
        assert sha(raw / name) == pristine
        assert sha(baseline / name) == generated
        assert sha(scratch / "factory-src" / name) == candidate
    for name, hashes in drm_manifest["files"].items():
        assert sha(raw / name) == hashes["pristine"]
        assert sha(baseline / name) == hashes["generated"]
        assert sha(scratch / "drm-src" / name) == hashes["candidate"]
    pbuffer_hashes = re.findall(r"^changed (Source/\S+) ([a-f0-9]{64}) ([a-f0-9]{64})$", (lanes["pbuffer"] / "replay.log").read_text(), re.M)
    assert len(pbuffer_hashes) == 3
    for name, before, after in pbuffer_hashes:
        assert sha(baseline / name) == before
        assert sha(pbuffer / name) == after

    base_hash = snapshot(baseline)
    final_hash = snapshot(final)
    assert set(base_hash) == set(final_hash)
    delta = {}
    for name in sorted(wanted):
        changes = [(n, sha(scratch / (n + "-src") / name)) for n in LANES
                   if sha(scratch / (n + "-src") / name) != base_hash[name]]
        assert len(changes) <= 1, (name, changes)
        expected = changes[0][1] if changes else base_hash[name]
        if name == "Source/WebCore/platform/graphics/gbm/PlatformDisplayGBM.cpp":
            independent = (scratch / "factory-src" / name).read_bytes()
            old = b"    if (eglGetCurrentContext() != EGL_NO_CONTEXT || GLContext::current()) {"
            new = (b"    // Reject even stale/native-unverified or ANGLE TLS bindings before owning EGL.\n"
                   b"    if (eglGetCurrentContext() != EGL_NO_CONTEXT || GLContext::currentContext()) {")
            assert independent.count(old) == 1
            assert expected == hashlib.sha256(independent).hexdigest()
            expected = hashlib.sha256(independent.replace(old, new)).hexdigest()
        assert final_hash[name] == expected, name
        if changes:
            delta[name] = {"lane": changes[0][0], "before": base_hash[name],
                           "independent": changes[0][1], "after": final_hash[name]}
    assert {n: sum(x["lane"] == n for x in delta.values()) for n in LANES} == {"factory": 2, "drm": 7, "pbuffer": 3}
    print(json.dumps(delta, indent=2, sort_keys=True), flush=True)
    print("Exact independent source hashes; 12 non-overlapping changes; one explicit join-only guard delta; idempotence PASS", flush=True)

    apply = runpy.run_path(str(REPO / PRODUCER))["apply"]
    for lane in LANES:
        changed = [p for p, x in delta.items() if x["lane"] == lane]
        drift = scratch / "drift"
        for state in (raw, final):
            shutil.copytree(state, drift)
            # Corrupt each exact guarded source independently, even after apply.
            for name in changed:
                path = drift / name
                original = path.read_bytes()
                path.write_bytes(b"unexpected source\n")
                before = snapshot(drift)
                try:
                    apply(drift)
                except (ValueError, FileNotFoundError):
                    pass
                else:
                    raise AssertionError((lane, name, "drift accepted"))
                assert snapshot(drift) == before, (lane, name)
                path.write_bytes(original)
            shutil.rmtree(drift)
        omitted = scratch / ("without-" + lane)
        shutil.copytree(final, omitted)
        for name in changed:
            shutil.copyfile(baseline / name, omitted / name)
    without_join = scratch / "without-join-guard"
    shutil.copytree(final, without_join)
    factory_path = "Source/WebCore/platform/graphics/gbm/PlatformDisplayGBM.cpp"
    shutil.copyfile(scratch / "factory-src" / factory_path, without_join / factory_path)
    print("All 12 changed files: pristine and post-apply drift rejected without writes; sibling negatives prepared", flush=True)

    profile = REPO / "scripts/wpe-source-profile.sh"
    for depth, live, jit in itertools.product("01", repeat=3):
        env = dict(os.environ, CI_WPE_DEPTH_PATCH=depth, CI_WPE_LIVE_PATCH=live, CI_WPE_BASELINE_JIT=jit)
        plan = run(["sh", profile, "plan", REPO], env=env).stdout
        assert "runtime_jit_default=OFF\n" in plan
        selected = [p.name for p, flag in zip(profile_patches, (depth, live, jit, "1")) if flag == "1"]
        assert [x.split()[0].removeprefix("patch=") for x in plan.splitlines() if x.startswith("patch=")] == selected
        root = scratch / "profile"
        shutil.copytree(final, root)
        result = run(["sh", profile, "apply", REPO, root], env=env)
        assert result.stdout == plan
        after = snapshot(root)
        assert {n for n in final_hash if after[n] != final_hash[n]} == set().union(*(patch_members[p] for p in selected))
        repeat = subprocess.run(["sh", str(profile), "apply", str(REPO), str(root)], env=env, capture_output=True, timeout=60)
        assert repeat.returncode != 0 and snapshot(root) == after
        shutil.rmtree(root)
        print(f"profile {depth}{live}{jit} exact changed paths and repeat rejection PASS", flush=True)


def docker_tests(scratch, image):
    # No pull, no device mounts, no host network, no host compilation.
    docker = [
        "docker", "run", "--pull", "never", "--rm", "--network", "none",
        "--read-only", "--user", f"{os.getuid()}:{os.getgid()}",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "--pids-limit", "128", "--memory", "1g", "--tmpfs", "/tmp:rw,exec,size=256m",
        "-v", f"{scratch}:/join:ro", "--entrypoint", "python3", image,
    ]
    # Extend only the synthetic factory wrapper API; actual extracted code
    # and the pinned independent proposal remain unchanged.
    mock = scratch / "docs/qualification/wpe-downstream-factory/test-factory.py"
    mock_text = mock.read_text()
    old = "    static GLContext* current(){return tracked;}"
    assert mock_text.count(old) == 1
    mock.write_text(mock_text.replace(old, old + "\n    static GLContext* currentContext(){return tracked;}"))
    shutil.copyfile(Path(__file__).with_name("test-join-startup.py"), scratch / "test-join-startup.py")
    prefix = "/join/docs/qualification/wpe-downstream-"
    cases = [
        ("factory", "test-factory.py", "final", [], 0, "216/216 injected cases passed"),
        ("factory", "test-factory.py", "without-factory", [], 1, "82/216 injected cases passed"),
        ("factory", "test-transport.py", "final", [], 0, "7/7 transport branch cases passed"),
        ("drm", "test-release-drm-policy.py", "final", [], 0, "93/93 policy cases passed; failures=[]"),
        ("drm", "test-release-drm-policy.py", "without-drm", ["--expect-negative"], 0, "49/93 policy cases passed"),
        ("pbuffer", "test-release-pbuffer-policy.py", "final", [], 0, "15/15 policy cases passed"),
        ("pbuffer", "test-release-pbuffer-policy.py", "without-pbuffer", [], 1, "13/15 policy cases passed"),
    ]
    print("Docker image:", image, flush=True)
    for lane, script, source, extras, expected, marker in cases:
        result = run(docker + [prefix + lane + "/" + script, "/join/" + source, *extras],
                     expected=expected, marker=marker, timeout=180)
        if script == "test-transport.py":
            observed = re.findall(r"^([0-9]+/[0-9]+) transport branch cases passed$", result.stdout, re.M)
            assert observed == ["7/7", "6/6", "7/7", "7/7"], observed
            marker = "27/27 transport cases across four profiles"
        print(f"{lane} {source}: {marker}; exit={result.returncode}", flush=True)
    for source, expected, marker in (
        ("final", 0, "5/5 cross-lane startup cases passed"),
        ("without-join-guard", 1, "3/5 cross-lane startup cases passed"),
    ):
        result = run(docker + ["/join/test-join-startup.py", "/join/" + source],
                     expected=expected, marker=marker)
        print(result.stdout.strip(), flush=True)
        print(f"join {source}: exit={result.returncode}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--docker-image", default=DEFAULT_IMAGE)
    parser.add_argument("--source-only", action="store_true")
    args = parser.parse_args()
    assert sha(args.archive) == ARCHIVE, "wrong release archive"
    run([sys.executable, REPO / TEST], marker="Ran 24 tests")
    with tempfile.TemporaryDirectory(prefix="wpe-downstream-join-") as tmp:
        scratch = Path(tmp)
        source_replay(scratch, args.archive)
        if args.source_only:
            print("SOURCE REPLAY PASS; Docker harnesses NOT REQUESTED; native software NOT QUALIFIED")
        else:
            docker_tests(scratch, args.docker_image)
            print("SOURCE + DOCKER MOCK REPLAY PASS; native software NOT QUALIFIED")


if __name__ == "__main__":
    main()
