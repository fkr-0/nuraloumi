# Fix failing NuraLoumi Rust CI Clippy at d16a486
## Goal
Turn the actual regular Rust CI red job into independently verified green while preserving all existing media/GPU functionality.

## Source evidence
- GitHub Actions run 46192621230 at commit d16a48677d8353a438bf1aaa7e5ceb3b19490fec: Format, Check, contracts, and Test PASS; Clippy FAIL (job 141126646261).
- Distinguish this from separate WPE candidate workflow run 46192624297, which is green but produces an UNQUALIFIED artifact.
- Start in /home/user/code/nuraloumi; inspect AGENTS.md and current dirty tree, active claims and local/remote drift before editing.

## Implementation scope
- Reproduce exact Clippy diagnostics (remote job log if accessible; otherwise locally using the same workflow flags and Rust version).
- Fix minimal implicated Rust code/tests on an isolated branch/worktree with claims; do not overwrite parallel work or change GPU/software fallback semantics.
- Validate cargo fmt --all --check, cargo test --workspace, cargo clippy --workspace --all-targets -- -D warnings, and relevant workflow/contract checks. If any test suite is blocked, retain its exact output and independently pass the failing narrow check.
- Commit scoped fix. If official CI is triggerable on a reviewed, safe source branch under repository policy, confirm a fresh exact-SHA CI receipt; do not force-push or rewrite main under concurrent work.

## Acceptance
- Actual Clippy failure reproduced and explained with file/line diagnostic; specific fix and negative regression where applicable.
- Exact tested commit SHA, clean relevant diff and unambiguous CI status.
- No claim that green Rust CI qualifies the WPE binary or live SL101.

## Canonical worker contract
parallel: 1
relength: 1
generation: G0
relength_remaining: 1
Mandatory artifact-or-follow-up contract (relength_remaining: 1, generation: G0): Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact owner paths, positive verification, a falsifying negative where applicable, and test/source receipts. Prose-only recaps and fabricated device/CI proof are not acceptance. If blocked, record the smallest unresolved fact, attempted evidence and runnable acceptance test in a unique gap report; then create and actually dispatch exactly one narrowly scoped canonical OCP G1 child with relength_remaining: 0, copying all safety/permission/ownership boundaries, and record the unique prompt, OCP task ID and verified native delivery receipt. On satisfaction checkpoint COMPLETE without a child. Do not dispatch siblings, duplicate work or self-retry. If hard transport/permission failure makes dispatch uncertain, report UNSENT/UNCERTAIN and stop.
Use the OCP task ID from the canonical header for agent_checkpoint; post milestone checkpoints and an exact final receipt. Preserve others' edits and active path claims. No legacy next.md.