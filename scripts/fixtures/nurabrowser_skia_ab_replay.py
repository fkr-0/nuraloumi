#!/usr/bin/env python3
"""Replay retained captures, no device access; distinguish visibility from pixel correctness."""
import argparse
import collections
import hashlib
import json
from pathlib import Path
import re
import tarfile
import unittest
from urllib.parse import unquote

TOGGLE = b"--setenv WEBKIT_USE_SKIA_FOR_COMPOSITION 0 "
PINS = ("source", "producer_manifest", "original_archive", "parent_manifest",
        "member_manifest", "archive", "fixture", "webprocess", "webkit", "mesa", "observer", "files")
PREFIX = "evidence/grate/"
WINDOW = slice(300, 1100)
GL_LUMINANCE = 0x1909

def require(condition, reason):
    if not condition:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def file_sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def guard_check(a, b):
    require(TOGGLE not in a and b.count(TOGGLE) == 1 and b.replace(TOGGLE, b"", 1) == a,
            "launcher differs beyond sole explicit composition toggle")

def classify(frame):
    require(len(frame) % 3 == 0 and frame, "invalid RGB data")
    n = len(frame) // 3
    return sum(max(frame[i:i+3]) <= 8 for i in range(0, len(frame), 3)) * 100 >= 95 * n

def read_arm(path):
    inputs = json.loads((path / "inputs.json").read_text())
    require(file_sha(path / "clip.mp4") == inputs["fixture"], "fixture hash mismatch")
    require(file_sha(path / "payload.tar.gz") == inputs["archive"], "runtime archive hash mismatch")
    with tarfile.open(path / "payload.tar.gz", "r:gz") as payload:
        for key, member in {
            "webkit": "root/usr/lib/libWPEWebKit-2.0.so.1",
            "webprocess": "root/usr/libexec/nuraloumi/browser/libexec/WPEWebProcess",
            "mesa": "root/opt/grate/lib/libgallium-25.0.7.so",
        }.items():
            with payload.extractfile(member) as f:
                require(hashlib.file_digest(f, "sha256").hexdigest() == inputs[key], key + " ELF hash mismatch")
    ref = json.loads((path / "source-reference.json").read_text())
    require(file_sha(path / "source-reference.rgb24") == ref["sha256"], "reference hash mismatch")
    require((path / "source-reference.rgb24").stat().st_size == ref["width"] * ref["height"] * ref["frames"] * 3,
            "reference extent mismatch")
    with tarfile.open(path / "evidence.tar.gz", "r:gz") as t:
        def read(name):
            return t.extractfile(PREFIX + name).read()
        rows = [json.loads(l) for l in read("roi.jsonl").splitlines()]
        raw = read("roi.rgb24")
        trace = read("engine.log").decode(errors="replace")
        http = unquote(t.extractfile("evidence/http.log").read().decode(errors="replace"))
        presented = max(map(int,re.findall(r"presented=(\d+)",http)))
        require(presented == ref["frames"], "fixture completion not established")
    h = rows[0]
    require(h["kind"] == "header" and rows[-1]["kind"] == "end", "incomplete capture")
    samples = [e for e in rows if e["kind"] == "roi_sample"]
    require(rows[-1]["samples"] == len(samples) >= WINDOW.stop, "incomplete ROI")
    size = h["sample_width"] * h["sample_height"] * 3
    require(len(raw) == len(samples) * size, "unpaired RGB bytes")
    require(all(e["seq"] == i and e["offset"] == i * size for i, e in enumerate(samples)), "bad sample identity")
    require(all(a["ready_ns"] <= b["ready_ns"] for a,b in zip(samples,samples[1:])), "nonmonotonic samples")
    frames = [raw[e["offset"]:e["offset"]+size] for e in samples[WINDOW]]
    events = collections.Counter(re.findall(r"event=(\w+)", trace))
    mem = re.findall(r"event=gst_memory[^\n]*kind=gl[^\n]*format=(\d+)", trace)
    formats = collections.Counter(map(int, mem))
    comp = collections.Counter(re.findall(r"event=composition_begin[^\n]*skia=(\d+)", trace))
    return {"pins": {k: inputs[k] for k in PINS}, "reference": ref,
            "manifest_sha256": file_sha(path / "manifest.json"),
            "candidate_manifest_sha256": file_sha(path / "candidate.sha256"),
            "capture_sha256": file_sha(path / "evidence.tar.gz"),
            "roi_geometry": {k:h[k] for k in ("logical_roi", "output_mode", "output_scale", "output_transform", "sample_width", "sample_height")},
            "samples": len(samples), "window_samples": len(frames), "max_reported_presented_frames": presented,
            "window_ready_s": [(samples[i]["ready_ns"]-h["start_ns"])/1e9 for i in (WINDOW.start, WINDOW.stop-1)],
            "black": sum(map(classify, frames)), "distinct_hashes": len(set(map(sha, frames))),
            "trace_events": dict(events), "gl_formats": dict(formats), "composition_modes": dict(comp)}

