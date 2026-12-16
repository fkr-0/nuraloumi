# Integrated SL101 qualification: dispatch 08d1654958d04078be03c753f1f95d42

Date: 2026-11-30. Canonical OCP: `NURALOUMI-20261130-SL101-INTEGRATED-UI-GPU-HARDWARE-CLOSUR-20261130-528C7F`.

## New first-hand observations

- Trusted read-only SSH identified ARMv7 kernel `7.0.1-postmarketos-grate-dmavde1`; current release `59a198095c32c8416859eced1fbe1c4daae27397-video-hotfix-de0d47bc`, original panel SHA256 `aa9da9d00c36f1d40b19ac17d8c5c81357224cfea2c7cb1c747444a35d2a1980`.
- Sway PID 1430, WayVNC PID 1469, original panel PID 1769 were alive; root had 84.0 GiB available, RAM 852 MiB available. No compositor restart or panel replacement.
- `wvkbd-mobintl` is **actually installed at `/usr/sbin/wvkbd-mobintl`**, SHA256 `a8f92eeeee4f24b6378c3b0943e34f82492aa8a293eb24e885c9cc936b781c18`; the old feature inventory checked `/usr/bin` and `/usr/local/bin` only. Corrected the source to recognize conventional `sbin` paths, with a regression test. Panel PATH includes `/usr/sbin`.
- Slider/hardware observer executables exist as symlinks in `/usr/local/bin` pointing to the live release. No observer, mako, or OSK process was running at the snapshot. No attended slider cycles occurred. Installed does not establish enabled or qualified.
- Another owner held active claims over `components/nura-browser-engine/src/engine/engine.c`, private AV scripts and the browser presentation report. No simultaneous media test was started, no candidate promoted, and no shared cache touched.

## Source and test receipts

- `crates/nuraloumi-shell/src/feature_status.rs`: search `bin` and `sbin` directories, with `alpine_sbin_package_is_in_feature_inventory` regression.
- `cargo test -p nuraloumi-shell --lib feature_status --offline`: 3 passed, exit 0.
- `cargo fmt --all -- --check`: exit 0.
- `cargo clippy -p nuraloumi-shell --all-targets --offline -- -D warnings`: exit 0.
- `cargo test --workspace --offline`: exit 0.
- `python3 -m unittest discover -s scripts -p test_nurabrowser_g4_receipt_validator.py -v`: 8 passed.
- `python3 -m unittest discover -s scripts -p 'test_nurabrowser_gpu_*' -v`: 11 passed.

## Separate physical acceptance axes

| Requirement | Observed status | Reason |
| --- | --- | --- |
| Features & Services live UX/status | UNKNOWN | Source detection bug fixed; new panel has not been installed/reviewed or touch-tested |
| OSK installation/typing | UNKNOWN (package PASS only) | Correct ARMv7-musl package installed and compositor globals previously observed; no live panel controller, focus or typing acceptance |
| Slider two cycles + persistence | UNKNOWN | No actual owner-operated cycles; do not enable autostart without polarity proof |
| Real homepage Grate GPU video 60s | UNKNOWN / NOT RUN | Other media owner active, actual GstGL FBO-to-DMA-BUF-to-Sway receipt missing |
| Real homepage GPU video 1800s | UNKNOWN / NOT RUN | Mandatory 60s prerequisite not achieved |

## Recovery and next execution

Maintain the current release symlink, panel binary and working software renderer untouched. Release must use isolated exact-SHA reviewed ARMv7-musl artifact/CI with validated rollback to the current release. Acquire exclusive media ownership only after the active browser lane releases it. Capture two human-actuated slider cycles and confirm polarity, notification visibility and debounce before configuring reversible startup. Never substitute synthetic compositor frames for actual homepage GPU playback.
