# Implement independent GPU-positive and wrong-platform-negative regression oracle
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

## Assignment C: independent falsification/verification
Start with WPE 91dcb68, GST 733c884, existing pipeline frame tests on branch nurabrowser-gstgl-pipeline-g0-20261128. Implement a runnable verification oracle for combined WPE/GStreamer-GL hardware success: successful GBM/native DRM EGL display and eglInitialize, valid GLES2 current context on correct display, reject software renderer (llvmpipe/softpipe/swrast), GstGL factories/context and advancing decoded AND presented frame metrics with bounded time. Own unique new scripts/verify_nurabrowser_gstgl_gpu_candidate.py, scripts/test_verify_nurabrowser_gstgl_gpu_candidate.py, docs/qualification/NURABROWSER-GSTGL-GPU-FALSIFICATION-20261128.md; no overlap with existing untracked generic verifier files. Do NOT edit A or B implementation files. Provide deterministic positive fixture plus explicit WRONG_EGL_PLATFORM, EGL_NO_DISPLAY, EGL_NO_CONTEXT, software GL, disabled feature, and stagnant frame negatives; negatives exit nonzero and positives pass. Synthetic fixtures must not masquerade as physical SL101 proof. Device use ONLY coordinated DEVICE-RUNTIME private bwrap lane; create real-device integration recipe and before/after crash/frame log fields without changing the device. Commit branch nurabrowser-gstgl-gpu-negative-verify-c-20261128; share SHA/test commands and checkpoint with D.