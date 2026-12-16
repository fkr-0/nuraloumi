# G1 — complete SHA-pinned SL101 CI/media/video artifact integration

Parent OCP: NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G0-20261129-170D9B
Project: nuraloumi
Generation: G1; relength_remaining: 2; parallel: 1; priority: 95.

Continue the existing G0 work, not a duplicate implementation. Read AGENTS.md,
ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md,
docs/AGENT-LANES.md and the exact G0 checkpoint. Inspect:
`scripts/verify_sl101_ci_video_integration.py`,
`scripts/test_verify_sl101_ci_video_integration.py`,
`docs/qualification/SL101-CI-VIDEO-INTEGRATION-170D9B.md`.

Poll and coordinate active Clippy owner
NURALOUMI-20261129-CI-RUST-CLIPPY-GREEN-G0-20261129-07B921 and active
WPE/media-ELF owners before any modifications. Preserve their dirty work and
claims. Your lane owns the independent SHA/digest integration and evidence
review; do not take over Rust or WPE implementation paths. Use the canonical
OCP task delivered to your tab, no legacy next.md, no duplicate dispatch.

Goal: turn G0's verified local structural checker into one reviewer-usable,
genuine GitHub CI artifact evidence gate. The earlier Rust CI run 46192621230
failed Clippy; WPE run 46192624297 succeeded but its 53MB archive is
UNQUALIFIED and cannot pass. Current checkout has concurrent edits; do not
push or trigger until exact reviewed SHA, clean safe state and collaborator
ownership permit a single upstream run. Verify *actual* remote Rust CI green,
WPE ELF/video qualification, GitHub artifact name/digest and exact SHA. Never
mislabel local tests as remote green or synthetic receipts as SL101 Play.

Produce NEW durable code/test or qualification evidence beyond G0: ideally
fetch-and-check GitHub run/artifact metadata automatically (read-only and
deterministically fixture tested), reject wrong SHA, missing artifact, ABI,
media plugin/loader closure, unqualified 53MB candidate, and missing device
Play/compositor provenance. Add live-source receipts only if they exist.
Retain a version-pinned 60s runbook and specific next runnable action.
Device may be offline; no physical action, promotion, flash, reboot, deep
suspend, 30m soak or fabricated PASS. Respect ARMv7-musl/no-NEON, media
reuse-first, protected Sway/WayVNC and thermal/resource abort.

Run positive and falsifying tests; review diff, checkpoint milestones and
final exact paths and outcomes. On complete satisfaction, checkpoint COMPLETE.
Otherwise dispatch exactly one canonical G2 child with remaining=1 if native
delivery can be independently confirmed; ambiguous delivery is UNSENT and
must not be bypassed.
