# SL101 integrated acceptance — 73afe7 (2026-11-30)

OCP `NURALOUMI-20261130-SL101-INTEGRATED-UI-GPU-HARDWARE-CLOSUR-20261130-528C7F`.

## Physical read-only receipts

- ARMv7 tablet reachable via trusted SSH; Sway PID 1430, WayVNC PID 1469, panel PID 1769 alive. Active release remains `59a198095c32c8416859eced1fbe1c4daae27397-video-hotfix-de0d47bc`.
- Root has 83.9 GiB free; 842 MiB memory available; swap 64 MiB used. No compositor/session restart or installation.
- `/usr/sbin/wvkbd-mobintl`: ARM EABI5 ELF with `/lib/ld-musl-armhf.so.1`, SHA256 `a8f92eeeee4f24b6378c3b0943e34f82492aa8a293eb24e885c9cc936b781c18`. `ldd` resolved dependencies, `-h` exited 0. `apk info -W` says no package owns it; packaging provenance remains unknown.
- No active slider observer, OSK or mako process. Login uid 10000 owns `/run/user/10000` but cannot inspect uid 1000's Wayland runtime; protocol support/typing not presumed.

## Tests

- `cargo test -p nuraloumi-shell --lib --offline`: 152 PASS.
- `cargo test --workspace --offline --quiet`: PASS.
- `cargo fmt --all -- --check`: PASS.
- `cargo clippy -p nuraloumi-shell --all-targets --offline -- -D warnings`: PASS.
- `python3 -m unittest discover -s scripts -p test_nurabrowser_g4_receipt_validator.py -v`: 8 PASS, synthetic and negative schema tests only.
- `python3 -m unittest discover -s scripts -p 'test_nurabrowser_gpu_*' -q`: 11 PASS.

## Separate acceptance axes

| Axis | Status | Missing |
| --- | --- | --- |
| Features & Services live UX / four statuses | UNKNOWN | Reviewed ARMv7-musl panel install and touch inspection; Enabled provider |
| OSK real typing | UNKNOWN (ABI/dependencies PASS) | Actual compositor globals, panel toggle, focused text entry, lifecycle |
| Slider hardware two cycles / persistence | UNKNOWN | Owner-actuated events and notifications, verified debounce |
| Original Tagesschau GPU 60 s | UNKNOWN / NOT RUN | Real GstGL source FBO → DMA-BUF → Sway correlated evidence |
| Original Tagesschau GPU 1800 s | UNKNOWN / NOT RUN | Qualified 60 s prerequisite |

Existing dirty modifications were preserved. No live release, software-renderer fallback, compositor, kernel or boot state was changed. Next: exact reviewed CI shell artifact and rollback preparation; compositor-owner protocol inspection; two attended slider cycles; one exclusive private GstGL-boundary capture with G4 validator.
