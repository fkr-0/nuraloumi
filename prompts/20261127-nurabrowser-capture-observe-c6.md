# C6 — implement device-side read-only video telemetry helper for C5

## Evidence-backed gap
I2 commit a532711a46a69abe3bb4b930e312185a1cdfa9b4 is host-green (79/79). C5 proved the qualified device capture helper is absent. C2 engine already emits bounded NURA_MEDIA_C2 metadata every second (playingEvent, currentTime, presentedFrames). Implement a real read-only bridge from candidate engine/process/compositor observations into C5, not another review or user-authored boolean.

## Scope and ownership
- Project nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md, C5 qualification report and exact C5 transport/validator.
- Governed isolated worktree local-state/worktrees/nurabrowser-capture-observe-c6-20261127 and branch nurabrowser-capture-observe-c6-20261127 from exact I2 a532711a46a69abe3bb4b930e312185a1cdfa9b4. Claim paths before writing. Preserve dirty main and all other branches.
- Own NEW scripts/nurabrowser_capture_observe_c6.py, scripts/test_nurabrowser_capture_observe_c6.py, strictly necessary engine C2 telemetry emission/receipt tests and docs/qualification/NURABROWSER-CAPTURE-OBSERVE-C6-20261127.md. Do not edit M2 builder, M1 verifier, C5 client/validator or old prompts.

## Functioning host-testable helper
1. Implement strictly read-only --observe identity|protected|process|play|sample|cleanup_audit interface matching C5 bounded JSON request/response protocol. Inspect C5 CLI and align fields; reject unknown arguments and shell/path injection.
2. Bind observations to explicit private candidate sandbox and PID lineage; read fresh NURA_MEDIA_C2 records from a dedicated candidate log, not a caller-supplied JSON assertion. Check log inode/ownership/size/timestamp, monotonic timing, process PID, Play event and advancing currentTime/presentedFrames. Distinguish unavailable getVideoPlaybackQuality from zero actual frames.
3. Read real proc process/memory/thermal data where available. For compositor-origin frames, use an existing native capture interface only if genuinely present with independent capture timestamp and pixel hash; fail closed when source unknown/stale. Observe protected Sway/WayVNC/release PIDs without killing anything.
4. Never mint signatures or a trusted smoke receipt; C5 signer trust root still separately provisioned. Helper yields truthful raw observation only. Nonces/sequence bind requests but do not authenticate physical origin by themselves.
5. Add offline fixtures mocking proc/log/capture bytes, with falsifying negatives for forged log, wrong PID ancestry, stale samples, missing Play, frozen frames, wrong root, symlink escape, absent compositor capture, malformed nonce and protected process divergence. Run focused unit tests and git diff --check with exact results.

## Safety and delivery
- NO SSH/SL101, install, launch, input, second 60s or 1800s test, production/root/symlink/Sway/WayVNC changes, remote CI or push. Synthetic is not physical evidence.
- Commit scoped code/tests/report to C6 branch, exact SHA, acceptance path and remaining physical adapters. Do not merge. Checkpoint through canonical OCP task ID.
- relength_remaining=0, generation=G0. NEVER dispatch child, retry, archived prompt, reviewer or broad chatgpt-ops go. No prompt snowball.
