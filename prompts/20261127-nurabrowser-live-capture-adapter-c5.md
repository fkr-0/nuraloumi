# C5 — implement real bounded SL101 video evidence transport adapter

## Mission
Turn C4's fake-transport-only collector into an implementable, independently checkable physical observation adapter so a qualified 60s tagesschau video smoke can be collected without trusting caller-authored booleans. Produce code with mocked end-to-end verification now; preserve a running device test if any exists.

## Exact lineage and scope
- Project nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md, C4 report and tests.
- New governed isolated worktree `local-state/worktrees/nurabrowser-live-capture-c5-20261127` and branch `nurabrowser-live-capture-c5-20261127` from exact C4 commit `df41c09` (which includes I1+C1+C2+C3). Claim exclusive paths before writes. Preserve dirty main, other worktrees and M2 scope.
- Own only `scripts/nurabrowser_device_collector_c4.py`, `scripts/qualify_nurabrowser_video_soak_c3.py` as needed, C4/C3 tests, NEW C5 live SSH adapter, fixtures and tests, and `docs/qualification/NURABROWSER-LIVE-CAPTURE-C5-20261127.md`. No producer/build/GStreamer/CI source or packaging edits.

## Implementation, not just analysis
1. Examine actual repository browser control IPC, decoder frame telemetry, compositor frame capture and device identity interfaces to choose *real* evidence origins. Implement a separate opt-in production transport that uses OpenSSH with BatchMode, StrictHostKeyChecking=yes, pre-pinned known_hosts/identity, bounded commands/timeouts, nonces, PID/candidate lineage, monotonic timing, Play interaction receipt, actual presented-frame/player-time deltas, independent pixel/frame sample freshness and tagged child cleanup. Do not trust textual flags or self-consistent hashes as physical proof. Avoid uncontrolled shell interpolation and unbounded remote commands.
2. Make the collector persist raw observations/command receipts with exact candidate/root/source identity and have a separate validator read them. If independently provisioned attestation key or screenshot/capture origin is not available, clearly expose precise fail-closed code path and acceptance test; never mint synthetic AUTHENTICATED_DEVICE_SMOKE_PASS or mark device qualified. Preserve C4 distinction: smoke requires exact HOST_MEDIA_PREFLIGHT PASS but not MEDIA_CANDIDATE_READY; 1800s requires real smoke receipt + exact-once approval.
3. Add deep mocked tests for host-key mismatch, forged manifest/nonce, missing Play, stale/non-advancing frames or duplicated pixels, wrong candidate PID/root, stale samples >10s, external process cleanup attempt, timeouts/SSH errors, session replay and protected Sway/WayVNC/release invariance.
4. Provide an operator-safe, concrete command sequence for a bounded 60s smoke once M2/I2 candidate is ready; no arbitrary `--execute-device` green output and no device-side changes solely to set up this task.

## Verification and boundaries
- Run focused Python tests, CLI negative controls, `git diff --check`; record exact counts/status and falsifying controls. Production live operation remains UNRUN unless separately authorized and gate-qualified.
- DO NOT SSH/SL101, send Play/input, install/change packages, run a competing 60s or 1800s, touch compositor/WayVNC/seat, push, trigger CI or mutate any live session. The lane is code and mocked host verification while device work may be ongoing.
- Commit scoped implementation plus report on C5 local branch, exact SHA and recipe, checkpoint canonical OCP ID. No merge.

## Finite dispatch contract
relength_remaining=0; generation=G0. Deliver NEW working code/tests, or a single specific falsifiable missing device interface with exact failed test. NEVER dispatch children, retries, archived prompts or broad `chatgpt-ops go`; do not schedule review or integration. No fabricated physical evidence.