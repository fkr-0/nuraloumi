#!/usr/bin/env python3
"""Offline P9 trace audit. Metadata continuity is not pixel continuity."""
import argparse
import collections
import hashlib
import json
import pathlib
import re
import unittest

def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def events(path):
    for line in path.read_text(errors="replace").splitlines():
        if line.startswith("NURA_PRESENTATION "):
            yield dict(re.findall(r"(\w+)=([^\s]+)", line))

def key(e):
    return tuple(e[k] for k in ("surface", "buffer", "ipc_seq"))

def layout(e):
    return tuple(e[k] for k in ("width", "height", "fourcc", "modifier", "planes"))

def classify_pixels(before, after, *, extent, roi, same_frame):
    # P4: viewport is not attachment extent. Reject before inspecting pixels.
    x,y,w,h = roi
    if min(x,y) < 0 or min(w,h) <= 0 or x+w > extent[0] or y+h > extent[1]:
        return "invalid_extent"
    if not same_frame:
        return "unjoined_frame"
    if before is None or after is None:
        return "missing_readback"
    if len(before) != w*h*3 or len(after) != w*h*3:
        return "invalid_size"
    def black(p):
        return sum(max(p[i:i+3]) <= 8 for i in range(0,len(p),3))*20 >= w*h*19
    if black(before):
        return "source_black"
    if black(after):
        return "black_after_positive"
    return "same_pixels" if before == after else "different_pixels"

