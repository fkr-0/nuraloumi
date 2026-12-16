# Implement a Features & Services status tab in NuraLoumi Control Center

## Goal
Add a touch-friendly, read-only-first "Features & Services" Control Center tab showing the real installed, configured-enabled, currently-running, and hardware-qualified status of optional NuraLoumi functions. Never confuse binary presence with activation or claim a physical PASS from host tests.

## Context
- User explicitly requested a central settings/status directory and accepted the additional tab. The existing Launcher "More > Settings" opens Control Center (Media, Network, Display, System, Notifications).
- Existing code: crates/nuraloumi-shell/src/lib.rs (ControlCenterTab, build_control_center_menu, fixtures), src/quick_status.rs, nuraloumi-providers, crates/nuraloumi-shell/src/bin/config.rs and panel.rs.
- On the owner's SL101 Nura musl target, the actual installed shell-only hotfix release contains nuraloumi-slider-observer and nuraloumi-hardware-observer, but the 2026-11-30 read-only process and startup checks showed neither running or auto-started. An extcon EV_SW switch exists; polarity/physical qualification remain unverified on this device. Do not turn that uncertainty into PASS.
- Coordinate with the independent optional on-screen-keyboard lane. Explicitly claim any shared source paths before editing; preserve all unrelated dirty work/worktrees.

## Scope
- In: typed feature descriptors and bounded read-only status provider/fixtures, sixth Control Center tab, clear unavailable/unknown states, deterministic menu tests, documentation.
- Suggested initial rows: slider transition notifications, hardware buttons observer, virtual on-screen keyboard, notification daemon/panel, browser/player optional components where a legitimate status signal exists. Prefer fewer accurate rows over invented status.
- Out: live device deployment or service changes, changing Sway/WayVNC, activating observers, changing kernel/input ACLs, reworking existing Media/Network/Display tabs, publishing or pushing without separately requested release.
- Avoid reading arbitrary keyboard input or logging user keystrokes. Distinguish "not configured", "not installed", "not running", "unknown", and "qualified" from actual evidence.

## Acceptance
- New tab is reachable from Control Center and has stable IDs/48px touch-friendly rows. Existing five tabs and actions still work.
- Fixture tests cover installed-but-disabled (slider), running, unavailable and unknown; no inferred hardware qualification.
- Read-only provider uses bounded checks, no continuous polling or subprocesses from the renderer.
- Run focused cargo tests and cargo fmt --check; run cargo test -p nuraloumi-shell --locked --offline and clippy when practical. Preserve artifacts/results and report exact failures.
- No physical device writes, no release build/push/deploy. Document the steps for later on-device validation.

## Deliver
- A reviewed local commit or a clearly isolated governed worktree with exact source/test/docs paths. Do not merge over others' changes.
- Checkpoint genuine milestones and a final agent_checkpoint with exact canonical OCP task ID, verification, and remaining hardware gates.
- parallel=1; generation=G0; relength_remaining=1.

**Mandatory artifact-or-follow-up contract (relength_remaining: 1, generation: G0).** Deliver a NEW durable, independently reproducible satisfaction-level artifact appropriate to the task, with exact owner paths, positive verification, a falsifying negative where applicable, and test or source receipts. A prose-only recap, fabricated proof, synthetic evidence misrepresented as production, or an unverified worker claim does not satisfy the task. If no such artifact can be produced, record the smallest exact unresolved fact, attempted evidence and a runnable acceptance test in a unique gap report. If 1 is greater than zero, you MUST create and actually dispatch exactly one narrowly scoped new canonical OCP child with relength_remaining=0 and generation=G1; copy this contract and all safety, permission and ownership boundaries verbatim into that child. Record the child's unique prompt file, task ID and actual native delivery receipt in your checkpoint. Never dispatch siblings, self-retry, or a child already delivered. If satisfaction is achieved, checkpoint COMPLETE without a failure child. If a hard native capacity/permission failure or ambiguous delivery prevents dispatch, retain the unique child prompt and report its exact unsent/uncertain status.
