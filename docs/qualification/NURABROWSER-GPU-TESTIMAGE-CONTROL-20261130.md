# SL101 GPU test-image control and 65-second WebKit negative (2026-11-30)

Scope: physical owner-approved ARMv7-musl SL101; private isolated tests only. No
kernel, compositor, WayVNC, boot, production release or global library change.
This report distinguishes the standalone GPU control from WebKit media output.

## Independent standalone Grate positive control

- Physical private run: `run-lADpIH`, `weston-simple-egl` in the existing
  Wayland session, bounded 12 s under the exclusive qualification lock.
- Real EGL pre-swap source readbacks: seven rows, renderer `Tegra`, vendor
  `Grate`, `gl_error=0`; all seven sampled regions nonblack. At 1276x748,
  five rows reported 4096/4096 nonblack sampled pixels, with distinct FNV32
  hashes (`cc6366ed`, `df92d5a3`, `eebca1a3`, `ef89e325`, `75806be9`).
- Source probe SHA256:
  `b2fe3f954a89ed566db4385e21d4aa1d0e937520c7a936344de0d431913644fb`.
  Source log: `local-state/operator-live-video-20261130/run-lADpIH/source.jsonl`.
- Four independent Sway screenshots acquired. This is a standalone GPU
  control, **not** WebKit's GstGL media FBO and not real-page video.

## Private WebKit Grate negative control

- Physical private run: `native-mfIOjP`; 65-second soak on a local static
  color page using existing CI WPE runtime `46192624297`, renderer `grate`,
  no software override, existing software fallback intact.
- WebKit Wayland trace showed `zwp_linux_buffer_params_v1.create_immed`
  exporting DMA-BUF XRGB8888 (`875713112`, linear modifier 0), including
  1276x748 buffers.
- Nine genuine Sway captures (first, last, seven soak samples) were inspected
  in rectangle `(400,250,480,300)` using
  `scripts/analyze_nurabrowser_video_frames.py --expected-frames 9`.
  Result: `BLACK_OR_STATIC_VIDEO_ROI`, `nonblack_samples=0`,
  `moving_pairs=0`, `unique_video_roi_hashes=1`,
  `median_nonblack_fraction=0`. A whole-screen hash difference was not used
  as evidence of media pixels. The rectangle is a static-color control ROI,
  not an independently established video rectangle.
- Exact device evidence is preserved under the device's existing private
  qualification run directory. Local ignored copies of the nine PNGs are in
  `local-state/operator-live-video-20261130/run-mfIOjP/`.
- Run completed with `PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`,
  `WAYVNC_UNCHANGED=yes`. One post-exit `/proc/<pid>/environ` permission
  warning did not affect the test.

## Build boundary and next executable acceptance

- The only locally found WebKit `CMakeCache.txt` still has `USE_GBM=OFF` and
  `USE_LIBDRM=OFF`. No physical opt-in GBM/EGLImage WebKit binary has been
  qualified. The uncommitted `CI_WPE_GPU_GBM=1` producer changes have passing
  contract tests, but are **not** a built device candidate.
- Host root available space at this check was approximately 992 MiB. Do not
  launch an unchecked clean WebKit rebuild or prune shared caches. Prepare
  an explicitly sized build workspace and exact source/ABI review first.
- Build the opt-in GBM+libdrm WPE 2.54.2 candidate in separate storage; verify
  sandboxed WebProcess `PlatformDisplayGBM` and EGLImage render target, actual
  source FBO completeness/nonblack readback, DMA-BUF metadata and correlated
  Sway ROI. Repeat the same static-color negative/positive discriminator.
- Only after a real WebKit GPU pixel PASS should the genuine Tagesschau
  homepage Play control be activated and 60 consecutive seconds of changing
  GPU-presented video measured with the established >=20 FPS mean,
  >=15 FPS every rolling 5 s and <=1 s still-gap gate. The 1800 s test is
  conditional on a true 60 s PASS.

Verdict: standalone Grate GPU test image **PASS**; WebKit GPU presentation
**FAIL**; genuine real-page GPU 60 s **NOT QUALIFIED**; production **UNCHANGED**.
