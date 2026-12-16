# G4 — close actual WPE GstGL export to Sway ownership boundary

Parent OCP: NURALOUMI-20261130-NURABROWSER-GPU-BOUNDARY-G3-4B7812-20261130-94DBAF.
Generation G4; relength_remaining: 0; parallel: 1; priority: 96.
Repository nuraloumi. Read AGENTS.md, docs/qualification/NURABROWSER-GPU-BOUNDARY-G3-94DBAF-20261130.md and prior G2 report first.

Own the narrow unresolved fact: whether CI-46192624297 private WebProcess's actual GstGL-owned FBO produces frames exported by Wayland into Sway, correlated with compositor-owned ROI on one monotonic clock. Reuse scripts/nurabrowser_wpe_swap_probe.c solely as a diagnostic; it is NOT direct media FBO provenance. Find actual media export callback, instrument source FBO full ROI with GL identity, frame nonce, monotonic time, DMA-BUF format/modifier/stride/fence/commit/release; independently collect Sway ROI keyed to exact window/process/frame identity. Feed only independently traceable physical JSON into scripts/nurabrowser_gpu_boundary_discriminator.py. Include true black or llvmpipe falsification and fix first independently proven loss transition.

Authorized owner-designated physical .106 read/write for isolated private candidate with exclusive playback, existing trusted SSH identity. Preserve private CI candidate version and SHA, rollback hashes, no-NEON ABI, live release, Sway, WayVNC, all caches and other workers' artifacts. No reboot, firmware/kernel change, full rebuild, cache prune, release promotion or production mutation. Check lock ownership. Thermal/resource abort.

Only after real compositor-visible animation is verified open original Tagesschau livestream webpage, activate Play, collect 60 consecutive seconds of compositor-presented frame receipts and run scripts/nurabrowser_gpu_presentation_gate.py (average >=20 fps, rolling 5s >=15 fps, longest still gap <=1s). Attempt 1800s soak only following 60s PASS.

Deliver independently reproducible code, physical run IDs, positive and falsifying negatives, exact hashes/rollback, tests, unique gap or PASS report and canonical checkpoint. No fake source, synthetic pass, or prose-only recap. relength_remaining 0: do not dispatch children. If impossible record exact unresolved fact and runnable acceptance test.
