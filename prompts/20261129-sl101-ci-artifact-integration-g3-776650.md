@projmgrauth
Set repo: nuraloumi

## Canonical operator-control-plane execution

- OCP task: `NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G3-776650`
- Catalog prompt: `nuraloumi-20261129-sl101-ci-artifact-integration-g3-776650`
- Scheduling priority: `95`

Treat this as the one and only G3 child of
`NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G2-C914FE-20261129-776650`.
Generation G3, relength_remaining: 0, parallel: 1.

# G3 — close real source-SHA + payload qualification handoff

Read AGENTS.md, ROADMAP, DESIGN, architecture, contracts, AGENT-LANES, G0/G1/G2
checkpoint/documents and the three verifier scripts:
`scripts/verify_sl101_github_artifacts.py`,
`scripts/verify_sl101_payload_binding.py`,
`scripts/verify_sl101_ci_video_integration.py`.
Join/poll collaborators before changes, honor claims and preserve dirty files.

G2 added independently repeatable original GitHub metadata-to-archive byte
binding, 16 tests green including tampering and metadata falsification. The
precise missing observation is a CLEAN REVIEWED COMMON SOURCE SHA with *both*
remote green Rust Clippy and WPE jobs and a downloaded, independently
ELF/loader/DT_NEEDED/dlopen/GStreamer/decoder-qualified ARMv7-musl VFPv3-D16
no-NEON payload. Existing old WPE artifacts are explicitly unqualified;
old Rust CI 46192621230 is red. Local f25a10b is not remote proof.

Poll Rust and WPE owners, source-review exact changes, and inspect fresh remote
run metadata read-only. If a new clean upstream SHA already exists, obtain
original run responses, exact artifact ID/name/archive digest and verify actual
payload bytes with the G2 script. Validate real recursive ABI/loader/plugin/
decoder reports without making claims from synthetic fixtures. If no reviewed
common SHA is upstream, produce a tightly scoped executable handoff including
the precise commits/diffs, real blocker, and verified command/test that will
close it. Do NOT push or trigger CI without explicit collaborator permission
and clean reviewed source. Do NOT modify Rust or WPE owner code.

Only if SL101 is online and separately authorized, prepare/run candidate-only
60s page Play with original compositor receipts and protected Sway/WayVNC,
trusted identity, exclusive session, bounded thermal/resource abort and
rollback. Never promote, flash, reboot, deep suspend or run 30-minute soak.

Mandatory artifact-or-follow-up contract (relength_remaining: 0, generation:
G3): deliver a NEW durable, independently reproducible satisfaction-level
artifact with exact paths and positive/falsifying tests/source receipts.
Never mislabel local green or synthetic fixtures as device evidence. If blocked,
record smallest exact gap, attempted evidence and runnable acceptance test;
STOP without further children. Final canonical OCP checkpoint and receipt.
