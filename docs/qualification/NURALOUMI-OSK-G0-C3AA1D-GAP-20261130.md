# NuraLoumi OSK G0 — reproducible integration gap (2026-11-30)

Canonical task: `NURALOUMI-20261130-NURALOUMI-OPTIONAL-PANEL-OSK-G0-20261130-C3AA1D`.

## Positive source receipts

- `crates/nuraloumi-shell/src/osk.rs`: new typed, owned-child wvkbd-mobintl controller, fixed argv `-H <120..480>`, SIGUSR1 hide/SIGUSR2 show, process exit observation, missing-binary probe, bounded launch failure, drop cleanup and three fake-runner tests.
- `crates/nuraloumi-shell/src/config.rs`: disabled-by-default strict `OskConfig` with height validation and panel icon slot, no arbitrary commands.
- `examples/nuraloumi-config.toml` and `docs/CONFIGURATION.md`: opt-in example and explicit no-left/right-keyboard-docking limitation.
- `cargo check -p nuraloumi-shell --lib`: exit 0 at G0 (new osk.rs NOT linked yet).
- `cargo test -p nuraloumi-shell --lib --no-default-features`: 147 passed, 0 failed (new osk.rs tests NOT executed yet).
- `git diff --check -- crates/nuraloumi-shell/src/config.rs crates/nuraloumi-shell/src/osk.rs docs/CONFIGURATION.md examples/nuraloumi-config.toml`: exit 0.

## Falsifying negative and exact blocker

The OSK module is **not** exported by `lib.rs`, and `panel.rs` does **not** create its controller, draw its icon or handle its click. Consequently the feature is not functional and its three fake runner tests were not built. This falsifies any claim of OSK-complete, deployed or physical-typing PASS.

An independent Features & Services G0 lane has active exclusive claims on `crates/nuraloumi-shell/src/lib.rs` and `crates/nuraloumi-shell/src/bin/panel.rs` (claim `86008375-fbe6-454b-89f4-162c88a60977`). OSK G0 intentionally did not overwrite these files; coordination posted to `.wsbridge:osk-features-coordination` as notes 9408 and 9409.

## Runnable next acceptance

1. Wait for Features lane to release claims; re-read current panel/lib diffs and acquire exact path claims.
2. Export `pub mod osk` and `OskConfig` / `OskSlot` in shell lib; call `self.panel.osk.validate()?` from `ShellConfig::validate`.
3. Integrate a panel affordance only if `config.panel.osk.enabled && config.panel.osk.show_icon`, located in configured left/right icon slot, with >=48 logical-pixel target and truthful disabled/unavailable/visible status. Trigger `OskController::toggle` only on explicit touch/pointer/key activation; emit error, never crash panel.
4. Ensure config reload disables/stops the owned child; no extra process on repeated tap. Include real panel event and layout tests.
5. Run `cargo test -p nuraloumi-shell --lib osk`, `cargo test -p nuraloumi-shell --bin nuraloumi-panel`, `cargo fmt --all -- --check`, `cargo clippy -p nuraloumi-shell --all-targets -- -D warnings`, then bounded workspace checks.
6. Private physical acceptance *after separately authorized ARMv7-musl packaging*: check `command -v wvkbd-mobintl`, Sway globals for `zwlr_virtual_keyboard_manager_v1` and `zwlr_layer_shell_v1`; enable `[panel.osk]`; tap on/off/on; verify physical touch typing in a text field and physical slider parity; measure RSS and focus; rollback config to disabled. Do not mutate device under this task.

No device-side installation, release push or deploy authorized. No physical PASS claimed.
