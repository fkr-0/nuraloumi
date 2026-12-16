# M2 — repair and actually assemble NuraBrowser ARMv7 media runtime closure

## Mission
Fix the concrete R2/M1 finding: the published ~130 MB WPE musl tar has no staged GStreamer runtime plugin directory, so tagesschau H.264/AAC/HLS playback has no qualified decoder/demux closure. Deliver executable build/assembly changes and a verifiable private closure, not another review-only report or falsely green manifest.

## Exact lineage and scope
- Project nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md and relevant qualification scripts.
- New governed isolated worktree `local-state/worktrees/nurabrowser-media-closure-m2-20261127` and branch `nurabrowser-media-closure-m2-20261127` from exact M1 commit `6a516c5cb29b6fff3a45af11605c4c060c0cdc5a` (which includes I1+C1+C2+C3). Claim exclusive paths before writes. Preserve existing dirty main/unpublished commits, parallel C5 worktree and all older branches.
- Own media producer/packager only: `scripts/ci-build-nurabrowser-wpe-musl.sh`, `scripts/assemble_nurabrowser_media_closure_c1.py`, `scripts/verify_nurabrowser_media_candidate.py`, corresponding producer/closure/verification tests, and NEW M2-specific scripts/fixtures/report. No C3/C4 collector or device harness edits. Avoid rewriting stale prompts.
- Exact existing GitHub workflow run `46029696057` source `76aa5046` predates the C2 source probe. R2 `f056802` inspection found real WPE binaries but no `stage/usr/lib/gstreamer-1.0/`, `libgstlibav.so`, HLS/MPEG-TS plugins or provenance cache. DO NOT label old artifact M1/C2-qualified.

## Implementation, not just analysis
1. Inspect actual existing builder, local toolchain/cache, WPE+GStreamer build outputs and 2026-11-27 artifact inventory. Make the producer stage correct ARMv7-musl GStreamer plugin binaries and recursively needed libraries, including hls/ts/qtdemux plus H.264 and AAC decoders if build components exist. Set and verify explicit gst plugin paths and trusted loader/search paths in the private invocation. Do not substitute host x86_64 libs or assume system plugins exist on SL101.
2. Fix concrete packaging/build defects you can reproduce; add deterministic staging/loader/manifest logic and failing-then-passing tests. If build dependencies or build CI are unavailable, implement reproducible command/recipe with a falsifying negative against the exact old artifact, and report the smallest missing *artifact/toolchain*, not generic errors. Prefer a real local output over paperwork; do not invent a tarball.
3. Check C2 engine source identity, CMakeCache feature support, ELF interpreter/NEEDED, hardfloat ABI, no NEON and registered factories (target-executed if actual runner exists). Separate static closure verification, target loader probe, host HLS/MP4 frame progression and physical device Play as independent evidence. A probe JSON from the same producer is not independent authentication.
4. Produce the precise next command(s) for a new M1/M2 descendant private artifact and HOST_MEDIA_PREFLIGHT gate. Only report PASS if actual complete artifact and runtime loader/factory checks genuinely pass.

## Verification and boundaries
- Run focused unit/integration tests and `bash -n`, `git diff --check`; record counts and exact exit codes. Include negatives: old artifact missing plugins, incomplete symlink/NEEDED closure, forged factory flags, wrong ELF ABI, no-NEON violation and plugin path escape.
- No SSH/SL101 access, no video Play, no second 60s, no 1800s test, no production install/symlink mutation, no compositor/WayVNC/kernel/Mesa modifications, no push or remote CI trigger without new authorization. This lane must not interfere with any 60s on-device run.
- Commit scoped implementation plus `docs/qualification/NURABROWSER-MEDIA-CLOSURE-M2-20261127.md` to M2 local branch; report exact SHA and runnable acceptance commands. Do not merge. Checkpoint through injected canonical OCP ID.

## Finite dispatch contract
relength_remaining=0; generation=G0. Deliver a NEW code/test artifact or exact falsifiable blocked fact, no prose-only success. NEVER dispatch children, retries, archived prompts or broad `chatgpt-ops go`; do not schedule a reviewer or integration. Complete with honest outcome, receipt, branch/commit/tests.