def compare(a,b):
    for k in ("pins","reference","manifest_sha256","candidate_manifest_sha256","roi_geometry"):
        require(a[k] == b[k], "A/B mismatch: " + k)
    require(a["composition_modes"] == {"1":256} and b["composition_modes"] == {"0":256},
            "composition selector not established")
    require(a["gl_formats"] == b["gl_formats"] == {GL_LUMINANCE:768}, "unexpected input GL format")
    require(a["black"] == a["window_samples"] and b["black"] == 0 and b["distinct_hashes"] > 1,
            "visibility recovery not established")
    return "PASS_visibility_only"

class Controls(unittest.TestCase):
    def test_black_and_pattern(self):
        black = bytes(12)
        red = bytes((205, 31, 17))*4
        self.assertTrue(classify(black))
        self.assertFalse(classify(red))
        # Nonblack is necessary, not sufficient for correct color/origin.
        self.assertFalse(classify(bytes((17,31,205))*4))
        self.assertNotEqual(sha(red),sha(bytes((17,31,205))*4))
    def test_toggle_only(self):
        a = b"x --setenv NURA_PRESENTATION_TRACE 1"
        b = b"x " + TOGGLE + b"--setenv NURA_PRESENTATION_TRACE 1"
        guard_check(a,b)
        with self.assertRaises(ValueError):
            guard_check(a,b+b" other")
    def test_falsify_recovery(self):
        base = dict(pins={}, reference={}, manifest_sha256="a", candidate_manifest_sha256="b",
                    roi_geometry={}, composition_modes={"1":256}, gl_formats={GL_LUMINANCE:768},
                    black=800, window_samples=800, distinct_hashes=1)
        good = dict(base, composition_modes={"0":256}, black=0, distinct_hashes=2)
        self.assertEqual(compare(base,good),"PASS_visibility_only")
        with self.assertRaises(ValueError):
            compare(base,dict(good,black=800))
        with self.assertRaises(ValueError):
            compare(base,dict(good,gl_formats={0x8229:768}))

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", nargs="?", type=Path)
    p.add_argument("--self-test", action="store_true")
    args = p.parse_args()
    if args.self_test:
        unittest.main(argv=["replay"], exit=True)
    require(args.root is not None, "evidence root required")
    a,b = (args.root / name for name in ("physical-nonloop-trace","physical-nonloop-texmap"))
    guard_check((a/"browser-guarded.sh").read_bytes(),(b/"browser-guarded.sh").read_bytes())
    x,y = read_arm(a),read_arm(b)
    original = args.root / "download/sl101-wpe-grate0098-presentation-diagnostic-unqualified.tar.gz"
    require(file_sha(original) == x["pins"]["original_archive"], "original archive mismatch")
    print(json.dumps({"result":compare(x,y),"skia":x,"texturemapper":y,
                      "source_pixel_correctness":"UNKNOWN","gpu_qualification":False},indent=2))
