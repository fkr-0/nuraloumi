# SL101 slider EV_SW read-only candidate — 2026-11-30

Canonical OCP: `NURALOUMI-20261130-SL101-INTEGRATED-UI-GPU-HARDWARE-CLOSUR-20261130-528C7F`; attempt `e3221e52a39d4e6ba3f8c9dfd2b52d3f`.

## Genuine live observations

- Trusted SSH: `armv7l`, kernel `7.0.1-postmarketos-grate-dmavde1`, live Sway PID 1430, WayVNC PID 1469, panel PID 1769; no WebProcess, slider observer, mako, or OSK process in observed list.
- Active panel SHA256 `aa9da9d00c36f1d40b19ac17d8c5c81357224cfea2c7cb1c747444a35d2a1980`; 83.9 GiB root available, 858 MiB RAM available.
- `/proc/bus/input/devices`: `extcon-keys` input4, `event4`, `EV=21`, `SW=2` (EV_SW / SW_TABLET_MODE capability). Headphone and microphone switch devices have other codes; keyboard input7 has no EV_SW.
- Ordinary `evtest --query /dev/input/event4 EV_SW SW_TABLET_MODE` failed `Permission denied` (expected input-device access restriction). `sudo -n evtest --query ...` succeeded with exit 0 and did not mutate the input subsystem. This is a single static state sample, **not** a polarity proof.
- `python3 -m unittest discover -s scripts -p test_nurabrowser_g4_receipt_validator.py -q`: 8 tests PASS; `cargo test -p nuraloumi-shell --lib --offline`: 152 tests PASS.

## Narrow next real acceptance

With the owner physically at the SL101, capture `sudo -n evtest --query /dev/input/event4 EV_SW SW_TABLET_MODE` in sequence closed, opened, closed, opened, with timestamps, plus a bounded read-only `evtest` event stream if needed. Distinguish event4 from headphone/microphone devices; establish event code and polarity from actual gestures. Only then invoke the owned observer's reversible notification canary and inspect physical displayed notifications for two cycles and debouncing; persistent activation comes after a verified PASS.

No active release, compositor, input source, service, device binary or browser runtime was modified in this probe. The browser's real GstGL/FBO-to-DMA-BUF-to-Sway linkage and both playback acceptance runs remain UNKNOWN/NOT RUN; host schema tests are not device evidence.
