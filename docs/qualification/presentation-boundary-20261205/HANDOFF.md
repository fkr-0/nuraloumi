# Browser presentation boundary — source instrumentation and CI handoff

Canonical OCP: NURALOUMI-BROWSER-PRESENTATION-BOUNDARY-20261205-20261205-2EA466
Base: f821ac486f24cf99a603f20f4cad9c5decf494a5. Isolated local branch:
nura-presentation-boundary-20261205-2ea466. No publish, merge, or device operation.

## Source and build identity

- WPE upstream tarball 2.54.2 SHA256:
  f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56 (verified).
- Exact producer run 47457627643, head e835811daf075b0d336271d4fcc1cad1faa5ce49:
  in_progress at last observation on 2026-12-05; no successful new artifact downloaded.
- Hosted historical control 47460731749, head f821ac486f24cf99a603f20f4cad9c5decf494a5:
  completed/success, **not** the new producer.
- Docker image sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c.
  GStreamer GL 1.26.2, epoxy 1.5.10, g++ 14.2.0, x86-64.
- New optional source patch SHA256:
  4b91ecfc7687924311a8081bbe8ad85bd780cc539fc4c00a37eec5098fb3079a.
- Raw local Docker receipt docker-control.log SHA256:
  4b2fddfed3ac47ff24995b3cc8662081204ac04ff2e72132e347adef6d694f1a.
  Only disposable test-container process/GL identities, not SL101 observations.
- Full WPE translation units / ARMv7 ELF not compiled in this lane.
  Exact new binary build ID and internal symbol mapping remain unobserved.

## Actual ownership chain, inspected in pinned source

GLVideoSinkGStreamer.cpp: glupload/colorconvert (when required), queue and
appsink; negotiate GLMemory or DMA-BUF, not necessarily a single RGB texture.
GStreamerVideoSinkCommon.cpp: new-sample/new-preroll pulls GstSample and calls
triggerRepaint. MediaPlayerPrivateGStreamer.cpp: triggerRepaint stores sample;
pushTextureToCompositor wraps retained sample and submits
CoordinatedPlatformLayerBufferVideo to the proxy. The source probe runs in
the actual layer constructor, records the retained GstSample/PTS/GL planes
and requests texture readback on the GstGLMemory owning context.
The streaming thread and GstGL context thread can differ.

CoordinatedPlatformLayerBufferVideo.cpp: GLMemory uses GST_MAP_GL;
RGB, YUV and external-OES paths differ. paintToTextureMapper and skiaImage
are separate, not synonymous with a presentation. Existing sync-meta CPU
wait is logged where executed. ThreadedCompositor::renderLayerTree surrounds
composition, paint, swap, didRenderFrame and sendFrame. Source nonce joins
media layer paint to composition, not arbitrary swap count.

AcceleratedSurface::RenderTargetEGLImage / RenderTargetTexture create
page-export DMA-BUF attributes, distinct from the original media texture.
RenderTargetShareableBuffer::sync records actual page FBO ROI before export
sync. Native exported fence FD, local fence client wait and glFlush without
exported fence are distinct; an actual imported release fence server wait
is logged. No invented fence identity. Readback itself perturbs timing.

AcceleratedBackingStore in UIProcess receives buffer registration and Frame
IPC; records actual attributes, per-buffer IPC ordinal and WPEBuffer pointer.
WPEViewWayland::wpeViewWaylandRenderBuffer creates/imports client wl_buffer,
attaches, optionally sets acquire fence, commits and logs actual Wayland
surface/buffer/callback IDs. Commit nonce is stored on the WPEBuffer for
frame callback and release logging. A frame callback or release is **not**
proof that Sway displayed a media frame. The Sway process owns a separate
compositor result. IPC ordinals are a correlation aid, not new IPC payload;
reject gaps/reorders, process restarts, reused IDs outside their lifetimes
and ambiguous joins. A media nonce can persist across several page paints.

## Reproducible test

    sh scripts/test_nurabrowser_presentation_trace_docker.sh /path/to/verified/wpewebkit-2.54.2.tar.xz

Docker is network disabled, repository/archive mounted read-only. Extract
only touched files; apply real producer profile with depth=1, live=0, JIT=0
and presentation trace=1; zero fuzz; compare planned and applied profile.
Default profile remains unchanged and invalid trace flag rejects.
Compile the actual new GstGL and export-FBO helper with -std=c++20
-Wall -Wextra -Werror. Run actual surfaceless EGL GLES2 software control with
wrapped GstGLMemory, off / metadata-only / readback modes. Two 8x8 textures:
black RGB count 0, nonblack count 64, distinct SHA256 and FNV, exact same
digest via actual export-FBO adapter; pack/framebuffer restoration; invalid
ROI rejected; buffer ordinal and commit replacement tested. 15 existing
producer tests passed, 2 zstd-dependent tests skipped. No claim of Grate,
Sway, ARMv7, or complete WebKit compile qualification.

