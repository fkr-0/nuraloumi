# Qualify ARMv7 musl WPE video artifact without duplicating active worker

Active worker NURALOUMI-20261129-NURABROWSER-WPE-MEDIA-ELF-QUALIFICATION-20261129-D18236 already owns WPE media/ELF work. Inspect its checkpoint/claims/results first; coordinate and tackle a DISTINCT required artifact gap only. Own unique new qualification scripts/tests/docs paths; do not overwrite active .github/workflows/nurabrowser-wpe-musl-producer.yml, existing media build scripts or verifier files without ownership handoff.

Baseline 53MB CI run 46192624297 at d16a486 is UNQUALIFIED. Reuse cache/builds and check exact source SHA, WPE 2.54.2 vs 2.54.0-2, ARMv7-musl vs glibc, no NEON, recursive ELF loader/dependencies, GStreamer video plugin and real media capability. Test wrong-ABI/missing-plugin/incorrect-SHA negatives. Deliver artifact digest and independently repeatable closure report or narrow producer fix with tests. Avoid full rebuild unless truly required and capacity measured.

Device offline: NO physical test/deploy, switch, reboot, 30m soak, cleanup of shared Docker caches or release promotion. Pass precise artifact handoff to integration worker.


## Canonical worker / follow-up contract
project: nuraloumi
lane: NURA-WPE-ARTIFACT-CLOSURE
parallel: 1
relength: 3
generation: G0
relength_remaining: 3
priority: 97
Use authenticated projmgrauth and the exact task identity from OCP dispatch. Read repository instructions, poll active workers, claim exact write paths, preserve dirty work/ownership, and checkpoint every substantive milestone plus final result. Never create legacy next.md, self-retry or duplicate dispatch.
Mandatory artifact-or-follow-up contract (relength_remaining: 3, generation: G0): Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact paths, positive verification, falsifying negative where applicable and test/source receipts. Prose-only recaps and fabricated proof are unacceptable. If not satisfied, record exact narrow gap and runnable test. If remaining budget is greater than zero, create and ACTUALLY dispatch exactly one canonical OCP child with remaining=3-1 and generation G1, preserve all authorization and ownership constraints, record unique prompt/task/delivery receipt. No siblings or duplicate sends. If remaining=0, STOP with evidence-backed BLOCKED/UNKNOWN. Ambiguous/failed native delivery => mark UNSENT/UNCERTAIN and do not bypass. On satisfaction checkpoint COMPLETE without failure child.
