# Panel battery / independent external power — 2026-12-16

Task `SL101-DUALHOST-20261216-PANEL-BATTERY`, attempt 1.

## Source and scope

- Audited owner main `dfa8ec60b62d927c1c090b2c41e6e3f994043697`, unified candidate `bb506f589da044b68fa7c56200f26a5084d4a790`, R1 `ead53e15c20c1474c3ca8050ad0b4d54286f34cc`, and R1 report `ad79857de7c103aec20b3c737ed3e5e2397b18f7`. All old panel paths dropped adapter online and inferred charging from presentation text.
- Isolated managed branch `fix/panel-battery-ac-20261216` from exact R1 report commit; owner main unchanged. R3 inspected at `94694cf`; no overlapping changes on battery paths at inspection. No device or Ansible changes, remote publication, or new dependencies.

## Contract

`BatteryDetails` and `ExternalPower` project the existing typed `BatterySnapshot` into the existing shell snapshot. Any explicitly online adapter means connected; all discovered adapters explicitly offline means disconnected; otherwise unknown. Battery capacity and charging are independent of this aggregate; capacity never comes from adapters. Existing provider adapter-kind classification is unchanged. No extra reads, polling cadence, or asynchronous worker changes. Repeated identical typed data do not trigger a new battery redraw; change detection includes the details. Errors clear typed data; stalled samples keep last-known data with stale state. The original missing-capacity unavailable semantics are retained, even for an adapter-only machine.

Horizontal Cairo battery fill and slot geometry are preserved. A separate vector plug indicates connected, a question mark indicates unknown, and a vector bolt indicates active charging. Side panel keeps its state-color marker, full 100% label and distinct plug/unknown glyph; quick status uses a short typed label. Detailed provider labels include explicit external power text, not inferred from charging. Old fixture files remain parseable; missing `battery_details` defaults to unknown (legacy text is intentionally not interpreted as typed capacity/charging). Update external fixture files to provide the additive typed field as in `examples/menu-fixtures/providers.json`.

## Exact offline gates

Local retained image `nuraloumi-merge-host:b4dfd41a`, image SHA256 `c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2`; Rust 1.94.1. Docker `--network none`, copied task-local Cargo registry, mounted toolchain read-only, independent target directory; all Rust build/test/lint invocations inside Docker. No device or live compositor access.

| Gate | Result |
| --- | --- |
| cargo fmt --all -- --check | 0 |
| cargo test --offline --locked --workspace | 0, 764 passed, 0 failed, 2 ignored |
| cargo clippy --offline --locked --workspace --all-targets -- -D warnings | 0 |
| cargo build --offline --locked -p nuraloumi-shell --bin nuraloumi-panel | 0 |
| nuraloumi-panel --headless --providers examples/menu-fixtures/providers.json --open system | 0; battery stale, 73%, AC unknown |
| git diff --check | 0 |

Tests exercise temporary sysfs adapter transitions including conflicting/missing/invalid readings, no battery, adapter-only, full/not charging/charging, typed fixture serialization, fill and independent marker scene geometry, side panel health and full percentage, and compact quick-status text. These are fixture and scene assertions, not a physical screenshot or physical unplug/replug observation. An initial Clippy failure on a test initializer was corrected and all gates rerun.

Retained in the managed worktree under `target/panel-ac-evidence/`: `narrow.log`, `gates-final.log`, `workspace-test-final.log`, `clippy-final.log`, `build-final.log`, `headless.json`. Native debug panel under `target/panel-ac-build/debug/nuraloumi-panel`, SHA256 `4182bccbc426e0290457c53b7ec276a18d5ac9099c9271addf80b57a33c9d661`, x86-64 glibc. Not an ARM release artifact. Build the exact integrated source on the authorized platform release lane rather than substituting this binary.

## Handoff

Physical lanes (I1-R1 / Debian-E2E) and SL101 Ansible release owner: incorporate this local battery-only commit into the reviewed application pin, resolve any later source overlap without reverting R1/R3, build/package using canonical platform profiles and normal release gates. After supervised physical access is available, compare actual adapter `online` values and battery status with rendered panel during unplug, plug, full/not charging and charging. Check existing update cadence, stable touch/layout and no flicker; use ordinary provider and `,battery` output where available. Hardware provider recognition, actual unplug/replug timing and ARM artifact/device qualification remain unverified in this task. No release/deploy/push or successor requested.