## Reviewed CI handoff requested

Review this isolated commit and the patch before any publication. Do not
change normal producer selection. Request a private exact instrumented
candidate with workflow_dispatch presentation_trace=true, media_enabled=true,
depth_patch=true, live_patch=false, baseline_jit=false, and no incompatible
resume checkpoint. The profile includes the exact new patch hash; normal
push/build profiles omit it. No public push or new remote CI trigger has
been performed or authorized here. Do not silently substitute historical
47460731749. When 47457627643 completes, download its exact successful
unqualified artifact by run ID for the uninstrumented control; verify run
head, artifact manifest, source/profile SHA, runtime SHA and ELF build IDs.
The instrumented candidate is a separate reviewed source commit/run.
Request internal symbol map before stripping (nm -C / readelf -Ws for
MediaPlayerPrivateGStreamer, CoordinatedPlatformLayerBufferVideo,
AcceleratedSurface and AcceleratedBackingStore), and verify embedded
NURA_PRESENTATION markers plus actual loaded ELF build IDs after staging.
If symbols stripped, record that fact rather than claiming symbol evidence.

## Runtime diagnostic / exact next physical gate

Both runtime variables default off. Trace only:
NURA_PRESENTATION_TRACE=1; optional readback:
NURA_PRESENTATION_READBACK=1 and NURA_PRESENTATION_ROI=x,y,w,h
(GL lower-left export FBO coordinates). Confirm actual WebProcess and UI
environment through existing private runtime/sandbox path, not assumed
inheritance. Limit: 256 events per site, first 16 sample/target captures,
<=1920x1080 pixels each. Source covers full GL texture storage, not
necessarily cropped video. Page FBO ROI explicitly selected to exclude
chrome. Current readback supports GLES2 and 2D FBO-renderable textures;
L8/I420 planes or external-OES may be incomplete/unsupported, GLES3 and
desktop contexts reject. Do not interpret nonzero YUV plane values as
RGB/nonblack video; use actual converted ROI or separately validated plane
oracle when needed. SHA256 is raw RGBA in GL row order; Sway RGB sampling
uses another geometry/format and cannot be equated by digest. Diagnostic
GL error inspection consumes a pre-existing error (reported), and readback
can serialize GPU work; never use readback-enabled FPS for production
performance. Bound actual private run with watchdog/thermal abort.

No W1-W5 handoff was received or attempted, no hardware lock acquired,
no SSH/device access, no Sway/WayVNC changes or deployment.
Once the hardware owner explicitly hands off, acquire canonical lock
atomically, record owner/lease and identity/rollback preflight before any
test. Do not block W2/W4/W5 or VDE work. Use only a private candidate.
Use platform observer already in sl101_linux:
performance/on-device-observer/roi_capture.c and README.md. Its actual
command shape is:

    roi_capture OUTPUT_GLOBAL X Y WIDTH HEIGHT 30 60 PRIVATE_PREFIX

Observer samples 64x36 RGB output-local screencopy, not exact per-surface
buffer identity or full-resolution pixels. Record raw RGB24/JSONL, actual
window geometry, calibrated local request/ready clock, and observer
overhead/loss; do not identify a Wayland frame callback with presentation.
Need independent Sway import/commit identity or independently validated
per-frame visual marker plus unambiguous timing to establish same-frame
association. Do not invent fence_id for implicit sync, nor claim legacy G4
manifest PASS if it cannot represent the actual observed sync mechanism.

Start with deterministic animated media and genuine black and llvmpipe
controls; metadata-only A/A versus bounded readback A/B. Match exact
WebProcess pid/nonce/PTS -> paint composition -> target buffer+ordinal ->
UI receive -> Wayland commit/release -> independent Sway sample. Only fix
first proven divergence. Store raw observations privately; reuse existing
G4 validator/discriminator if evidence actually meets its contract, no
synthetic translation of missing fields. Then original Tagesschau Play,
matched A/V evidence and 60 consecutive seconds of genuine compositor
presentation receipts (mean >=20 FPS, rolling 5s >=15, still gap <=1s).
1800s soak only after genuine 60s PASS. No JIT/live-seek/profile promotion.

Current result: SOURCE_PATCH=PASS; HOST_GL_CONTROL=PASS;
EXACT_INSTRUMENTED_ELF=NOT_BUILT; PHYSICAL_GSTGL=UNKNOWN;
SWAY_IMPORT=UNKNOWN; FIRST_LOSS=UNKNOWN; ORIGINAL_PAGE_60S=NOT_RUN;
SOAK_1800S=NOT_RUN. Existing G1-G4 records untouched.
