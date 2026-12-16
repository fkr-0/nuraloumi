# Fix regular NuraLoumi Rust CI Clippy and green checks

Earlier GH Actions run 46192621230 on d16a486 passed Format/Check/contracts/Test but failed Clippy; old task had no checkpoint. Inspect real latest workflow/log. Reproduce actual defects, fix minimally under Rust crates/tests owned by this lane; read ROADMAP, DESIGN, docs/ARCHITECTURE, docs/CONTRACTS, docs/AGENT-LANES. Preserve no-NEON ARMv7 and Pixman fallback.

Three parallel project lanes are assigned; avoid media producer workflow and scripts being edited by existing WPE qualification worker. Coordinate claims/commits and do not push unreviewed shared work or access device.

Acceptance: cargo fmt --check, cargo check --workspace, cargo test --workspace, cargo clippy --workspace --all-targets -- -D warnings (record unavailable tool precisely). Include targeted failure reproduction, regression, scoped source SHA and verified evidence. Report local green separately from remote CI green; CI integration lane coordinates official artifact trigger.


## Canonical worker / follow-up contract
project: nuraloumi
lane: NURA-CI-RUST-GREEN
parallel: 1
relength: 3
generation: G0
relength_remaining: 3
priority: 96
Use authenticated projmgrauth and the exact task identity from OCP dispatch. Read repository instructions, poll active workers, claim exact write paths, preserve dirty work/ownership, and checkpoint every substantive milestone plus final result. Never create legacy next.md, self-retry or duplicate dispatch.
Mandatory artifact-or-follow-up contract (relength_remaining: 3, generation: G0): Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact paths, positive verification, falsifying negative where applicable and test/source receipts. Prose-only recaps and fabricated proof are unacceptable. If not satisfied, record exact narrow gap and runnable test. If remaining budget is greater than zero, create and ACTUALLY dispatch exactly one canonical OCP child with remaining=3-1 and generation G1, preserve all authorization and ownership constraints, record unique prompt/task/delivery receipt. No siblings or duplicate sends. If remaining=0, STOP with evidence-backed BLOCKED/UNKNOWN. Ambiguous/failed native delivery => mark UNSENT/UNCERTAIN and do not bypass. On satisfaction checkpoint COMPLETE without failure child.
