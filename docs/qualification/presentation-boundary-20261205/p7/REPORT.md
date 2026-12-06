# P7 — Skia composition causal localization, 2026-12-05

Canonical task NURALOUMI-SL101-PIXEL-P7-SKIA-CAUSAL-20261205-20261205-2B02EA; dispatch 81e1003cc57248bab72728e37be3434b. Isolated NuraLoumi base 0670ea0e34c3a39a94fb5de8e9ceb59aa4679e2c. Host-only; no device/SSH, shared source changes, CI dispatch or publishing. P9 remains independent for page/export boundaries; coordination note 9747.

## Result: explicit private fallback, not a proved Skia fix

Replayed archived raw RGB24 and metadata. Verified actual payload and original archive SHA256; exact WebKit, WebProcess and Gallium members via streaming archive hashes; fixture and source reference bytes; manifest/member list equality; identical observer identity and ROI geometry. Exact pins and evidence archive digests in ab-replay.json. Source recipe fc8a5242284fc6b3c571c76af9f4ee1d0a037223; repack e0a933b0a3fb35c4c18e82aca80208ba9f8e80551c590faf565135b75b31510c; Gallium 0098 f5f539495f61383971ac03def9b623d278874e4f1e9b3b773da62f6be3e19fe5. Both arms report 720 presented frames in HTTP marks (not proof of physical video). Trace is capped at 256 events of each relevant kind, readback disabled.

| ROI sequence 300:1100 | Default Skia | Explicit TextureMapper |
|---|---:|---:|
| Black (>=95% RGB max <=8) | 800/800 | 0/800 |
| Distinct RGB hashes | 1 | 616 |
| Trace composition modes | 256 Skia | 256 TextureMapper |
| GstGL plane records format 6409 | 768 | 768 |
| Wayland commit events (bounded) | 256 | 256 |

ROI is 320x180 at logical (480,300) sampled 64x36, output 1280x800 scale1 transform0. Window approximately 10.2–37.4s from observer start; the two captures are not frame-synchronized. Source reference is 160x96 RGB24 decoded independently on host; exact source-color match not asserted because displayed content geometry, color management and frame identity are not independently joined. The earlier looping 2-second clip was not evidence of a general stall. New fixture is 30s video-only; audio remains untested.

The tested private-sl101-texmap.patch is the byte-equivalent sole guard delta, applied and reversed in a disposable host directory (fallback-control.log). Use only as a **private SL101 candidate** with exact verified runtime; the operator may elect to test it under separate authority. Do not change global NuraLoumi or WebKit defaults, enable it for other devices or label this GPU/A/V qualification. No production modification made. Rollback is removal of this one sandbox env selector.

## First candidate boundary, source-linked

Read P4 via git show aa1d3ed01790b55d3dbcd51b02763e13c9f249ed:docs/qualification/presentation-boundary-20261205/p4/REPORT.md. P4 proved the intermediate ROI viewport/attachment counterexample and that the current trace lacks a Skia page pixel oracle. Verified exact WPE 2.54.2 tar f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56. Source-receipt.json enumerates actual tar file hashes, inspection-copy equivalence and exact fc8a524 patch inventory; 0005 digest 87f6f8d66d538c1aa1963a6655aa3acc047da2bdcbc6a4c8c75970d62c8d6c92. In particular YUV, RGB, SkiaCompositingLayer and Ganesh source files are untouched by the profile patches.

- Source/WebKit/WebProcess/WebPage/CoordinatedGraphics/DrawingAreaCoordinatedGraphicsGLib.cpp:144–147 selects TextureMapper via explicit env. ThreadedCompositor.cpp:81–82 and :339–345 choose both surface and paint path; thus toggle is not isolated to YUV conversion.
- Source/WebCore/platform/graphics/texmap/coordinated/CoordinatedPlatformLayerBufferVideo.cpp:230–263 obtains plane IDs/indices, not actual GL internal format, then creates the YUV buffer; both paint paths call createBufferFromMappedFrameIfNeeded. Actual fc8a524 patch records media_skia_image drawable=!!m_buffer **before** calling m_buffer->skiaImage(). Even 252 drawable events do not prove a returned SkImage, correct pixels or draw.
- CoordinatedPlatformLayerBufferYUV.cpp:86 onward uses explicit planar shader conversion for TextureMapper. At :165 onward Skia wraps the same I420 planes as GL_R8 (0x8229), with YUV420 dimensions, kY_U_V and k420. The traced GstGL texture format is GL_LUMINANCE (0x1909) in all 768 plane records of both arms. Trace format is producer metadata, not queried driver storage. This is the earliest concrete **contract discrepancy**, not yet the first observed wrong pixel.
- Source/ThirdParty/skia/src/gpu/ganesh/GrYUVABackendTextures.cpp checks claimed texture dimensions/channel counts. GrGLCaps.cpp:1645 onward enables R8 on GLES >=3 or GL_EXT_texture_rg; :1900 onward has a separate LUMINANCE8 format. GrGpu.cpp:296 onward returns nullptr when claimed backend format is not texturable. image/SkImage_GaneshFactories.cpp:488 onward propagates null if a plane wrap fails. If actual Grate composition context lacks R8 support, null image is a direct source-level explanation; no such capability observation in these archives. If it supports R8, claimed format still differs from L8 producer metadata, and the remaining image conversion, draw, damage, target and export require measurement.
- SkiaCompositingLayer.cpp:821–864 only draws if a returned image exists, chooses immediate draw vs image-set batching, handles transform and opacity. RGB.cpp:84 onward has a separate RGBA/BGRA format, origin and alpha contract. YUV::skiaImage chooses origin from ShouldFlipTexture; compare actual asymmetric source pattern and explicit color space/transfer, not mere nonblack output. ThreadedCompositor.cpp:449 onward uses Skia canvas and flushAndSubmit; the default trace excludes Skia export-FBO readback.
- Color discrepancy worth a separate test: TextureMapper limited-range BT709 matrix vs Skia kRec709_Full; not evidence of blackness, do not mix this change into format correction.

