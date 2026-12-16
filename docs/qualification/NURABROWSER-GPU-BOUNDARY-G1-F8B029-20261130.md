# G1 — source-versus-Sway boundary discriminator (2026-11-30)

OCP: `NURALOUMI-20261130-SL101-GPU-PRESENTATION-G1-21CF83-20261130-F8B029`.
Parent: `NURALOUMI-20261130-SL101-GPU-TAGESSCHAU-REALPAGE-60S-30M-D-20261130-21CF83`.

## Measured physical run

- Exclusive private static-color WPE probe: `native-KMglKO` on SL101 `.106`,
  kernel `7.0.1-postmarketos-grate-dmavde1`, CI runtime 46192624297.
- Existing `local-state/operator-live-video-20261130/run-grate-gles2-color.sh`
  exited 0 after a 25-second hold. WebKit reported `load-finished (failed=no)`.
- First compositor screenshot SHA256:
  `7125f8e92a7ef871f255431a6bdadbf17ee51299c8f90433a6777402eab42e26`.
  Last SHA256:
  `5d90a96d9799e5f17c683c28be3d23bc7cfd3773e1e95d004cf37b70d7721804`.
  These are **whole-screen** hashes, not verified video ROI or animation.
- Source FBO pixel readback, EGL context owner, GR3D job counters, DMA-BUF
  create/commit/release and Sway-presented ROI frames: **not collected**.
  Consequently no source-versus-import diagnosis and no GPU PASS is justified.
- Runtime invariants reported `PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`,
  `WAYVNC_UNCHANGED=yes`. Original release was not promoted or replaced.
- Private device log: `nura-sandbox-qualification-20261127/runs/native-KMglKO/`
  under the existing device-local state root. No secrets or private infrastructure
  identifiers are needed to reproduce the code tests.

## New executable discriminator

`scripts/nurabrowser_gpu_boundary_discriminator.py` consumes JSON with
independent `glReadPixels` source and Sway ROI samples, a hardware renderer
identity, monotonically ordered timestamps, nonblack pixel counts and ROI
hashes. Its output distinguishes `SOURCE_BLACK`,
`IMPORT_OR_PRESENTATION_BLACK`, `BOTH_ANIMATED`, `NON_GPU`, and insufficient
evidence. This is a consistency classifier **not a source attestor** and cannot
make the real hardware pass without separately captured verified receipts.

`python3 -m unittest scripts/test_nurabrowser_gpu_boundary_discriminator.py scripts/test_nurabrowser_gpu_presentation_gate.py -v`
returned **11/11 PASS**. Positive synthetic animated-boundary control and
falsifying source-black, compositor-black, software and missing-provenance
controls passed. They are host tests, not device evidence.

## Exact gap / next acceptance test

The static control's end screenshots cannot locate the earliest black stage.
Instrument the already-staged GLES2 runtime with a 24fps animated changing
color control, `glReadPixels` after rendered source FBO completion, verified
EGL/GL renderer, GR3D job activity, and compositor-specific ROI frame capture
on one clock. Log Wayland DMA-BUF format/stride/fence/commit/release. Feed
independently captured source/display observations to the discriminator;
prove a deliberately black or software negative. Fix the first failed boundary
inside an isolated private candidate and repeat on real SL101 without touching
the live Sway/WayVNC or release. Only after this succeeds, activate Play on
the original Tagesschau page and collect 60 consecutive seconds of actual
compositor-presented receipts for the existing gate. The 1800-second soak is
conditional on that 60-second PASS.

G1 state: `PRIVATE_CANDIDATE`, `GPU_PATH=UNKNOWN`, `REAL_PAGE_60S=BLOCKED`,
`REAL_PAGE_1800S=NOT_RUN`. No production promotion.
