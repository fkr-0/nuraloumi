# G2 physical source-FBO oracle — exact boundary remains open

OCP `NURALOUMI-20261130-SL101-GPU-BOUNDARY-G2-F8B029-20261130-4B7812`;
parent `NURALOUMI-20261130-SL101-GPU-PRESENTATION-G1-21CF83-20261130-F8B029`.

## Reproducible implementation

`scripts/nurabrowser_g2_egl_source.c` creates an actual 64×64 GLES2
`GL_RGBA4` source renderbuffer attached to a framebuffer, animates red,
green and blue at nominal 24 Hz for 72 frames, performs `glFinish` and
`glReadPixels`, and writes monotonic per-frame JSONL containing pixel count,
FNV32 color digest and GL error. `--black` is a falsifying negative.
No Wayland window, media decode, production process or compositor is launched
by this oracle. The source pixel proof is explicitly **not** a DMA-BUF or
compositor presentation proof.

Physical run directory (device-local, private):
`/home/user/.local/state/nura-sandbox-qualification-20261127/runs/g2-4b7812-source/`.

Rebuild on the physical owner-designated `.106` after transferring source:

    gcc -O1 -Wall -Wextra -std=c11 source.c -o source -lEGL -lGLESv2

Run with the existing private Grate Mesa and libdrm `LD_LIBRARY_PATH`,
`LIBGL_DRIVERS_PATH` and `MESA_LOADER_DRIVER_OVERRIDE=grate`; capture stderr
separately. Repeat with `--black`, and run once with system libraries as the
software control. These three tests were actually executed on `.106`.

## Physical observations

| Receipt | Real GL identity | Frames | Source pixels | GL errors |
|---|---|---:|---|---|
| hardware.jsonl | Grate / Tegra | 72 | 4096 nonblack each; RGB digest cycles | 0 each |
| black.jsonl | Grate / Tegra | 72 | 0 nonblack each; constant digest | 0 each |
| software.jsonl | Mesa / llvmpipe | 72 | software control; not GPU evidence | 0 each |

Hashes (SHA256 as measured on device):

- binary `c2bafb3eea10b94b86ddac7b6ec640296ca7f3190da032e5ce355a2daa56e850`
- source `55ae563112386ab60427fd9a55a527facf22ee0cc71eb7c831b5d05946132dd0`
- hardware JSONL `b3b314d050baf1141fd0ad6d1e6f90a3c16c59fca720279c8c787f186f20b85a`
- black JSONL `6501985ff1247aaea7e0eb530edee2c02c03a32bba3d74f67cc1e01ed01d566f`
- software JSONL `16bd8334c90e7d39903ed3d2ea32d3d338763d75a9ed042ca824ee9d7a1a0ff9`

The hardware renderer identity was independently corroborated with physical
`eglinfo -B` under the private Grate libraries; system Wayland EGL instead
reported llvmpipe. The real kernel was
`7.0.1-postmarketos-grate-dmavde1`. Sway PID `1430` and WayVNC PID `1469`
remained running afterwards; production symlink still pointed to the
pre-existing release. No release, reboot, session replacement or cache prune.

## First proven boundary and remaining work

This falsifies the hypothesis that all private Grate GLES2 source pixels are
black. It **does not** locate the original WPE/GstGL presentation failure:
the source oracle is an isolated pbuffer and has no Wayland DMA-BUF commit.
Hardware GR3D job counters, format/stride/fence/release, WPE source FBO
readback and Sway-owned ROI on a shared clock were not captured. Therefore
there is no honest observation JSON satisfying the discriminator's dual
independent-probe contract. Do not substitute these single-boundary receipts
as a `BOTH_ANIMATED` classifier PASS.

`GPU_SOURCE_FBO=PASS` (isolated oracle only);
`WPE_SOURCE=UNKNOWN`; `DMA_BUF=UNKNOWN`; `SWAY_ROI=UNKNOWN`;
`TAGESSCHAU_60S=NOT_RUN`; `SOAK_1800S=NOT_RUN`;
`PRODUCTION_UNCHANGED=YES`. Device rollback: remove only the isolated
`g2-4b7812-source` test directory if desired; no active release rollback
needed. Preserve it until evidence collection completes.

Exact G3 acceptance: modify the existing private WPE/Wayland candidate to
emit actual browser-owned source pixel and DMA-BUF lifecycle receipts, match
these to Sway ROI captures using one monotonic clock and an explicit
black/compositor-negative control, and run the discriminator on genuine
cross-boundary JSON. Only if `BOTH_ANIMATED` with independently supported
provenance, attempt the original-page 60s presentation gate; 1800s remains
conditional. Never claim a physical PASS from this isolated source oracle.
