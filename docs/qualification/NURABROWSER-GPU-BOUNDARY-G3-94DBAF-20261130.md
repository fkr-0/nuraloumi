# G3 actual WPE-to-Sway boundary — bounded instrumentation and gap

OCP: NURALOUMI-20261130-NURABROWSER-GPU-BOUNDARY-G3-4B7812-20261130-94DBAF
Parent: NURALOUMI-20261130-SL101-GPU-BOUNDARY-G2-F8B029-20261130-4B7812
Date: 2026-11-30

## New reproducible artifact

`scripts/nurabrowser_wpe_swap_probe.c` is an opt-in, process-local
`eglSwapBuffers` interposer. It logs actual process PID, monotonic clock,
current GL renderer/vendor, bound framebuffer, surface pointer and sampled
RGBA at the pre-swap instant. It has no startup side effects without
`NURA_SWAP_PROBE_LOG`, and does not alter production files.

Build receipt (host):
`cc -shared -fPIC -O2 -Wall -Wextra -Werror -o /tmp/nurabrowser-g3-swap-probe.so scripts/nurabrowser_wpe_swap_probe.c -ldl -pthread`
=> exit 0.

This probe is deliberately only a **candidate signal**. WPE's media
offscreen producer can bypass `eglSwapBuffers`, and reading the currently
bound framebuffer during a swap does not establish GstGL FBO provenance.
A single sampled pixel cannot prove a full video ROI. It must never feed
the discriminator as independently attested `source` data by itself.

## Physical first-hand observations

Physical designated SL101 reachable over existing trusted SSH;
`uname -r` => `7.0.1-postmarketos-grate-dmavde1`.
`pgrep -af 'WPE|WebProcess|nura-browser|webkit'` => no matching process
(exit 1) at probe time. Existing 53 private runs were present, and
`qualification.lock` was present. Neither the active Sway/WayVNC session
nor the previous run directories were modified.

No source probe was injected into a running WPE process, no DMA-BUF
ownership records or independent Sway ROI records were obtained in G3.
No synthetic positive was supplied to the discriminator.
The prior G2 hardware/black/software receipts remain separate, as
recorded in `NURABROWSER-GPU-BOUNDARY-G2-4B7812-20261130.md`.

## Smallest unresolved fact

Does the *specific* CI-46192624297 private WPE WebProcess export a
changing GstGL-owned frame into a Wayland buffer that Sway actually
imports and presents, and at which ownership transition do pixels cease
to match? PID/window and monotonic frame correlation are still absent.

## Runnable G4 acceptance

1. Obtain exclusive private-candidate playback ownership and version/hash
   attestation; leave active release, compositor and WayVNC untouched.
2. Attach the opt-in swap probe to private WPE process as a *diagnostic*,
   noting if no swap event fires. Patch the actual media export callback
   if necessary for FBO glReadPixels + full-ROI hash, format/modifier/
   stride/fence/commit/release with frame ID and CLOCK_MONOTONIC.
3. Independently capture Sway-owned target ROI using the same clock,
   exact window identity, and hashes. Record both genuine sides in one
   raw, independently traceable JSON manifest and invoke
   `scripts/nurabrowser_gpu_boundary_discriminator.py`.
4. Include a black or llvmpipe falsification. Fix first *observed*
   loss boundary, retest. Only an independently evidenced compositor
   animation PASS may trigger original Tagesschau Play and 60s gate;
   1800s soak is conditional on 60s PASS.
5. Preserve rollback hashes, thermal/resource aborts and no-NEON ABI.
   No reboot, promotion, cache deletion, production or Sway mutation.

## Qualification

WPE_SOURCE=UNKNOWN; DMA_BUF=UNKNOWN; SWAY_ROI=UNKNOWN;
ORIGINAL_PAGE_60S=NOT_RUN; SOAK_1800S=NOT_RUN.
No physical PASS asserted. Probe source can be removed independently;
nothing was installed on the device for G3.
