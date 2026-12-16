# Independently review NuraBrowser ARMv7 runtime, HLS and physical-device acceptance evidence (R2)

## Goal
Provide a second independent, fail-closed readiness review of the pinned I1 integration focused on actual ARMv7 artifact provenance, media runtime plugin closure, HLS frame progression and the SL101 60-second/1800-second gate. Report precisely what is proven and what is not; do not perform a device test.

## Immutable starting evidence
- Project nuraloumi: read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md and docs/AGENT-LANES.md, inspect current claims/worktrees.
- Review the exact source integration commit 8ff9d96 on branch nurabrowser-media-integration-i1-20261127 (verify full SHA/ancestor; do not silently track a moving head), based on published media CI commit 76aa5046ce1d1da1de691e126b2491cbc4ea9654.
- I1 task NURALOUMI-20261127-NURABROWSER-MEDIA-INTEGRATION-I1-20261127-254A28 recorded a **blocked** checkpoint; OCP reconciliation remained `running` at initial review. Do not modify lifecycle, resend or close it.
- Original GitHub Actions run 46029696057, job 140610091428 was in_progress with step 10 (native ARMv7-musl build), no uploaded artifacts at scheduling. Inspect **current** conclusion and job/artifact evidence from that exact run; if unavailable or failed, state that.
- C2 host WPE 2.54.2 direct HLS negative observed zero presented frames versus MP4 39-frame positive control. This is host-only diagnostic, not an SL101 run. C3 offline evidence validator's `--execute-device` still refuses (`device_adapter_not_integrated_no_ssh_permitted`). No authorized physical candidate, smoke, or 30-minute tagesschau24 soak exists.

## Review and bounded evidence
- Establish a separate isolated snapshot/worktree at 8ff9d96 with a local branch nurabrowser-media-review-r2-20261127 only for your report; preserve I1, R1, main (dirty and 41 unpublished commits) and other worktrees.
- Read C1 assembly logic and validate whether the **actual exact-run** CI artifact, if any, carries a complete private ARMv7-musl ELF/plugin/codec/WPE/GStreamer closure, SHA/architecture/ISA and dlopen inventory. Do not infer capability from compilation, workflow green status, or generic `gst-inspect` output. Record absent/unavailable checks as UNKNOWN/NO-GO, not success.
- Independently examine C2 diagnostics (MediaSource/HLS/codec/Play/monotonic frame signals) and C3's two distinct evidence gates: HOST_MEDIA_PREFLIGHT=PASS is prerequisite for at most one separately owner-authorized <=60s physical Play smoke; only observed decoded and monotonically advancing frames plus cleanup can yield MEDIA_CANDIDATE_READY=yes; only then could a separately authorized exact-once 1800s tagesschau24 soak be considered. Identify testable false positives and missing adapter/collector interface.
- If CI ends with a useful artifact, inspect safely in an isolated read-only review context using existing bounded scripts and fixture tests where possible; do not download from unauthorized sources, execute untrusted binary, SSH to SL101, install, deploy or run browser media against hardware. No CI reruns, pushes, PRs, remote writes, broad `chatgpt-ops go`, or old-prompt redispatch.
- Review remains valuable if CI is pending: record a temporal snapshot with exact timestamp, expected next evidence and blocking criteria. Never pretend 60s or 1800s device test ran.

## Acceptance and deliverable
- Write `docs/qualification/NURABROWSER-MEDIA-RUNTIME-GATES-REVIEW-R2-20261127.md` with exact run/job/artifact digest where available, source-identity checks, negative vs positive HLS controls, candidate/host/device/soak matrix, severity-ranked omissions, and explicit required acceptance evidence.
- Commit **only the review report** on its own local review branch based at 8ff9d96; if blocked before that, checkpoint honestly. Do not merge or modify source.
- Report final `agent_checkpoint` on the injected OCP ID and receipt. `complete` means the independent audit is finished even if HOST_MEDIA_PREFLIGHT and DEVICE_TEST remain NO-GO. Suggest next concrete tasks in the report; **never dispatch** them.
