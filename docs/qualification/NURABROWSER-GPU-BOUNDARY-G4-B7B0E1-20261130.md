# G4 — actual GstGL → Wayland → Sway boundary: final evidence gap

- OCP: `NURALOUMI-20261130-NURABROWSER-GPU-BOUNDARY-G4-94DBAF-20261130-B7B0E1`
- Parent: `NURALOUMI-20261130-NURABROWSER-GPU-BOUNDARY-G3-4B7812-20261130-94DBAF`
- Date: 2026-11-30
- Scope: private CI-46192624297 candidate only; no production, compositor, firmware, kernel, cache, or release mutation

## Concrete G4 artifact

`scripts/nurabrowser_g4_receipt_validator.py` is an independent, fail-closed
manifest consumer. It requires an explicitly identified GstGL source FBO
full-ROI readback, monotonic timestamps, PID/window/frame nonce, real renderer,
DMA-BUF format/modifier/stride, fence, buffer, commit and release identities,
and independently owned Sway ROI observations. It correlates three frames on
source PID/window/nonce and identical buffer/commit identity; orphan frames,
impossible clock order, software GL and one-pixel EGL-swap proxies are rejected.

Reproduce host tests:

    python3 -m unittest discover -s scripts -p test_nurabrowser_g4_receipt_validator.py -v

Receipt: eight tests PASS, including black source, black display, llvmpipe,
orphan frame, mismatched buffer, impossible time ordering and non-media swap
proxy. The positive test is **synthetic schema validation only** and must
never be presented as physical playback evidence.

After actual capture, execute:

    python3 scripts/nurabrowser_g4_receipt_validator.py /path/to/physical-manifest.json
    python3 scripts/nurabrowser_gpu_boundary_discriminator.py /path/to/discriminator-observations.json

The second tool has a different schema. Translate only genuinely acquired
source/compositor records into its fields, preserving raw manifest and hashes;
never generate source evidence from compositor screenshots or swap samples.

## Physical first-hand attempt and limited evidence

Read-only trusted SSH reached the owner-designated .106; reported hostname
`sl101-nura`, uptime `43377.38` seconds at observation. No
`WebProcess` / `nura-browser` PID matched `pgrep` at that instant.
`qualification.lock` existed (zero-byte file, modified Nov 30 06:24 local
device time); `fuser` reported no owning process at observation. A stale
lockfile alone is neither an acquired exclusive lock nor evidence that a
private playback lease is free. No playback candidate was launched.

Latest visible private run directory
`/home/user/.local/state/nura-sandbox-qualification-20261127/runs/native-nPjllD/`
contained `engine.log`, process maps/mountinfo, `wayland-first.png`,
`wayland-last.png`, and `soak-samples.log`; it contained no independently
recorded media FBO export/DMABUF/Sway import frame lifecycle receipts.
No existing physical observations can legally fill the G4 validator fields.

No injection into WebProcess, no Sway capture or screen mutation, no actual
G4 source/media-export capture; no device code deployment. Physical G2 Grate
source-only black/software/hardware controls remain intact and separate.

## Smallest unresolved fact

The **actual GstGL-to-Wayland export callback** in private CI-46192624297
has not been identified/instrumented, and no source/Wayland/Sway correlation
for one real media frame exists. `eglSwapBuffers` interception does not
establish offscreen GstGL provenance. Therefore no first independently
observed loss transition can be fixed; inventing that location would
contaminate the qualification.

## Exact executable acceptance procedure

1. Acquire the existing private playback lock atomically, attest candidate
   SHA256/ABI and effective private runtime; abort on any active owner,
   thermals/resources beyond established limits, or production changes.
2. Identify the real WebKit/GStreamer GL output callback inside the *exact*
   staged WebProcess/GstGL runtime using symbol/disassembly and call trace.
   At its actual producer FBO record full ROI glReadPixels hash, nonblack
   count, GL vendor/renderer, PID, window identity, unique nonce and
   CLOCK_MONOTONIC. Do **not** treat `eglSwapBuffers` as media FBO.
3. At the actual Wayland buffer export/commit and release record the same
   nonce with DRM format/modifier/stride and sync fence, buffer/commit IDs.
   Collect independently compositor-owned Sway ROI for that window and
   committed buffer with the same monotonic clock, without restarting Sway.
4. Store raw physical JSON and source/binary/rollback SHA256 within a unique
   private run ID; execute the G4 validator and existing discriminator.
   Run real black and llvmpipe negatives; require no false GPU PASS.
5. Fix **only the first proven divergence**, rerun the identical evidence
   acquisition. After correlated, compositor-visible genuine animation,
   navigate to original Tagesschau live webpage, activate Play, capture
   60 consecutive seconds of compositor-presented frame receipts and run
   `scripts/nurabrowser_gpu_presentation_gate.py`: mean >=20 fps,
   rolling 5 s >=15 fps, still gap <=1 s. 1800 s soak is contingent on
   actual 60 s PASS.

## Final G4 qualification

`WPE_SOURCE=UNKNOWN`, `DMABUF_EXPORT=UNKNOWN`, `SWAY_IMPORT=UNKNOWN`,
`COMPOSITOR_ANIMATION=UNKNOWN`, `ORIGINAL_PAGE_60S=NOT_RUN`,
`SOAK_1800S=NOT_RUN`. No synthetic PASS or physical G4 run ID.
No production changes and no rollback action required. `relength_remaining=0`:
no children dispatched.
