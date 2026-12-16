# Physical SL101 Grate/WPE DMA-BUF presentation discriminator (2026-11-30)

## Scope and qualification

This is a **private, non-release** investigation on the owner-approved ASUS SL101,
ARMv7 kernel `7.0.1-postmarketos-grate-dmavde1`, with the existing Grate Mesa
GPU stack and the privately staged WebKit CI runtime. The installed NuraLoumi
release, running Sway, WayVNC, kernel and system libraries were not replaced.
It does **not** qualify visible real-page video or robust live audio.

| Boundary / hypothesis | Physical result | Evidence |
| --- | --- | --- |
| Native Grate GLES2 -> EGL/Wayland -> Sway | **PASS**, nonblack source and changing compositor pixels | `run-fjpiPO`, repeat `run-mCEdnh`; Grate/Tegra, 4096/4096 sample nonblack, no GL error, four Sway screenshots |
| Native Grate GL -> GBM/EGLImage renderbuffer -> exported DMA-BUF | **PASS**, two pixel formats, two sizes | GBM export probe: AR24 and XR24, 64x64 and 1276x748; each GL and CPU DMA-BUF center ROI 4096/4096 nonblack |
| Native Grate GL_RGBA/GL_RGB texture FBO -> EGL_GL_TEXTURE_2D -> MESA DMA-BUF export | **GL_FRAMEBUFFER_UNSUPPORTED** before export | New texture-export probe reproduces WPE's Surfaceless/Texture path: `0x8cdd`, GL/DMABUF 0/4096, no GL error, both 64x64 and 1276x748 |
| WPE Wayland DMA-BUF pixel-format mismatch alone | **REFUTED** as sufficient cause | `native-CPfpAA`: forced exported AR24 (`875713089`) instead of original XR24 (`875713112`); output remained black |
| WPE exported DMA-BUF center ROI before Wayland commit | **BLACK at producer/export boundary** | `native-EbLMOj`: three real exported buffers; `DMA_BUF_IOCTL_SYNC` and `mmap` succeeded, 0/4096 nonblack center pixels each |
| Mere missing short DMA-BUF readiness delay | **NOT RESOLVED by 750 ms wait** | `native-mKPNam`: initial and 750 ms delayed ROI 0/4096 nonblack on each of three buffers, no explicit fence fd |
| WebKit page content/layout under software renderer | **VISIBLE (CPU control only)** | `native-diGNIB`: same CSS color page rendered with softpipe/wl_shm; center pixel `(0,199,228)` |
| Actual GstGL/WebProcess render-target FBO before DMA-BUF export | **NOT OBSERVED** | Needs source-specific GL/FBO hook in sandboxed WebProcess; EGL window swap hook does not supply this |
| Private injected GLES interposer in WPEWebProcess | **NOT LOADED INSIDE INNER SANDBOX** | `native-IcCOcB`: `/tmp/nura-wpe-gles-trace.so` present in UI PID 29381 and Network PID 29386 maps, absent from WPEWebProcess PID 29392 maps; no GLES JSONL |
| Original Tagesschau page GPU video >=60 s | **FAIL / NOT QUALIFIED** | No 60 consecutive seconds of compositor-verified moving frames |
| Live stream audio / A/V sync without stalls | **NOT QUALIFIED** | Prior ~27 s media-clock movement/435 video callbacks stalled; not visual or audio acceptance |

The first **observed** discrepancy is black pixel values already in WPE's
actual exported DMA-BUF, **upstream of Sway import**. This excludes a purely
compositor-side black presentation explanation for the sampled static CSS
frame, but does not establish whether the WebProcess GstGL FBO was rendered
correctly before copy/export. Center64x64 is the measured ROI, not a claim
that every pixel of every buffer was black. Native GBM rendering at the exact
WPE size and stride makes a blanket Grate/GBM export failure unlikely.

## Reproducible tooling

- `scripts/nurabrowser_egl_swap_roi_probe.c`: optional `LD_PRELOAD` EGL
  window-swap ROI probe; meaningful for the standalone Wayland control,
  **not** proof of a WebProcess media FBO.
- `scripts/nurabrowser_grate_wayland_control_device.sh`: bounded 12 s
  hardware control under the exclusive private qualification lock; captures
  source GL ROI and four independent Sway screenshots, checks release and
  compositor PIDs before/after, and kills only its own client.
- `scripts/run_nurabrowser_grate_wayland_control.sh`: stage and run that
  control by setting `NURA_SL101_SSH_TARGET` to the separately approved SSH
  target. Device evidence is placed in its private state tree and copied to
  ignored `local-state/operator-live-video-20261130/run-*`.
- `scripts/nurabrowser_wpe_dmabuf_format_probe.c`: optional private
  interposer on WPE format negotiation and `wpe_buffer_dma_buf_get_fd`;
  logs format and actual mapped/CPU-synchronized export ROI. Forced format
  changes are diagnostic only, never shipped.
- `scripts/nurabrowser_grate_gbm_export_probe.c`: independent GPU
  `gbm_bo_create` + `eglCreateImageKHR` + GLES2 renderbuffer/FBO readback
  + exported DMA-BUF CPU readback control at both dimensions.
