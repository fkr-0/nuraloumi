# WPE EGL bootstrap lane A — host-only source correction

OCP: NURALOUMI-20261128-NURABROWSER-GSTGL-EGL-IMPL-A-G0-20261128-F4F226

## Source provenance and implementation

- Base: 91dcb68, branch nurabrowser-gstgl-egl-impl-a-20261128.
- Pristine upstream archive: WPE WebKit 2.54.2, SHA256
  f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56.
- Patch source: scripts/patch_wpe_egl_bootstrap.py.
- Tests: scripts/test_patch_wpe_egl_bootstrap.py.
- Upstream anchors:
  Source/WebCore/platform/graphics/gbm/PlatformDisplayGBM.cpp
  and Source/WebCore/platform/graphics/egl/GLDisplay.cpp.

The prior GBM gate checked only WebCore's current GLContext pointer. That
pointer does not alone establish the underlying EGL current-context/display
identity. The new gate also checks eglGetCurrentContext against the sharing
context and eglGetCurrentDisplay against this GBM GLDisplay. A mismatch
rejects GBM admission rather than certifying an unrelated renderer.

GLDisplay::isSoftwareRendered previously returned false when there was no
matching current EGL context or GL_RENDERER returned null. Such an absence
is *unknown*, not proof of hardware. The fallback now conservatively returns
true (unsafe/possibly software) so the GBM hardware admission gate rejects it.
Recognized software renderer strings remain rejected; a known hardware
renderer is admitted only with matching EGL context and display.

## Reproduction / receipts

From repository root:

1. PYTHONPATH=scripts python3 -m unittest -v test_patch_wpe_egl_bootstrap
   (18 tests pass).
2. PYTHONPATH=scripts python3 -m unittest -v test_wpe_musl_producer_ci
   (12 tests pass).
3. Extract the ten patch-target files from the SHA-pinned pristine archive
   into a disposable source root, stripping the top-level tar directory.
4. python3 scripts/patch_wpe_egl_bootstrap.py SOURCE_ROOT
   prints WPE_EGL_PATCH=APPLIED.
5. Repeat the same command; it prints WPE_EGL_PATCH=ALREADY_APPLIED.

The guarded wrong-Wayland-platform source test rejects source drift without
writing, and the renderer-identity assertions fail against the unmodified
old patch fragments (missing EGL binding comparisons and unknown=>software
fallback). These are source-level falsifiers, not physical GPU measurements.

## Remaining qualification

No native ARMv7 compile, GStreamer playback, actual GBM/EGL runtime, GPU
renderer hardware identity or SL101 compositor pixels were observed in this
lane. Integration D must validate compile/link and real runtime behavior
before claiming a device GPU pass. GPU switches must remain ENABLE_VIDEO=ON,
USE_GSTREAMER=ON, USE_GSTREAMER_GL=ON; CPU-only diagnostic 90aa31b is not
an acceptance artifact.
