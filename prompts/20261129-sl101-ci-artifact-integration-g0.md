# Integrate clean GitHub CI artifact for next SL101 browser 60s video smoke

Third parallel NuraLoumi lane: integrate Rust CI green proofs, current WPE media qualification and video smoke contract into one SHA-pinned artifact gate. Poll active WPE worker plus two new sibling lanes; avoid overlap and write independent source/test/qualification paths first. Respect AGENTS.md, AGENT-LANES, media reuse-first and no-NEON.

Inspect GH run 46192624297 (53MB UNQUALIFIED), regular CI run 46192621230, existing 1Hz Play/compositor harness, ELF loader/plugin checks. Build local repeatable integration check with positive and negative cases (wrong SHA, missing video, ABI mismatch, unqualified artifact). Coordinate one reviewed upstream CI trigger only after exact source reviewed, safe Git state, permission and collaborator ownership. Verify actual GH Actions run success AND uploaded artifact digest, never equate local tests with remote green.

Prepare version-pinned 60s live page-Play runbook: device identity, rollback, exclusive SSH/session, Sway/WayVNC, resources/thermal abort, one-second media frames and independent compositor pixel hashes. Device currently offline; no physical operation, production promotion, flash, reboot, deep suspend, 30m soak or fabricated PASS. Final checkpoint names runnable exact next action.


## Canonical worker / follow-up contract
project: nuraloumi
lane: NURA-CI-ARTIFACT-INTEGRATION
parallel: 1
relength: 3
generation: G0
relength_remaining: 3
priority: 95
Use authenticated projmgrauth and the exact task identity from OCP dispatch. Read repository instructions, poll active workers, claim exact write paths, preserve dirty work/ownership, and checkpoint every substantive milestone plus final result. Never create legacy next.md, self-retry or duplicate dispatch.
Mandatory artifact-or-follow-up contract (relength_remaining: 3, generation: G0): Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact paths, positive verification, falsifying negative where applicable and test/source receipts. Prose-only recaps and fabricated proof are unacceptable. If not satisfied, record exact narrow gap and runnable test. If remaining budget is greater than zero, create and ACTUALLY dispatch exactly one canonical OCP child with remaining=3-1 and generation G1, preserve all authorization and ownership constraints, record unique prompt/task/delivery receipt. No siblings or duplicate sends. If remaining=0, STOP with evidence-backed BLOCKED/UNKNOWN. Ambiguous/failed native delivery => mark UNSENT/UNCERTAIN and do not bypass. On satisfaction checkpoint COMPLETE without failure child.
