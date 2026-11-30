# SL101 hardware closure — dispatch 44004da8 (2026-11-30)

OCP: NURALOUMI-20261130-SL101-INTEGRATED-UI-GPU-HARDWARE-CLOSUR-20261130-528C7F

## Read-only physical inventory

- Trusted SL101: armv7l; kernel 7.0.1-postmarketos-grate-dmavde1.
- Live release: /opt/nuraloumi/releases/59a198095c32c8416859eced1fbe1c4daae27397-video-hotfix-de0d47bc/bin.
- Sway PID 1430, WayVNC PID 1469, live panel PID 1769 untouched; root 84.0 GiB available, memory 867 MiB available.
- wvkbd-mobintl installed under /usr/bin and /usr/sbin and visible in panel PATH. Slider observer binary present but service not running.

## Actual executable steps

1. Built updated dirty-source ARMv7-musl shell binaries with sh scripts/build-sl101-armv7.sh, preserving user worktree and caches. First 120s call timed out after progress; incremental second call completed primary release binaries and thumbnail helper, and the full ARMv7 no-NEON/no-upper-D-reg/no-hwdiv ELF audit passed for all declared shipping binaries (`SL101_CROSS_BUILD=PASS`, exit 0).
2. New panel SHA256 93dc89ba89fe59e8dd9e82a1fe920ce8f74a51cbf0a2ccdf776067b0d48b9658; menu SHA256 7146c4424b7b2ed5b417e8d309fbf686ac5d46e4010ab7276aef1079fd7d6e0c.
3. Staged only these two files in /tmp/nuraloumi-integrated-44004da8/ on the physical tablet. Device SHA256 matched host; panel ELF32 ARM EABI5, musl loader /lib/ld-musl-armhf.so.1.
4. Staged panel --headless --open control-center exited 0 on actual tablet. JSON included control.tab.features-services and panel.osk default enabled=false, show_icon=false, slot=right, height_px=240.
5. Host tests: cargo test -p nuraloumi-shell --lib osk --offline 3 PASS; cargo fmt --all -- --check PASS; G4 receipt unit suite 8 PASS (synthetic validator tests, not physical GPU evidence).

## Acceptance

| Scope | Outcome | Remaining evidence |
|---|---|---|
| Features & Services device UX | UNKNOWN | Headless CPU smoke only; no live touch/keyboard or authoritative Enabled provider |
| OSK actual toggle and typing | UNKNOWN | Previously installed package and 240px start; no panel-mediated text entry |
| Slider two real open/close cycles | UNKNOWN | No attended gestures; no persistent autostart |
| Real Tagesschau homepage GPU 60s | NOT RUN | Competing WPE crashfix media lane; no actual FBO-to-DMA-BUF-to-Sway provenance |
| Real homepage GPU 1800s | NOT RUN | Requires proven 60s PASS |

The /tmp files are temporary private candidates, not an upstream reviewed release. Live symlink and software fallback unchanged. To clean only this stage, first check candidate process absence, then remove the exact /tmp/nuraloumi-integrated-44004da8 directory. No production rollback needed.
