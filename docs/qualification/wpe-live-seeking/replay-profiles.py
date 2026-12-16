#!/usr/bin/env python3
"""Run inside Docker; selectively extract exact release sources and replay all profiles."""
import ast
import hashlib
import itertools
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys
import tarfile
import tempfile

repo = Path(__file__).resolve().parents[3]
archive = Path(sys.argv[1])
expected = "f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56"
def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()
assert sha(archive) == expected
producer = repo / "scripts/patch_wpe_egl_bootstrap.py"
patches = sorted((repo / "patches/wpewebkit-2.54.2").glob("000*.patch"))
assert len(patches) == 4
members = {p.name: set(re.findall(r"^\+\+\+ b/(Source/[^\n]+)$", p.read_text(), re.M)) for p in patches}
assert all(members.values())
wanted = set.union(*members.values())
wanted |= {n.args[0].value for n in ast.walk(ast.parse(producer.read_text()))
           if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
           and n.func.id == "Path" and n.args and isinstance(n.args[0], ast.Constant)
           and isinstance(n.args[0].value, str) and n.args[0].value.startswith("Source/")}
def snapshot(root):
    return {str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()}
def run(args, **kw):
    return subprocess.run(list(map(str, args)), check=True, capture_output=True, text=True, timeout=60, **kw)
with tempfile.TemporaryDirectory() as td:
    raw = Path(td) / "raw"
    raw.mkdir()
    seen = set()
    total = 0
    with tarfile.open(archive, "r|xz") as tar:
        for m in tar:
            name = m.name.removeprefix("wpewebkit-2.54.2/")
            if name not in wanted:
                continue
            assert m.isfile() and name not in seen and m.size < 2 * 1024**2
            total += m.size
            assert total < 16 * 1024**2
            dest = raw / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(tar.extractfile(m).read())
            seen.add(name)
    assert seen == wanted, wanted - seen
    print(f"archive {expected}; {len(seen)} members, {total} bytes", flush=True)
    apply = runpy.run_path(str(producer))["apply"]
    assert apply(raw)
    baseline = snapshot(raw)
    assert not apply(raw) and snapshot(raw) == baseline
    profile = repo / "scripts/wpe-source-profile.sh"
    for depth, live, jit in itertools.product("01", repeat=3):
        flags = (depth, live, jit, "1")
        selected = [p for p, flag in zip(patches, flags) if flag == "1"]
        env = dict(os.environ, CI_WPE_DEPTH_PATCH=depth, CI_WPE_LIVE_PATCH=live, CI_WPE_BASELINE_JIT=jit)
        root = Path(td) / "profile"
        shutil.copytree(raw, root)
        plan = run(["sh", profile, "plan", repo], env=env).stdout
        assert [x.split()[0].removeprefix("patch=") for x in plan.splitlines() if x.startswith("patch=")] == [p.name for p in selected]
        assert run(["sh", profile, "apply", repo, root], env=env).stdout == plan
        applied = snapshot(root)
        assert set(applied) == set(baseline)
        assert {k for k in baseline if baseline[k] != applied[k]} == set.union(*(members[p.name] for p in selected))
        repeat = subprocess.run(["sh", str(profile), "apply", str(repo), str(root)], env=env, capture_output=True, timeout=60)
        assert repeat.returncode != 0 and snapshot(root) == applied
        for p in reversed(selected):
            for mode in (["--dry-run"], []):
                run(["patch", "-d", root, "-p1", "--reverse", "--batch", "--fuzz=0", *mode, "-i", p])
        assert snapshot(root) == baseline
        shutil.rmtree(root)
        print(f"profile {depth}{live}{jit}: exact changed paths, repeat rejection, reverse hashes PASS", flush=True)
    # Optional bounded source audit directory for the two exact media files.
    if len(sys.argv) > 2:
        out = Path(sys.argv[2])
        out.mkdir(exist_ok=True)
        for name in sorted(members[patches[1].name]):
            shutil.copyfile(raw / name, out / Path(name).name)
