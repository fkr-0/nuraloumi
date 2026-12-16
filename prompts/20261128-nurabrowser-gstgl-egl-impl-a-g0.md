# Fix remaining source-backed WPE WebProcess GBM/EGL bootstrap bugs
## Canonical lane
project: nuraloumi
priority: 99
parallel: 1
relength: 3
generation: G0
relength_remaining: 3
context: NURALOUMI-20261128-NURABROWSER-GSTGL-EGL-DISPLAY-G0-20261128-6DCD21
This is one independent new G0 lane, NOT a child/retry of the previous relength=0 task.

## Common rules
Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md and active claims. Main is dirty. Create a unique governed worktree/branch and claim ONLY own paths; preserve workers' changes, coordinate .wsbridge notes. Pinned WPE 2.54.2 tar: target/wpe-source/wpewebkit-2.54.2.tar.xz SHA256 f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56. Require ENABLE_VIDEO=ON, USE_GSTREAMER=ON, USE_GSTREAMER_GL=ON. CPU-only diagnostic 90aa31b is not acceptance. No production SL101 binaries, Sway, WayVNC, Mesa collection, boot, power or session changes. Private device use only by sole DEVICE-RUNTIME owner with verified identity, bounded resources and rollback. No 30-min soak. Inspect caches and disk before builds; current host has only ~1.65 GiB free: native ARMv7 CI preferred, no unbounded local rebuild. Preserve private infrastructure details and credentials.

## Mandatory artifact-or-follow-up (relength_remaining=3, G0)
Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact paths, positive verification, falsifying negative, test receipts and commit. Prose-only recap/fabricated GPU proof is unacceptable. If unsatisfied, write a unique exact runnable gap report and dispatch EXACTLY ONE narrowly scoped canonical child with parent task ID, generation G1 and relength_remaining=2, preserving all safety/ownership boundaries. Verify actual child prompt, task ID and native delivery receipt; never duplicate, retry self or spawn siblings. If hard permission/capacity/ambiguous delivery blocks dispatch, report UNSENT/UNCERTAIN and stop without bypass. On satisfaction checkpoint COMPLETE with no child. Use exact canonical OCP agent_checkpoint at real milestones/hourly and final receipt.

## Assignment A: WPE EGL implementation
Start from commit 91dcb68 and branch nurabrowser-gstgl-drm-primary-discovery-20261128 (earlier fixes 40521d8 through b45b98f). Own scripts/patch_wpe_egl_bootstrap.py and scripts/test_patch_wpe_egl_bootstrap.py and your unique technical note. Do NOT edit producer CI script or GStreamer sink (B owns). Inspect real unpatched source WebProcessGLib, PlatformDisplayGBM, PlatformDisplaySurfaceless, GLDisplay, WPEDisplayWayland. Trace eglQueryString, eglGetPlatformDisplay, eglInitialize, config counts, EGL current context, DRM/GBM selection, driver failure and GLRenderer identity. Find and fix more genuine implementation defects, including false GPU success/negative paths; do not merely hide crashes. For each fix, add a test that demonstrably fails pre-fix and passes after. Include deliberate wrong EGL platform negative and software GL renderer negative. Apply guarded patch to pristine pinned 2.54.2 source and reapply to prove idempotence. Run from scripts/: python3 -m unittest -v test_patch_wpe_egl_bootstrap and python3 -m unittest -v test_wpe_musl_producer_ci; git diff --check. Commit branch nurabrowser-gstgl-egl-impl-a-20261128. Share exact SHA, paths, source anchors, test commands, compile-vs-device unknowns with integration D and checkpoint.