def audit(d):
    g=d/"evidence/grate"
    ev=list(events(g/"engine.log"))
    by=collections.defaultdict(list)
    for e in ev:
        by[e["event"]].append(e)
    issues=collections.Counter()
    def unique_index(rows, keyfn):
        out={}
        for e in rows:
            k=keyfn(e)
            if k in out:
                issues["duplicate_identity"]+=1
                out[k]=None
            else:
                out[k]=e
        return out
    def bkey(e): return e["surface"], e["buffer"]
    def pkey(e): return (*bkey(e),e["plane"])
    web=unique_index(by["web_dmabuf"],bkey)
    ui=unique_index(by["ui_dmabuf"],bkey)
    wp=unique_index(by["web_dmabuf_plane"],pkey)
    up=unique_index(by["ui_dmabuf_plane"],pkey)
    comp=unique_index(by["composition_begin"],lambda e:e["composition"])
    sends=unique_index(by["ipc_frame_send"],key)
    receives=unique_index(by["ipc_frame_receive"],key)
    sync=unique_index(by["export_sync"],lambda e:(*bkey(e),e["composition"]))
    callbacks=unique_index(by["wayland_frame_callback"],lambda e:e["commit"])
    releases=unique_index(by["wayland_release"],lambda e:e["commit"])
    uireleases=unique_index(by["ui_release"],lambda e:e["commit"])
    matched=set()
    sizes=collections.Counter()
    planes=collections.Counter()
    previous={}
    lifetime=collections.Counter()
    wire=collections.Counter()
    pending_attach={}
    pending_commit={}
    for line in (g/"engine.log").read_text(errors="replace").splitlines():
        if m:=re.search(r"-> wl_surface#(\d+)\.attach\(wl_buffer#(\d+),",line):
            pending_attach[m[1]]=m[2]
            wire["attach"]+=1
        if line.startswith("NURA_PRESENTATION event=wayland_commit "):
            c=dict(re.findall(r"(\w+)=([^\s]+)",line))
            surface=c["wl_surface"]
            if pending_attach.get(surface)==c["wl_buffer"]:
                pending_commit[surface]=c["commit"]
            else:
                wire["trace_attach_mismatch"]+=1
        if m:=re.search(r"-> wl_surface#(\d+)\.commit\(\)",line):
            wire["commit"]+=1
            if pending_commit.pop(m[1],None) is not None:
                wire["trace_attach_commit_join"]+=1
            pending_attach.pop(m[1],None)
    for c in by["wayland_commit"]:
        # Pointer and seq alone can be reused; select a unique unconsumed
        # receive earlier than this commit, then join surface+buffer+seq.
        candidates=[(k,r) for k,r in receives.items() if r and k not in matched
                    and r["wpe_buffer"]==c["wpe_buffer"] and r["ipc_seq"]==c["ipc_seq"]
                    and int(r["mono_us"])<=int(c["mono_us"])]
        if len(candidates)!=1:
            issues["missing_or_ambiguous_receive"]+=1
            continue
        k,r=candidates[0]; matched.add(k)
        s=sends.get(k); a=web.get(k[:2]); b=ui.get(k[:2])
        if not s or not a or not b:
            issues["missing_send_or_layout"]+=1; continue
        if layout(a)!=layout(b):
            issues["layout_mismatch"]+=1
        sizes[str(layout(a))]+=1
        p=comp.get(s["render_composition"])
        if not p:
            issues["missing_composition"]+=1
        elif (p["width"],p["height"])!=(a["width"],a["height"]):
            issues["composition_size_mismatch"]+=1
        for i in range(int(a["planes"])):
            x=wp.get((*k[:2],str(i))); y=up.get((*k[:2],str(i)))
            if not x or not y or (x["stride"],x["offset"])!=(y["stride"],y["offset"]):
                issues["plane_layout_mismatch"]+=1
            else:
                planes[str((a["width"],a["height"],x["stride"],x["offset"]))]+=1
                if a["fourcc"]=="34325258" and int(x["stride"])<int(a["width"])*4:
                    issues["undersized_stride"]+=1
        if k[:2] in previous:
            prev=previous[k[:2]]
            z=uireleases.get(prev["commit"])
            if z and int(z["mono_us"])<=int(s["mono_us"]):
                lifetime["release_before_next_send"]+=1
            else:
                lifetime["unverified_release_before_next_send"]+=1
        previous[k[:2]]=c
        q=sync.get((*k[:2],s["render_composition"]))
        if not q or not (int(q["mono_us"])<=int(s["mono_us"])<=int(r["mono_us"])):
            issues["missing_or_unordered_sync_send"]+=1
        if s["native_fence"]!=r["native_fence"]:
            issues["fence_presence_mismatch"]+=1
        for name,index in (("callback",callbacks),("wayland_release",releases),("ui_release",uireleases)):
            z=index.get(c["commit"])
            if not z:
                issues["missing_"+name]+=1
            elif z["wpe_buffer"]!=c["wpe_buffer"] or int(z["mono_us"])<int(c["mono_us"]):
                issues["stale_"+name]+=1
    # Trace per-event cap and skipped commits: unjoined rows are not proof of failure.
    unmatched=sum(k not in matched for k in receives)
    rows=[]
    for line in (g/"roi.jsonl").read_text().splitlines():
        try: rows.append(json.loads(line))
        except json.JSONDecodeError: break
    header=rows[0]; sw=header["sample_width"]; sh=header["sample_height"]
    samples=[r for r in rows if r["kind"]=="roi_sample"]
    raw=(g/"roi.rgb24").read_bytes()
    counts=collections.Counter(); hashes=set()
    for i,r in enumerate(samples):
        if r["seq"]!=i or r["offset"]!=i*sw*sh*3:
            raise ValueError("ROI offset/sequence mismatch")
        if (r["width"],r["height"])!=tuple(header["logical_roi"][2:]) or r["stride"]<r["width"]*4:
            raise ValueError("ROI extent/stride mismatch")
        if 300<=i<1100:
            px=raw[r["offset"]:r["offset"]+sw*sh*3]
            if len(px)!=sw*sh*3: raise ValueError("truncated ROI")
            counts["black" if sum(max(px[j:j+3])<=8 for j in range(0,len(px),3))*20>=sw*sh*19 else "nonblack"]+=1
            hashes.add(hashlib.sha256(px).hexdigest())
    inputs=json.loads((d/"inputs.json").read_text())
    return dict(inputs=inputs, hashes={str(p.relative_to(d)):digest(p) for p in
        [d/"payload.tar.gz",d/"clip.mp4",d/"browser-guarded.sh",g/"engine.log",g/"roi.jsonl",g/"roi.rgb24"]},
        events={k:len(v) for k,v in sorted(by.items())},matched_commit_receives=len(matched),
        unmatched_receives=unmatched,metadata_issues=dict(issues),layouts=dict(sizes),
        mechanisms=dict(collections.Counter(e["mechanism"] for e in by["export_sync"])),
        planes=dict(planes),wire=dict(wire),lifetime=dict(lifetime),
        roi_mid=counts,roi_mid_distinct=len(hashes),pixel_join="UNKNOWN: no matching validated export and Sway pixel readback")

class Controls(unittest.TestCase):
    def test_controls(self):
        red=bytes([255,0,0])*16; black=bytes(48)
        kw=dict(extent=(4,4),roi=(0,0,4,4),same_frame=True)
        self.assertEqual(classify_pixels(red,red,**kw),"same_pixels")
        self.assertEqual(classify_pixels(red,black,**kw),"black_after_positive")
        self.assertEqual(classify_pixels(red,red,**(kw|{"same_frame":False})),"unjoined_frame")
        self.assertEqual(classify_pixels(red,red,**(kw|{"roi":(0,0,8,8)})),"invalid_extent")
        self.assertEqual(classify_pixels(red,black[:-1],**kw),"invalid_size")
        self.assertEqual(classify_pixels(red,None,**kw),"missing_readback")
        self.assertEqual(classify_pixels(black,black,**kw),"source_black")
    def test_per_buffer_sequence(self):
        self.assertNotEqual(key(dict(surface="1",buffer="5",ipc_seq="2")),key(dict(surface="1",buffer="6",ipc_seq="2")))

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("runs",nargs="*",type=pathlib.Path)
    p.add_argument("--self-test",action="store_true")
    args=p.parse_args()
    if args.self_test:
        unittest.main(argv=[__file__],verbosity=2)
    else:
        print(json.dumps({d.name:audit(d) for d in args.runs},indent=2))
