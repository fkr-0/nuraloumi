# NuraBrowser GPU falsification (Lane C)

Source anchors: WPE 91dcb68, EGL 733c884, GST pipeline 58fddb9.

Run: python3 -m unittest -v scripts/test_verify_nurabrowser_gstgl_gpu_candidate.py

The offline oracle checks a private device observation JSON receipt: three
enabled CMake features, verified identity, native GBM/DRM EGL display,
successful eglInitialize, current GLES2 context on the same display,
nonsoftware renderer, matching GstGL context/factories, and bounded samples
with independently advancing decoded and presented frame counters.

CLI fails nonzero for WRONG_EGL_PLATFORM, EGL_NO_DISPLAY, EGL_NO_CONTEXT,
software GL, disabled feature, stagnant decoded/presented frames,
context/factory mismatch or missing identity.

## Provenance limitation

Positive and negative fixtures are synthetic predicate tests, **not physical
SL101 proof**. Receipt fields are assertions until cross-checked against
trusted collector logs. CPU-only 90aa31b does not count as GPU evidence.

## Private DEVICE-RUNTIME recipe (not executed)

1. Sole owner verifies trusted device kernel/DTB/session identity, rollback,
   exclusive bwrap namespace and finite thermal/memory/time budgets.
2. Collect exact CMakeCache values, native DRM/GBM EGL display and
   eglInitialize version, GLES2/current display/context IDs, GL_RENDERER,
   GstGL factories/context and timestamped decoded/presented frames at
   bounded 1 Hz for at most 60 seconds.
3. Record before/after compositor-frame counts, WebProcess/GStreamer crash
   logs and exit/signal, temperature/RSS, cleanup and raw-log digests.
   Abort on crash, pressure, identity mismatch; preserve active session.
4. Sanitize receipt; run host oracle and independently join raw logs to
   source/binary hashes before device acceptance.

No SL101 access, production binary replacement, Sway/WayVNC, Mesa collection,
boot/power/session modification, native ARM rebuild or 30-minute soak.
