# I420 media textures and exported page buffers — host GPU continuation

Parent canonical task: NURALOUMI-BROWSER-PRESENTATION-BOUNDARY-20261205-20261205-2EA466.
Parent instrumentation commit: 2a49df25f8f1a14d4373fd4e9fb8a5c3bd0033b1.
Date: 2026-12-05. Same isolated branch; no SL101 access, production changes,
public push or remote build trigger.

## Observed issue and correction to the trace

The initial real host Intel Iris Xe test attempted direct FBO attachment of
actual GL_LUMINANCE I420 GstGLMemory textures. Every plane returned
incomplete_fbo; the same textures sampled by an independent I420 shader
produced correct nonblack/black RGB. This is a real host diagnostic
counterexample to treating incomplete FBO as black source pixels.

Patch 0005 now samples L8 textures into a private RGBA scratch framebuffer
when direct attachment is incomplete, using the existing GstGL context
vtable. The actual probe logs method=sampled_luminance, full-plane SHA256,
dimensions and min/max red intensity. This grayscale-expanded digest
describes the plane, not converted video RGB. It is not a zero-copy
performance measurement. Input texture parameters are unchanged. State
restoration covers program, viewport, color mask, framebuffer, active
texture, unit-zero texture binding, array buffer, selected vertex attribute
format/buffer/pointer/enable and changed GL enables. Existing pack alignment
restoration remains in readRGBA. Unknown GL contexts fail closed; GL errors
are consumed only in the expressly enabled diagnostic. Temporary shader,
VBO, texture and FBO objects are deleted.

Also instrument the actual TextureMapper video paint site *after* drawing
and before AcceleratedSurface export. The new media_paint_pixels record
identifies frame nonce, composition, current FBO and viewport/ROI and
full ROI RGB SHA256. The target might be an intermediate surface: do not
equate its digest with the page export unless FBO/ROI/identity matches.
Skia or unidentified targets remain unqualified. Neither the source plane
probe nor post-paint readback runs normally; each is separately bounded
to the existing 16 captures. No change to production rendering decisions.

## Reproducible, executed host GPU control

    NURA_HOST_RENDER_NODE=/dev/dri/renderD128 sh scripts/test_nurabrowser_presentation_trace_docker.sh /path/to/verified/wpewebkit-2.54.2.tar.xz

Docker image sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c.
Source tar sha256:f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56.
Patch sha256:87f6f8d66d538c1aa1963a6655aa3acc047da2bdcbc6a4c8c75970d62c8d6c92.
Raw combined receipt i420-dmabuf-control.log sha256:
444410286b407bc42c26e97e4b408a1c00bc259a6c5146283641c2c3dbf48985.

The optional device mapping is the local host's i915 render node, not
SL101; no primary DRM node, host compositor or network is accessed.
Bounded test 20s, four 64x48 frames with actual three-plane I420 GstGLMemory.
Producer and composition contexts share textures; third EGL context does not
share objects. Independent BT.601 limited-range shader renders a reference
RGB FBO and a separate GBM-backed page FBO. Actual GBM DMA-BUF fd imported
in consumer context; no cross-process FD passing or Wayland/Sway here.
Actual fourcc ABGR8888 0x34324241, modifier LINEAR 0, plane count 1,
stride 256, offset 0. Renderer Mesa Intel Iris Xe RPL-P, GLES 2.0,
Mesa 25.0.7. Source glFinish and EGL fence client wait are explicit test
synchronization; no exported native fence is asserted. Readback also waits.

| Frame | Source RGB nonzero | Page nonzero | Import nonzero | Outcome |
|---|---:|---:|---:|---|
| 0 | 0 | 0 | 0 | Black control |
| 1 | 3072 | 3072 | 3072 | Positive; all hashes equal |
| 2 | 3072 | 0 | 0 | Injected page clear; divergence before import |
| 3 | 3072 | 3072 | 3072 | Patterned color positive; all hashes equal |

Frame 3 expected/observed Y=40..170, U=96, V=160. All twelve captured
planes returned sampled_luminance status=ok. Four direct plane/state
assertions passed with deliberately non-default GL state, including
program, texture unit/binding, viewport, mask, array buffer, enabled
attribute and pointer, and scissor/blend. Normal RGBA software/off/trace
controls and producer profile tests rerun; 15 passed, 2 zstd skips.
The container's libdrm emitted a file-descriptor-comparison permission
warning; it did not prevent successful explicit GBM fd import and pixel
comparison. This is host GPU evidence, not actual WebKit media playback,
ARMv7 or Grate proof. The actual WebKit translation units and the new
post-paint site have not been compiled or executed as part of a complete
WebKit build. Existing G1-G4, original HANDOFF.md and docker-control.log
remain unchanged historical evidence; use this patch digest for the
next instrumented build, not the older one.

## Next gate

Exact producer 47457627643/e835811daf075b0d336271d4fcc1cad1faa5ce49
remained in_progress at last check; no new artifact is claimed.
Review current isolated source commit for private exact CI build with
presentation_trace=true; retain CPU fallback, no JIT/live seek, and
verify exact ELF/profile identity. No publish without owner authorization.
After explicit W1–W5 handoff and canonical lock, capture matching actual
GstGL plane digests, media_paint_pixels, export_fbo_pixels, DMA-BUF layout,
IPC ordinals and Wayland commit/release, and independent Sway ROI, following
HANDOFF.md. If L8 sampling fails on Grate, preserve actual probe failure
rather than equating it with black. First actual SL101 divergence is still
unknown; do not fix a hypothetical boundary, infer visible animation from
callback count or claim 60s/1800s qualification.