- `scripts/nurabrowser_grate_texture_export_probe.c`: physical direct
  reproduction of WebKit 2.54.2's `RenderTargetTexture::create` path.
  Allocates `GL_RGBA` with `glTexImage2D`, attaches texture and matching
  Depth24/Stencil8 renderbuffer to an FBO, exports through
  `eglCreateImageKHR(EGL_GL_TEXTURE_2D_KHR)` followed by
  `eglExportDMABUFImageMESA`, and reads GL/CPU ROI. All RGBA, RGBA8, RGB
  and RGB565 variants gave `GL_FRAMEBUFFER_UNSUPPORTED (0x8cdd)` under
  Grate, including with depth/stencil attachments. Export before/after
  attempted painting yielded 0/4096 nonblack. Current ARMv7 probe source
  SHA256 `48f9691cbaaa57dcae04000d199accc8a213992b677b578eefef8cf2c764ab3d`,
  binary SHA256 `ec61a5cb2092ad97df84704d84d269c08bd7ea8f5c9d28eb73a325c2fdd26e8d`.
- `scripts/nurabrowser_wpe_gles_trace_probe.c`: optional, hash-bound private
  GLES draw/readback interposer. The bounded `native-IcCOcB` test demonstrated
  it loads into the outer browser and NetworkProcess but **not** the nested
  sandboxed WebProcess. Absence of that log is not evidence of zero GPU calls.

The last clean native control (`run-mCEdnh`) reported kernel
`7.0.1-postmarketos-grate-dmavde1`, `SOURCE_ROWS=7`, `SCREENSHOTS=4`,
`PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`, `WAYVNC_UNCHANGED=yes`.
Neither this EGL control nor the standalone GBM probe is WebKit playback.

## Source-level cause and candidate code correction

The exact WPE 2.54.2 source is already archived at
`target/wpe-media-60s-20261128-0147/src/wpewebkit-2.54.2`:

1. The current CI builder selects `-DUSE_GBM=OFF -DUSE_LIBDRM=OFF`.
   With hardware transport enabled, `AcceleratedSurface::SwapChain`
   therefore selects `Type::Texture` on
   `PlatformDisplay::Type::Surfaceless`.
2. `AcceleratedSurface::RenderTargetTexture::create` exports a
   `BitmapTexture` using `EGL_GL_TEXTURE_2D` and Mesa's DMA-BUF
   texture export. Its renderbuffer/FBO setup comes later.
3. The physical C reproducer independently establishes an unsupported
   texture FBO under Grate even with WebKit's depth/stencil attachments.
   Therefore the broken GPU draw target, not format negotiation or Sway,
   is the **leading diagnosis**. The actual sandboxed WebProcess's own
   FBO status has **not** yet been instrumented; distinguish inference
   from that missing physical source receipt.
4. The existing `WebProcess::initializePlatformDisplayIfNeeded` uses
   `PlatformDisplayGBM` when `USE_GBM=ON` and hardware transport has a
   GBM device; `AcceleratedSurface` then supports `Type::EGLImage`.
   Physical `eglinfo -B -p gbm` successfully initialized Grate/Tegra
   GBM EGL on this SL101, and the independent GBM/EGLImage renderbuffer
   control physically produced colored exported pixels.

An isolated CI candidate is now wired through opt-in
`gpu_gbm_enabled` / `CI_WPE_GPU_GBM=1`, setting **both**
`USE_GBM=ON` and its mandatory `USE_LIBDRM=ON` dependency. It rejects
resumption of old texture-mode Ninja caches and retains
`runtime_qualification=UNQUALIFIED` / `device_deployment=FORBIDDEN`.
No new WebKit binary has been built or placed in the installed release.
Candidate configuration needs real ARMv7 compile/loader verification and
private WebProcess CSS/visible-pixel qualification before promotion.

## Safety, tests and next actionable fix

- The private launch retains both its outer bubblewrap confinement **and**
  mandatory `WEBKIT_USE_SANDBOX=1` in the inner WebKit process. An attempted
  diagnostic setting of 0 was rejected by NuraBrowser itself and reverted;
  no sandbox bypass was accepted or shipped. The injected GLES trace does
  **not** cross the WebProcess sandbox and cannot be used as proof of the
  actual GstGL producer.
- The private browser/probe execution is bounded, ownership-guarded, and
  exit-cleaned. It has not changed system Sway, WayVNC, the installed release,
  GStreamer packages or production environment.
- Host unit tests: GPU presentation/discriminator `11/11 PASS`, G4 receipt
  validator `8/8 PASS`, WPE producer CI `13/13 PASS`
  (algorithmic/contract fixtures, not physical playback PASS).

The next executable repair/acceptance round is a **fresh ARMv7-musl opt-in
GBM CI candidate** using the existing WPE 2.54.2 source. Confirm WebKit
actually selects `PlatformDisplayGBM` and `RenderTargetEGLImage` under
the retained WebProcess sandbox; record FBO completeness, source ROI,
DMA-BUF identity/fence and independently visible Sway ROI on the same
static CSS page. If still black, the actual WebProcess producer FBO must
be instrumented at source level. Do not infer source pixels from
`eglSwapBuffers` or `requestVideoFrameCallback`; the standalone texture
probe is a strong reproducer, not itself an internal WebProcess receipt.

Only after that physical fix should the genuine Tagesschau live player be
clicked and compositor-visible **continuous 60 s** video frames, plus robust
audible stream and A/V sync, be assessed. Keep the 1800 s soak gated on a
verified 60 s PASS, as documented by the existing G0/G4 gates. No production
promotion, GPU 60 s PASS or audio PASS is claimed here.
