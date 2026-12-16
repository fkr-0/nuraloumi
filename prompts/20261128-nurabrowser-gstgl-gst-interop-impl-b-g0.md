# Fix remaining GStreamer-GL media producer and EGL interop bugs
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

## Assignment B: GST-GL implementation
Inspect existing GST-PIPELINE commit 733c884 and branch nurabrowser-gstgl-pipeline-g0-20261128 (tip 58fddb9), and WPE 91dcb68. Own scripts/ci-build-nurabrowser-wpe-musl.sh, scripts/test_wpe_musl_producer_ci.py, relevant GStreamer interop/GL tests/source after claims. Do NOT edit A's scripts/patch_wpe_egl_bootstrap.py nor D's .github/workflows/nurabrowser-wpe-musl-producer.yml. Trace EGL/GLES GstGL native display/context sharing, gst_gl_context_fill_info, decode/sink negotiation, media feature switches, plugin packaging/factories and real frame presentation. Fix real source-backed bugs with a falsifying test and passing regression; don't accept process survival, CPU-only, or stagnant video frames. Inspect CMakeCache, not only echoed flags: ENABLE_VIDEO=ON, USE_GSTREAMER=ON, USE_GSTREAMER_GL=ON. Check GL factories/required optional GStreamer factories and patch source SHA guard. Run python3 -m unittest -v test_wpe_musl_producer_ci and relevant HLS/GstGL tests plus git diff --check. Commit branch nurabrowser-gstgl-gst-interop-impl-b-20261128. Provide exact SHA and integration recipe to D, artifact receipts and checkpoint.