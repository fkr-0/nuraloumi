# Implement a bounded authenticated SL101 video evidence collector with forged-receipt rejection (C4)

## Goal
Implement a testable, *host-only at this stage* SL101 browser-video collector/receipt protocol that fixes R1's concrete C3 false-positive provenance gap and separately enforces 60-second smoke and 1800-second soak admission. Deliver code, negative fixtures, and an honest device-NOT_RUN gate, not a fabricated pass.

## Starting point and coordination
- Project nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md and docs/AGENT-LANES.md; inspect concurrent claims/branches.
- Exact I1 integrated source 8ff9d9677d5b02c85dd63a4a1d1e49fd3adb06b6; C3 verifier scripts/qualify_nurabrowser_video_soak_c3.py and tests; I1 corrected smoke manifest to require host_media_preflight PASS, soak to require media_candidate_ready true.
- Independent R1 report in commit 36bc3aa48c3a340bbb47157508f7df34e44c7d24 proves both offline 60s and 1800s evidence can be accepted with caller-fabricated booleans and matching unkeyed SHA-256; this is NOT physical proof. Review docs/qualification/NURABROWSER-MEDIA-INTEGRATION-REVIEW-R1-20261127.md via git show if absent in your base.
- Current C3 `--execute-device` always refuses and its CLI applies `--media-candidate-ready=yes` even to a smoke attempt; fix the phase admission design without weakening the safe refusal before an authenticated collector is complete. Prior static page 1805s was NOT video playback.
- M1 parallel worker owns CI/producer/C1/HLS source family; do not edit those files. R2 scheduled reviewer works pinned I1 only and must remain independent.

## Exclusive implementation scope
- Use a governed isolated worktree local-state/worktrees/nurabrowser-media-collector-c4-20261127, branch nurabrowser-media-collector-c4-20261127 from exact 8ff9d96; claim exclusive C3 file, tests, NEW collector/receipt support code, fixtures and own report.
- Implement an explicit bounded collector interface with dependency-injected/fake SSH/process/frame/sensor transports for tests. It must bind each emitted receipt to an externally authenticated device/session identity, exact candidate SHA, observed launch/Play command receipt, monotonic sample clock, actual presented-frame and compositor-frame origins, process PID lineage, cleanup and original release/Sway/WayVNC state. Never trust caller-supplied `probe_authenticated=true` or unkeyed sample hashes as proof of physical origin. Select a minimal honest trust model; if a real externally pinned trust root is unavailable, refuse to attest physical PASS and explain that exact gap.
- Separate admission:
  1. Smoke <=60s only after HOST_MEDIA_PREFLIGHT=PASS for exact root, device identity, private sandbox and authorization; smoke NEVER requires media_candidate_ready=yes.
  2. MEDIA_CANDIDATE_READY=yes requires authenticated physical smoke with genuinely advancing decoded/presented frames and safe candidate cleanup, not offline fixture result.
  3. Soak 1800s requires the exact signed/authenticated smoke-to-candidate/session binding and separate exact-once conductor approval; never allow an arbitrary boolean to satisfy that.
- Enforce <=10s observation gap, browser RSS <700 MiB, MemAvailable >100 MiB, CPU <70C, skin <60C, no repeated decode errors, stalled frames, process/session divergence or premature termination. Cleanup only explicitly tagged candidate descendants, preserving release, compositor, WayVNC and unrelated processes.
- Create strict falsifying fixtures for forged manifest+samples SHA (R1 countermodel), wrong candidate/host identity, reused smoke receipt for another candidate/session, missing Play, stagnant frames, stale capture, failure cleanup, false preflight and premature soak. Positive fixtures may prove protocol behavior only and must be labeled SYNTHETIC, never DEVICE_PASS.
- Avoid speculative crypto: do not embed secrets/test keys as production trust roots or claim SSH authentication from textual flags. If complete authenticated live capture requires unprovided integration, deliver a minimal working bounded host adapter plus explicit gate and accepted mock tests, then checkpoint the remaining real-device integration gap.

## Verification and safety
- Run `python3 -m unittest scripts/test_qualify_nurabrowser_video_soak_c3.py -v` plus new collector/receipt tests, `git diff --check`, relevant CLI --help/dry-run negatives; record exact exit statuses.
- Do NOT invoke SSH, connect to physical SL101, install packages, start browser, send input, run 60s or 1800s video, reboot, alter production symlinks or Sway/WayVNC, modify kernel/Mesa/VDE, trigger CI, push or dispatch follow-ups. This task authorizes implementation and mocked verification only; real device test waits on separately qualified candidate.
- Preserve main dirty/unpublished commits and all other worktrees. Distinguish verified code/test proof from future physical run.

## Deliver
- Commit scoped collector/receipt code, tests and docs/qualification/NURABROWSER-MEDIA-COLLECTOR-C4-20261127.md on your local branch; no merge.
- Checkpoint using the injected canonical OCP task ID at milestones and terminal complete/blocked with concrete artifacts. Complete means bounded collector code/tests delivered; DEVICE_TEST remains NOT_RUN.
- No automatic descendants or review dispatch.

## Bounded artifact-or-follow-up contract
**Mandatory artifact-or-follow-up contract (relength_remaining: 0, generation: G0).** Deliver a NEW durable, independently reproducible satisfaction-level artifact appropriate to the task, with exact owner paths, positive verification, a falsifying negative where applicable, and test or source receipts. A prose-only recap, fabricated proof, synthetic evidence misrepresented as production, or an unverified worker claim does not satisfy the task. If no such artifact can be produced, record the smallest exact unresolved fact, attempted evidence and a runnable acceptance test in a unique gap report. If N is greater than zero, you MUST create and actually dispatch exactly one narrowly scoped new canonical OCP child with relength_remaining=N-1 and generation=G+1; copy this contract and all safety, permission and ownership boundaries verbatim into that child. Record the child's unique prompt file, task ID and actual native delivery receipt in your checkpoint. Never dispatch siblings, self-retry, or a child already delivered. If N is zero, STOP with evidence-backed BLOCKED/UNKNOWN; never make another child. If a hard native capacity/permission failure or ambiguous delivery prevents dispatch, retain the unique child prompt, report its exact unsent/uncertain status and fail closed without bypassing, duplicating or pretending delivery. On satisfaction, checkpoint COMPLETE without a failure child; unresolved unrelated facts remain UNKNOWN.
For THIS task N=0. **No child or follow-up dispatch, no retry of older/archived prompts, and no broad chatgpt-ops go**. Record recommended further work only in the report.
