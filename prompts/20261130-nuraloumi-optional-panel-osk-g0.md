# Implement an optional NuraLoumi panel on-screen keyboard toggle

## Goal
Add an optional touch-sized keyboard icon to the NuraLoumi panel; tapping it opens an ordinary Wayland on-screen keyboard, tapping again hides it. Default placement is bottom, with configurable icon visibility/slot and supported keyboard size/docking options. This is user-approved source work, not deployment authorization.

## Context
- The target is ASUS SL101, ARMv7 musl, Sway/wlroots and NuraLoumi Cairo/wl_shm. Preserve software rendering, physical slider keyboard parity and 48-52px touch targets.
- The 2026-11-30 read-only device inventory found NO wvkbd-mobintl, wvkbd, squeekboard or maliit-keyboard executable/package installed; do not claim an OSK works until separately packaged and physically tested.
- A suitable candidate is upstream wvkbd-mobintl: wlroots virtual-keyboard-v1, layer-shell, signal-controlled show/hide and explicit height/dock flags. Verify the pinned version's actual interface; avoid depending on input-method-v2 auto-show, which remains unqualified on this device.
- Existing code: crates/nuraloumi-shell/src/bin/panel.rs, crates/nuraloumi-shell/src/lib.rs ShellConfig/PanelConfig, crates/nuraloumi-wayland README/backend capabilities, examples/nuraloumi-config.toml and docs/CONFIGURATION.md.
- Coordinate source path claims and shared config changes with the independent Features & Services tab lane. Preserve unrelated dirty state.

## Scope
- In: safe opt-in panel action and icon, validated configuration (default hidden icon/disabled until opted in), owned-child lifecycle, bounded launch failure handling, state/probe integration, deterministic fixtures, docs and host regression tests.
- Backend preference: reuse a verified external wvkbd-mobintl executable as a separately packaged optional dependency, not a new in-panel keyboard with ad-hoc injection. Never evaluate user config as a shell command. Specify the exact executable/allowed args in a typed allowlist. Do not kill or signal another program's unrelated process.
- Keyboard placement: bottom by default, configurable height and left/right/full docking as supported by the selected binary. If arbitrary top/bottom positioning is unsupported, document that limitation rather than providing an ineffective setting.
- On repeated tap avoid duplicate OSK processes, track exit/restart, hide/show only the owned process; graceful cleanup must not affect Sway, WayVNC or desktop focus. When missing/unavailable, icon state should be truthful and safe.
- Out: device-side package installation, privileged input injection, global key logging, compositor replacement, autostart outside opt-in, release push/deploy.

## Acceptance
- Panel displays optional keyboard affordance with keyboard visibility/state tested from configuration; original layouts work when disabled.
- Tap open/hide/reopen behavior has regression tests using a fake OSK runner; missing binary and failed Wayland/protocol startup are surfaced without spinner loops or duplicate processes.
- Configuration example, default, validation and docs agree; output remains ARMv7/no-NEON compatible and software-renderer usable.
- Run focused cargo tests, fmt and clippy where practical, report exact failures, and include a reproducible private SL101 acceptance sequence after packaging.
- Do not claim live touch/typing qualified without an attended physical test. No live device mutation.

## Deliver
- Isolated reviewed local changes and exact paths/hashes/tests; do not merge clobbering concurrent worker files.
- Genuine milestone/final agent_checkpoint for exact canonical task ID with status complete or evidence-backed gap and remaining steps.
- parallel=1; generation=G0; relength_remaining=1.

**Mandatory artifact-or-follow-up contract (relength_remaining: 1, generation: G0).** Deliver a NEW durable, independently reproducible satisfaction-level artifact appropriate to the task, with exact owner paths, positive verification, a falsifying negative where applicable, and test or source receipts. A prose-only recap, fabricated proof, synthetic evidence misrepresented as production, or an unverified worker claim does not satisfy the task. If no such artifact can be produced, record the smallest exact unresolved fact, attempted evidence and a runnable acceptance test in a unique gap report. If 1 is greater than zero, you MUST create and actually dispatch exactly one narrowly scoped new canonical OCP child with relength_remaining=0 and generation=G1; copy this contract and all safety, permission and ownership boundaries verbatim into that child. Record the child's unique prompt file, task ID and actual native delivery receipt in your checkpoint. Never dispatch siblings, self-retry, or a child already delivered. If satisfaction is achieved, checkpoint COMPLETE without a failure child. If a hard native capacity/permission failure or ambiguous delivery prevents dispatch, retain the unique child prompt and report its exact unsent/uncertain status.