## Executed host controls

Replay (standard-library Python):
    python3 scripts/fixtures/nurabrowser_skia_ab_replay.py --self-test
    python3 scripts/fixtures/nurabrowser_skia_ab_replay.py /home/user/code/sl101_linux/work/pixel-regression-20261205-operator

Three unit tests pass; black candidate, changed guard, or different GL format fail the recovery predicate. The real archived pair passes visibility-only. Negative patterns with wrong colors remain nonblack, explicitly demonstrating the limits of this oracle.

New independent GLES2 control (plane-format-control.cpp and log) compiled and executed in existing image e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c, --network none, 1 CPU, 768 MiB, 128 PID cap, no render-node/device mapping. No duplicate producer or source tree. Exact invocation from repo root:

    P="$PWD/docs/qualification/presentation-boundary-20261205/p7"
    docker run --rm --network none --cpus=1 --memory=768m --pids-limit=128 --user "$(id -u):$(id -g)" -e HOME=/tmp -v "$P:/evidence:ro" --entrypoint sh sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c -eu -c 'g++ -std=c++17 -Wall -Wextra -Werror /evidence/plane-format-control.cpp $(pkg-config --cflags --libs epoxy) -o /tmp/control; EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 MESA_GLES_VERSION_OVERRIDE=2.0 timeout 20s /tmp/control'

Real Mesa llvmpipe GLES2 with GL_EXT_texture_rg=1: L8 three-plane asymmetric I420 pattern converted all 16 pixels against independent CPU BT601 limited range (tolerance2), known 4x4 RGBA attachment, bottom-left GL row order, alpha255. R8 same-format positive red-only shader gives byte-identical converted RGB; L8 full-channel sample (32,32,32,255) differs from R8 (32,0,0,255). Black and vertical flip controls differ; viewport 8x8 does not change actual 4x4 attachment. This falsifies a blanket claim that L8 vs R8 necessarily causes black pixels. This is a genuine executed GLES2 control, **not** a Skia/Ganesh build, actual WebKit media playback, or Grate proof. Existing fc8a524 host I420 DMA-BUF control is complementary, not rerun here.

## Remaining acceptance, operator/P9 coordination

1. Exact composition context capability/version/extensions and actual texture target, size, format metadata; distinguish no R8 support from wrap success. Capture return-null and image dimensions/color/alpha/origin immediately after m_buffer->skiaImage(), then bounded readPixels of that image with known asymmetric I420 (and separate RGB control). Source validity is independently sampled and converted, never inferred from metadata. Keep readbacks separate from performance run.
2. If returned image is null and R8 capability absent, test narrowly passing producer L8 format into the existing Ganesh wrapping path only where actual single-channel L8 is confirmed and the context supports it; preserve R8, NV12/P010, alpha, lifetime and sync paths. If image non-null, compare direct image RGB/alpha against the known pattern, then actual page target after Skia paint/batch flush (P9) and export/commit/Sway by same-frame identity. Do not patch format blindly: return, channel swizzle and correct colors must be measured.
3. Accept fix only with same verified runtime/fixture except the intended patch, successful negative black/wrong-color/wrong-origin controls and positive source→image→page→Sway same-frame RGB. For fallback separately confirm correct displayed source geometry, real 60s visible video + audio, then 30min soak, FPS and rollback gates. No physical work authorized in this lane.

Status: visibility fallback evidenced and host controls complete; first actual faulty Skia pixel boundary and causal fix remain unknown, so needs_retrigger rather than claiming completion of root-cause repair. No autonomous successor.
