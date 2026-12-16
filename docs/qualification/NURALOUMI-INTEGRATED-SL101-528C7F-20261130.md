# SL101 integrated UI/GPU hardware qualification — 2026-11-30

OCP: NURALOUMI-20261130-SL101-INTEGRATED-UI-GPU-HARDWARE-CLOSUR-20261130-528C7F
Dispatch attempt: e48407516a634a689259259e495725db

## First-hand physical observations

- Trusted SSH reached owner-designated `.106`: Linux armv7l, kernel `7.0.1-postmarketos-grate-dmavde1`; Sway PID 1430, WayVNC PID 1469, panel PID 1769.
- Current release resolves to `/opt/nuraloumi/releases/59a198095c32c8416859eced1fbe1c4daae27397-video-hotfix-de0d47bc/bin`; current panel SHA256 `aa9da9d00c36f1d40b19ac17d8c5c81357224cfea2c7cb1c747444a35d2a1980`. Do not replace without independent reviewed artifact and rollback.
- Device root had 84.1 GiB available; memory 871 MiB available.
- Live `wayland-info` (temporarily unpacked Alpine wayland-utils 1.3.0-r0 under `/tmp/nuraloumi-528c7f`) proved `zwp_virtual_keyboard_manager_v1` v1, `zwlr_layer_shell_v1` v5, `zwp_linux_dmabuf_v1` v5, `zwlr_screencopy_manager_v1` v3 and 1280x800 LVDS-1.
- Installed `wvkbd-mobintl` Alpine ARMv7-musl package 0.21-r0 via `sudo apk add wvkbd-mobintl` (only on-device permanent change). ELF: ARM EABI5, musl loader `/lib/ld-musl-armhf.so.1`; binary SHA256 `a8f92eeeee4f24b6378c3b0943e34f82492aa8a293eb24e885c9cc936b781c18`. Reversal: `sudo apk del wvkbd-mobintl` if no other consumer needs it.
- Bounded `timeout 3 ... wvkbd-mobintl -H 240` connected to compositor but reported `Resize 1280x120`; corrected exact source command to pass both `-H 240 -L 240`. Repeat bounded physical smoke reported `Resize 1280x240`; Sway PID 1430 preserved. This proves launch and resize, not text entry, touch/focus or owned panel process lifecycle.
- `nuraloumi-slider-observer` and `nuraloumi-hardware-observer` are installed but absent from process list; no active observer/autostart found. Slider binary explicitly requires known `--source` and `--open-level`; no actual physical open/close cycles were performed. Do not enable `--notify` or persistent startup before two attended cycles.
- No running WebProcess or nura-browser observed at inventory. Private prior run files and qualification.lock remain; no exclusive physical playback lease acquired or GPU media playback launched.

## Source change

`crates/nuraloumi-shell/src/osk.rs`: pass `-L height_px` alongside `-H height_px` so user-configured height also applies to landscape SL101. Existing uncommitted Features/OSK work and other 104 dirty paths preserved. This source fix remains local/unreleased pending exact-SHA review, cross-build and acceptance.

## Host checks

- `python3 -m unittest discover -s scripts -p test_nurabrowser_g4_receipt_validator.py -v`: 8 passed.
- `python3 -m unittest discover -s scripts -p test_nurabrowser_gpu_* -v`: 11 passed.
- `cargo test -p nuraloumi-shell --lib osk --offline`: 3 passed.
- `cargo test --workspace --offline`: exit 0.
- `cargo fmt --all -- --check`: exit 0.
- `cargo clippy --workspace --all-targets --offline -- -D warnings`: exit 0.

## Acceptance (strict, distinct)

| Area | Result | Evidence/remaining gate |
|---|---|---|
| Features & Services device UX/status | UNKNOWN | Source implemented; live panel is older version, no touch/keyboard acceptance |
| OSK package/process/typing | PARTIAL / UNKNOWN overall | ARMv7-musl package installed, compositor launch and 240px resize verified; panel toggle, typing, focus and hardware parity not yet witnessed |
| Slider hardware cycles/persistence | UNKNOWN | Binary present, no running observer, no attended physical cycles |
| Real tagesschau homepage GPU 60s | NOT RUN | No WebKit/GstGL FBO -> DMA-BUF -> Sway frame linkage |
| Real homepage GPU 1800s | NOT RUN | Strictly contingent on independently proved 60s PASS |

## Next executable operations

1. Capture owner-attended two slider open/close cycles read-only to learn exact source/polarity; verify real notification daemon display and debounce before reversible persistent startup.
2. Prepare isolated exact-SHA ARMv7-musl shell/panel artifact from dirty integration source, review/CI qualify it, stage versioned release with rollback, test Features tab and OSK actual text entry.
3. In one exclusive media lease, instrument actual GstGL FBO producer and Wayland DMA-BUF commit/release plus independent Sway ROI; validate raw linked frames, fix the first observed loss, then attempt real-page 60s and (only on PASS) 1800s. Preserve live Sway/WayVNC and known-good software path.
