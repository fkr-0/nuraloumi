# G1 — finish optional panel OSK integration after Features & Services path release

Parent OCP: `NURALOUMI-20261130-NURALOUMI-OPTIONAL-PANEL-OSK-G0-20261130-C3AA1D`.
Generation: G1; relength_remaining: 0; parallel: 1; priority: 90.
Unique task owner: integrate only the G0 artifacts, do not create replacement legacy next.md.

Start by reading `docs/qualification/NURALOUMI-OSK-G0-C3AA1D-GAP-20261130.md` and source `crates/nuraloumi-shell/src/osk.rs`, `config.rs`, `bin/panel.rs`, `lib.rs`. The G0 artifact is partial and its tests were not yet compiled. Inspect active ws-bridge claims and wait for independent Features & Services G0 to release its exclusive `panel.rs` and `lib.rs` claims; do NOT clobber concurrent worker state. Acquire narrow claims before edits.

## Goal and scope

Add optional touch-sized keyboard icon to NuraLoumi panel, tap opens ordinary Wayland OSK, tap again hides. Default keyboard placement bottom; panel-icon left/right configurable, and height 120..480. Existing typed config fields `panel.osk.enabled/show_icon/slot/height_px` are off by default. Keyboard itself has **no verified left/right/top docking** in wvkbd-mobintl; do not invent settings. Use verified external `wvkbd-mobintl` (wlroots virtual-keyboard-v1, layer shell, SIGUSR1 hide, SIGUSR2 show, -H height) as optional separately packaged dependency. Never invoke user config as shell commands. Only signal/reap the owned child, never other processes.

Target ASUS SL101 ARMv7-musl/Sway/wlroots; preserve Cairo/wl_shm software rendering, no NEON and physical slider keyboard; 48–52px touch targets. No device-side package installation, privileged injection, key logging, compositor replacement, autostart outside opt-in, release push/deploy or device mutation. Installed-device inventory found no wvkbd-mobintl/wvkbd/squeekboard/maliit executable; never claim physical PASS without packaging and an attended hardware test.

## Deliverable

Export `pub mod osk` and `OskConfig` / `OskSlot`; invoke validation from ShellConfig.validate. Integrate controller with panel activation for pointer/touch/physical-keyboard, no duplicate launches; missing binary/protocol failure visibly safe, no spinner. Draw optional icon with real status and configured left/right slot, ensure disabled layout unchanged. On config reload opt-out, stop only owned child. Add deterministic panel and fake-runner tests. Keep unrelated dirty files. Review full diff after changes. Run focused cargo tests, cargo fmt --check, clippy and broader checks where practical. Include private SL101 packaging/attended acceptance instructions. No live mutation or deploy.

## Mandatory artifact-or-follow-up contract (relength_remaining: 0, generation: G1)

Deliver a NEW durable, independently reproducible satisfaction-level artifact appropriate to the task, with exact owner paths, positive verification, a falsifying negative where applicable, and test or source receipts. A prose-only recap, fabricated proof, synthetic evidence misrepresented as production, or an unverified worker claim does not satisfy the task. If no such artifact can be produced, record the smallest exact unresolved fact, attempted evidence and a runnable acceptance test in a unique gap report. If 0 is greater than zero, you MUST create and actually dispatch exactly one narrowly scoped new canonical OCP child with relength_remaining=-1 and generation=G2; copy this contract and all safety, permission and ownership boundaries verbatim into that child. Record the child's unique prompt file, task ID and actual native delivery receipt in your checkpoint. Never dispatch siblings, self-retry, or a child already delivered. If satisfaction is achieved, checkpoint COMPLETE without a failure child. If a hard native capacity/permission failure or ambiguous delivery prevents dispatch, retain the unique child prompt and report its exact unsent/uncertain status.

Final agent_checkpoint must use your actual canonical G1 task ID. Do not transition your own OCP task. Preserve no-release/no-deploy and independent Features lane ownership constraints.
