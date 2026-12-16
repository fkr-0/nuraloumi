# Independently review the pinned NuraBrowser media integration code and safety gates (R1)

## Goal
Deliver a skeptical, reproducible code/ABI/closure audit of the exact committed I1 media integration. Verify that C1, C2 and C3 compose and reject false-positive candidate readiness; do not turn a partial integration into a release claim.

## Immutable starting evidence
- Project: nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md and docs/AGENT-LANES.md before implementation; respect active claims/worktrees.
- Base ARMv7 media branch commit: 76aa5046ce1d1da1de691e126b2491cbc4ea9654.
- Integrated local branch nurabrowser-media-integration-i1-20261127 must point to 8ff9d96 (verify full SHA and ancestry before proceeding; if moved, report a provenance blocker and do not silently retarget).
- I1 canonical task NURALOUMI-20261127-NURABROWSER-MEDIA-INTEGRATION-I1-20261127-254A28 has a blocked final checkpoint; OCP running vs checkpoint blocked has been observed. Inspect both; do not close, resend or modify I1.
- Integrated cherry-picked commits: C1 9ca73e2 from 67f1197; C2 62d8459 from 9e1ca8f; C3 0457208 from 0999593; integration 8ff9d96. Source report is `git show 8ff9d96:docs/qualification/NURABROWSER-MEDIA-INTEGRATION-I1-20261127.md`.
- At scheduling time CI 46029696057 still building, zero artifacts; missing authenticated SL101 collector means HOST_MEDIA_PREFLIGHT=NO-GO and DEVICE_TEST=NOT_RUN.

## Review scope and safety
- Create one isolated governed read-only source snapshot/worktree from exactly 8ff9d96, with a new branch nurabrowser-media-review-r1-20261127 if needed solely to commit your report. Never edit the I1 worktree, main or C1/C2/C3 worktrees; main has 41 unpublished commits and unrelated dirty files.
- Inspect committed integrated source/tests and CLI contracts, not just prose. Compare ancestry/file inventory, static ARMv7 ISA/NEON and ELF/plugin closure design, plugin registration/dlopen behavior, manifest/hash provenance, sandbox preflight, C2 HLS/MSE/Play/frame progression oracles, C3 smoke-versus-soak prerequisites and stale/missing evidence rejection.
- Re-run the exact five-module integration test suite:
  `python3 -m unittest scripts/test_assemble_nurabrowser_media_closure_c1.py scripts/test_verify_nurabrowser_media_candidate.py scripts/test_probe_nurabrowser_hls_caps_c2.py scripts/test_qualify_nurabrowser_video_soak_c3.py scripts/test_wpe_musl_producer_ci.py -v`
  and `bash -n scripts/ci-build-nurabrowser-wpe-musl.sh`, `git diff --check`; record actual exit codes and negative controls.
- Independently inspect whether host preflight can be bypassed with a synthetic receipt, stale hash, missing plugin, absent frames or mislabeled 60s/1800s evidence. Any untested hypothesis must be labeled UNKNOWN, not PASS.
- This is a **review**, not a fix: do not alter product source, merge, push, launch CI, access SL101/SSH, mutate active sessions, deploy, start video or dispatch downstream work.
- Never use broad `chatgpt-ops go`, requeue archived/old prompts, or retry I1; no follow-up dispatch. If another reviewer is active, keep separate report files and worktrees.

## Acceptance and deliverable
- Write a separate `docs/qualification/NURABROWSER-MEDIA-INTEGRATION-REVIEW-R1-20261127.md` containing precise commit ancestry, test results, concrete file/line findings, severity, negative checks, unresolved risks and a PASS/PARTIAL/NO-GO matrix. It must explicitly distinguish unit-test success from runtime/SL101 evidence.
- Commit **only that report** on a new local review branch based at 8ff9d96, or checkpoint blocked with reasons if an isolated worktree or claim is unavailable. Do not merge review branch yourself.
- Checkpoint at the evidence and report milestones via the injected exact OCP task ID, and finish with a final `agent_checkpoint` and receipt; `complete` means review performed, not media product READY.
- Record optional recommended follow-up work in the report, but **do not create or dispatch any OCP tasks**.
