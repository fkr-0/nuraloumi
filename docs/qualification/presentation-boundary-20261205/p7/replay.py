#!/usr/bin/env python3
"""Replay retained Skia/TexMap A/B; no device access or source-color claims."""
import argparse, collections, hashlib, json, pathlib, re

def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()

def require(ok, msg):
    if not ok:
        raise ValueError(msg)

def compare_inputs(a, b):
    ia, ib = (json.loads((d/"inputs.json").read_text()) for d in (a,b))
    keys = ("source","archive","fixture","webprocess","webkit","mesa","observer",
            "producer_manifest","parent_manifest","member_manifest")
    require(all(ia[k]==ib[k] for k in keys), "identity mismatch")
    for f, k in (("payload.tar.gz","archive"),("clip.mp4","fixture")):
        require(digest(a/f)==ia[k] and digest(b/f)==ib[k], "actual file mismatch: "+f)
    for f in ("candidate.sha256","manifest.json","index.html","source-reference.rgb24",
              "source-reference.json","fixture-server.py","run.py"):
        require(digest(a/f)==digest(b/f), "retained input mismatch: "+f)
    sa,sb=( (d/"browser-guarded.sh").read_text() for d in (a,b))
    switch="--setenv WEBKIT_USE_SKIA_FOR_COMPOSITION 0 "
    require(switch not in sa and sb.count(switch)==1 and sb.replace(switch,"",1)==sa,
            "guard differs beyond compositor selection")
    return {k:ia[k] for k in keys}

def capture(d, skia):
    g=d/"evidence/grate"
    rows=[json.loads(line) for line in (g/"roi.jsonl").read_text().splitlines()]
    h,*samples,end=rows
    require(h["kind"]=="header" and end["kind"]=="end", "incomplete capture")
    require(h["logical_roi"]==[480,300,320,180] and
            [h["sample_width"],h["sample_height"]]==[64,36], "ROI mismatch")
    require(end["samples"]==len(samples) and len(samples)>=1100,"short capture")
    raw=(g/"roi.rgb24").read_bytes()
    n=64*36*3
    require(len(raw)==len(samples)*n,"unpaired RGB bytes")
    require(all(r["kind"]=="roi_sample" and r["seq"]==i and r["offset"]==i*n
                for i,r in enumerate(samples)), "invalid sample ordering")
    frames=[raw[i*n:(i+1)*n] for i in range(300,1100)]
    black=sum(sum(max(f[j:j+3])<=8 for j in range(0,n,3))*100>=95*(n//3)
              for f in frames)
    events=collections.Counter()
    modes=set()
    drawable=0
    for line in (g/"engine.log").read_text(errors="replace").splitlines():
        if "NURA_PRESENTATION event=" not in line: continue
        event=re.search(r"event=(\w+)",line).group(1)
        events[event]+=1
        if event=="composition_begin":
            modes.add(int(re.search(r" skia=(\d+)",line).group(1)))
        if event==("media_skia_image" if skia else "media_paint") and " drawable=1" in line:
            drawable+=1
    require(modes=={skia} and drawable>0,"unexpected compositor/drawable trace")
    require(events["media_paint" if skia else "media_skia_image"]==0,"mixed media path")
    return dict(samples=len(samples),black=black,distinct=len({hashlib.sha256(f).hexdigest() for f in frames}),
                window_s=[round((samples[i]["ready_ns"]-h["start_ns"])/1e9,3) for i in (300,1099)],
                drawable_trace=drawable,events=dict(events),roi_sha256=digest(g/"roi.rgb24"),
                trace_sha256=digest(g/"engine.log"))

def validate(a,b):
    require(a["black"]==800 and b["black"]==0 and b["distinct"]>1,
            "compositor discriminator not reproduced")

def main():
    p=argparse.ArgumentParser()
    p.add_argument("root",type=pathlib.Path)
    args=p.parse_args()
    a,b=(args.root/("physical-nonloop-"+s) for s in ("trace","texmap"))
    identity=compare_inputs(a,b)
    x,y=capture(a,1),capture(b,0)
    validate(x,y)
    for bad in ((y,x),(x,x),(y,y)):
        try: validate(*bad)
        except ValueError: pass
        else: raise AssertionError("falsifying control accepted")
    print(json.dumps(dict(identity=identity,skia=x,texmap=y,
                          negative_controls="3/3 rejected (swapped, both black, both visible)",
                          qualification=False),indent=2,sort_keys=True))

if __name__=="__main__":
    main()
