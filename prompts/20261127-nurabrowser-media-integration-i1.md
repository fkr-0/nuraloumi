# Integrate the three independently verified NuraBrowser Media lanes (I1)

## Exact dependencies — no early dispatch
This prompt is authorized for exactly one fresh integration task, only AFTER all of the following canonical OCP tasks have independently reached terminal complete with real branch commit SHA and test logs:
- C1 NURALOUMI-20261127-NURABROWSER-MEDIA-CLOSURE-C1-20261127-970250
- C2 NURALOUMI-20261127-NURABROWSER-HLS-CAPABILITIES-C2-20261127-8B2891
- C3 NURALOUMI-20261127-NURABROWSER-MEDIA-SOAK-HARNESS-C3-20261127-888829
The conductor's exact-once watch dispatches this prompt after checking checkpoint and OCP lifecycle evidence. Do not dispatch follow-on OCP tasks yourself. Cancelled/archived pre-20261127 prompts are NEVER retryable and broad chatgpt-ops go is forbidden.

## Goal
Fully integrate source, tests, artifact assembly, HLS/MediaSource capability instrumentation, isolated SL101 video validation harness and release gating into ONE reproducible, reviewable ARMv7-musl NuraBrowser candidate branch. Provide an honest final PASS/NO-GO matrix; never equate host checks with actual moving video.

## Starting point and exclusive scope
- Project nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md, git and claims before edits.
- Published isolated base branch nurabrowser-media-ci-20261127 starts at 76aa5046ce1d1da1de691e126b2491cbc4ea9654; CI run 46029696057 is independent and may complete or fail. Verify exact ref/source and record outcome.
- Preserve dirty local main with 41 unpublished commits, all unrelated docs and source edits. Never cherry-pick from main by accident. Create fresh owned worktree local-state/worktrees/nurabrowser-media-integration-i1-20261127 on new branch nurabrowser-media-integration-i1-20261127 from exact published media base.
- Read the three exact OCP checkpoints and confirm worker branch ancestry, commits, staged diffs, unit/negative tests, no file overlap and no permission/safety errors. Do not trust prose alone. Import only independently verified, scoped commits (prefer git cherry-pick), detect conflicts and stop on uncertain provenance.
- Independent conductor review already re-ran C1's 14 negative tests and C3's 15 negative tests (both green), but identified incomplete acceptance: C1 commit 67f1197 is host-only and has no actual ARMv7 CI artifact/plugin-registration/dlopen proof. C3 commit 0999593 implements only an offline evidence validator; its --execute-device always refuses with device_adapter_not_integrated_no_ssh_permitted, and requiring media_candidate_ready=true already for the 60s smoke would create a circular gate. Treat both as valuable PARTIAL foundations, not complete working media support. Full I1 integration MUST implement the missing bounded adapter/collection interface and correct HOST_MEDIA_PREFLIGHT -> 60s smoke -> MEDIA_CANDIDATE_READY -> separate 1800s dependency sequence, with mock tests; do not claim actual hardware evidence until performed.
- Integration owner may edit the new integration worktree's scripts/CI/tests/docs after claims. Do not overwrite any contributor's open worktree.
- Do not push main, create public PR, or ship SL101 production packages without a separate owner-confirmed release decision. No production device install, symlink, kernel, compositor/WayVNC or NuraPlayer changes.

## Integration and acceptance
1. Run all tests provided by C1/C2/C3 plus python3 -m unittest scripts/test_wpe_musl_producer_ci.py scripts/test_verify_nurabrowser_media_candidate.py -v, shell syntax, relevant browser-engine host tests, git diff --check. Record exact command return statuses and skip reasons.
2. Verify integrated API/CLI interfaces end-to-end with synthetic fixtures: GStreamer ELF/plugin inventory feeds feature preflight; WPE capability instrumentation distinguishes HLS/MSE/Play/frames; candidate hash/provenance and health limits feed C3's device harness. Fail closed on missing/stale data and negative controls.
3. Examine GitHub media CI 46029696057, exact source SHA and artifact digest if success. A successful compile does not qualify plugin, sandbox, decoder, ISA or real hardware video. If CI failure or missing produced runtime artifact, report precise blocker and do not perform device run.
4. Apply TWO DISTINCT fail-closed gates, avoiding circular prerequisites: (a) HOST_MEDIA_PREFLIGHT=PASS requires exact new private ARMv7 root, complete C1 hash/ELF/ISA/plugin closure, C2 observable instrumentation, sandbox and safe candidate identity; this alone permits considering the owner-authorized isolated <=60s SL101 real-Play smoke through C3, NEVER the 1800s test; (b) MEDIA_CANDIDATE_READY=yes requires that actual <=60s smoke has demonstrated decoding, monotonically advancing frames and safe cleanup. Only then may the separate exact-once 1800s tagesschau24 dispatch proceed. A mere green build or a successful page load is NO-GO; the integration worker must not self-dispatch a second OCP task or start competing device soaks.
5. Produce docs/qualification/NURABROWSER-MEDIA-INTEGRATION-I1-20261127.md with exact commit SHAs, tests, negative-control results, build/artifact IDs, HLS/codec/Wayland/Sway/thermal/ISA/sandbox evidence and individually justified READY/NO-GO gate. Keep original qualification reports untouched.

## Deliver
- One committed integration branch SHA with reviewed composed diff, or an honest blocked checkpoint. NO automatic descendant OCP tasks; all future dispatch must be owner/conductor authorized. Checkpoint at milestones and terminal status using this exact OCP task ID. Do not push/merge release branch.
