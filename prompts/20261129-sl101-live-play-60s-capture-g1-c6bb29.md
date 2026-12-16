# G1 — integrate real tagesschau page Play and 1-Hz compositor receipts

project: nuraloumi
parent OCP: NURALOUMI-20261129-SL101-LIVE-PLAY-60S-CAPTURE-20261129-C6BB29
generation: G1
relength_remaining: 0
parallel: 1
priority: 96

## Goal and owned evidence

Read `docs/qualification/SL101-LIVE-PLAY-C6BB29-G0-GAP-20261129.md`, current AGENTS.md and existing C4/C5/C6 helpers in sibling worktrees. The physical SL101 is SSH-accessible, and private WPE+GStreamer candidate roots exist. Current `scripts/qualify_nurabrowser_nura_native.sh` has no actual HTMLMediaElement Play action and samples only every 10s. Fix this **specific harness integration defect** on a claimed new isolated path, verify positives and negatives, then perform exactly one owner-authorized 60s native browser test only if genuine safety and media prerequisites check out.

## Constraints

- Use authenticated Workspace Bridge, respect active GPU/SSH workers, claims and exclusive device session lock. Do not overwrite concurrent changes. Confirm target boot/model/user, source and recursive ARMv7-musl/ELF/media/no-NEON closure, Sway/WayVNC preserved, resource/thermal abort limits and exact rollback before device action.
- Private, reversible candidate only; use source-matched media runtime. The 53-MB CI run 46192624297 is UNQUALIFIED until actually verified. No production activation, `/opt/nuraloumi/current` switch, flash, reboot, deep suspend or 30-minute soak.
- Navigate real tagesschau.de in WPE, induce **actual Play**, distinguish programmatic vs physical input honestly, record 60 one-second monotonic media/caps/frame/process/temp/error receipts and independent moving compositor frame hashes. Record complete raw logs and cleanup, no fake PASS.
- If blocked by exact necessary dependency, build the smallest host/device runnable fix with positive and falsifying negative tests and a unique exact gap report; do not merely restate G0.

## Acceptance

- New durable code/evidence with exact paths and hashes. Positive/negative tests for missing Play and frozen compositor pixels.
- Actual page Play, 60s bounded on-device progressing media and visibly changing composited pixels, exclusive session, cleanup and release unchanged: only then claim PASS. Otherwise state exact failed gate and runnable remedy.
- If full source/CI/media/GPU gates and exact rollback independently pass, stage a rollback-capable release **review packet** only; no production switch without the guarded release decision.

**Mandatory artifact-or-follow-up contract (relength_remaining: 0, generation: G1).** Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact owner paths, positive verification, a falsifying negative where applicable, and test/source receipts. Prose-only recaps and fabricated device/CI proof are not acceptance. If blocked, record the smallest unresolved fact, attempted evidence and runnable acceptance test in a unique gap report. Since N=0, STOP with evidence-backed BLOCKED/UNKNOWN; never dispatch another child. Preserve all original safety/permission/ownership boundaries. Use the issued canonical task ID for `agent_checkpoint` and exact final receipt. No legacy next.md, siblings, duplicate dispatch or self-retry.
