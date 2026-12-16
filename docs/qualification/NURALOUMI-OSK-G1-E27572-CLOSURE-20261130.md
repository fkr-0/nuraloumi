# NuraLoumi optional panel OSK — G1 source integration closure (2026-11-30)

Canonical worker: `NURALOUMI-20261130-NURALOUMI-OPTIONAL-PANEL-OSK-G1-C3AA1D-20261130-E27572`.
Parent: `NURALOUMI-20261130-NURALOUMI-OPTIONAL-PANEL-OSK-G0-20261130-C3AA1D`.

## Exact code receipts

- `crates/nuraloumi-shell/src/osk.rs`: typed `OskController` with owned child, fixed external `wvkbd-mobintl -H <height>`, SIGUSR1 hide, SIGUSR2 show, exit detection, kill/wait owned-child cleanup. Never scans/kills unrelated processes and never interprets configuration as shell commands.
- `crates/nuraloumi-shell/src/config.rs`: off-by-default `panel.osk.enabled`, `show_icon`, `slot` (left/right **panel icon only**), `height_px` (120..480).
- `crates/nuraloumi-shell/src/lib.rs`: exports `pub mod osk`, `OskConfig`, `OskSlot`, and calls OSK validation through `ShellConfig::validate`.
- `crates/nuraloumi-shell/src/bin/panel.rs`: opt-in Cairo keyboard glyph with status, 72-logical-pixel icon slot, both panel sides, pointer/touch/physical Tab+Enter/Space activation through the same controller, safe stderr on missing dependency, repaint after state change, shutdown on opt-out reload.
- `docs/CONFIGURATION.md` and `examples/nuraloumi-config.toml`: G0 documents opt-in usage, no unsupported keyboard side/top docking.

## Reproducible host verification (not physical SL101 qualification)

Run from repo root:

    cargo test -p nuraloumi-shell --lib osk --no-default-features
    cargo test -p nuraloumi-shell --bin nuraloumi-panel --no-default-features
    cargo fmt --all -- --check
    cargo clippy -p nuraloumi-shell --all-targets -- -D warnings
    cargo test --workspace --no-default-features

Positive narrow receipts at integration:
- OSK fake-runner tests: 3 passed (no duplicate launch, SIGUSR1/SIGUSR2, missing binary safe, exited restart).
- Panel tests: 24 passed, including two new OSK tests proving default absent, opt-in visibility, left/right side, >=48px target and invalid 119px height.
- Formatting check: 0 differences.
- Clippy all targets: exit 0, warnings denied.
- Workspace test status: see final agent checkpoint for terminal exit and counts.

Falsifying negatives:
- Without `enabled=true` plus `show_icon=true`, `build_panel_scene` has **no** `osk` hit target.
- `height_px=119` fails at `ShellConfig::validate`.
- `wvkbd-mobintl` is absent in the prior installed-device inventory; a host compile is **not** evidence of a working compositor keyboard.
- The upstream `wvkbd-mobintl` interface does **not** provide verified left/right/top keyboard docking. `slot` moves the *panel icon*, not the keyboard.
- No device mutation, package installation, push, CI trigger, compositor replacement, release or deployment in this task.

## Private ARMv7-musl packaging and attended hardware acceptance

Separately package `wvkbd-mobintl` for the exact ARMv7-musl rootfs (with its runtime libraries and `zwp_virtual_keyboard_manager_v1` / `zwlr_layer_shell_v1` protocol support). Verify binary architecture and loader before transferring. Confirm executable from panel's `PATH` and `command -v wvkbd-mobintl`. On the identified SL101 with operator present and a rollback configuration:

1. Read-only confirm original Sway advertises the virtual-keyboard and layer-shell globals. Stop if either missing.
2. Set `[panel.osk]` to `enabled=true, show_icon=true, slot="right", height_px=240`, apply normal safe config reload.
3. Touch OSK icon and verify keyboard is actually displayed at the **bottom**; type into an ordinary text field and inspect resulting text, not just process existence.
4. Touch again; verify hidden; touch once more; verify no duplicate process. Repeat via physical keyboard selection and confirm hardware slider still types normally.
5. Check left-icon variant, pointer activation, rescale touch target, memory usage and focus behavior; exercise missing-binary failure without panel crash; reload config with `enabled=false` and verify only the controller-owned child exits.
6. Restore the off-by-default config; record exact device/runtime/package hashes, compositor captures and measured PASS/FAIL.

Never infer physical PASS from host fixtures. A hardware test and separate device-side authorization remain outstanding.
