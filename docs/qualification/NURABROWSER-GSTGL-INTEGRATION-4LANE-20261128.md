# NuraBrowser GPU media — four-lane integration receipt

OCP: `NURALOUMI-20261128-NURABROWSER-GSTGL-INTEGRATION-ARMV7-CI--20261128-457D0A`

## Source and authority

- Isolation branch: `nurabrowser-gstgl-integration-4lane-20261128`
- Starting integrated candidate: `dabb128`; the CPU-only diagnostic `90aa31b` is explicitly not acceptance.
- Lane A verified tip: `ae4a211`, merged as `5a0c219` (source-backed WPE 2.54.2 EGL/GBM fixes).
- Lane B verified tip: `e3c4481`, integrated as `6784877` (GStreamer-GL dependencies, factory probes, mandatory CMake gates). Resolve conflict by requiring media, never the old optional OFF branch.
- Lane C verified tip: `7a9cf83`, integrated as `0e005b8` (GPU-positive and wrong-platform-negative independent oracle).
- Input WPE 2.54.2 archive at `target/wpe-source/wpewebkit-2.54.2.tar.xz`, pinned SHA256 `f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56`; independently checked on the local host on 2026-11-28.

## Repeatable host checks

From this integration worktree:

    PYTHONPATH=scripts python3 -m unittest -v test_patch_wpe_egl_bootstrap
    PYTHONPATH=scripts python3 -m unittest -v test_wpe_musl_producer_ci
    PYTHONPATH=scripts python3 -m unittest -v test_verify_nurabrowser_gstgl_gpu_candidate
    sh -n scripts/ci-build-nurabrowser-wpe-musl.sh
    git diff --check

Observed host outcomes: 18 EGL tests PASS including wrong-platform rejection and patch idempotence; 15 producer tests PASS including missing/OFF CMakeCache features; 2 GPU candidate oracle tests PASS including a *synthetic* positive and ten deliberate negative cases. These are tests, **not** ARMv7 compilation, real GPU pixels or device qualification.

## Required native CI and device handoff

The workflow `.github/workflows/nurabrowser-wpe-musl-producer.yml` accepts `workflow_dispatch` with `probe_only=false` and `media_enabled=true`; builder permanently requires `CI_WPE_MEDIA=1`, checks `ENABLE_VIDEO=ON`, `USE_GSTREAMER=ON`, `USE_GSTREAMER_GL=ON`, and probes the required Gst factories before compilation. Only the workflow's actual run can establish native ARMv7 execution, target ELF and media plugin build results.

The isolated SL101 smoke remains solely for the **DEVICE-RUNTIME** owner: verify target identity; mount the exact reviewed candidate read-only inside a private bwrap sandbox with own logs; probe GBM/EGL hardware renderer and GstGL factories; attempt bounded video playback and capture advancing frame counters; deliberately run the wrong-platform negative; abort on resource/thermal or session interference; clean up sandbox and restore independent software path. No production binaries, compositor, WayVNC, Mesa, boot, power, or session change, and no 30-minute soak.

CI run ID, URL, reviewed integration SHA and actual outcomes must be appended only after observing the official dispatch and logs. A completed local static test cannot substitute for any of those receipts.
