# SL101 live Play C6BB29 — G0 gap and next executable proof

OCP: `NURALOUMI-20261129-SL101-LIVE-PLAY-60S-CAPTURE-20261129-C6BB29`  
Dispatch: `d723022a46774770b5b3eaa9d72a281d`  
Repository HEAD observed: `89063322d89462554752512f5b5cfaf2f31f8d80`

## First-hand preflight (2026-11-29 UTC)

- Authenticated `ssh -o BatchMode=yes -o ConnectTimeout=6 sl101` returned `armv7l` and boot ID `ab0a8dac-28af-4065-a073-8db02925a09b`.
- Device `hostname=sl101-nura`, `uid=10000`; one `sl101-sway` PID 1437 and one `wayvnc` PID 1484; no `nurabrowser-core` process during observation. Wayland socket `/run/sl101-desktop-user/wayland-1` exists.
- The active production symlink resolves to `/opt/nuraloumi/releases/59a198095c32c8416859eced1fbe1c4daae27397-video-hotfix-de0d47bc/bin`; it was not changed.
- Three private `nura-media-60s-*` candidate roots already exist. All their browser cores have SHA256 `3ad6499301b451a0e75c57dac6bbf65572a2760dc7c68a792adb4dd4befe4735`; WPEWebProcess and GStreamer `libgstopenh264.so` and `libgstlibav.so` are present. Plugin presence is **not** recursive ELF/ABI/ISA or decoded-frame qualification.
- `/home/user` filesystem had 85.4 GiB available and device CPU thermal sensor read 32750 m°C at observation. No thermal acceptance is inferred for load.
- Host command `python3 -m unittest discover -s local-state/worktrees/nurabrowser-sl101-60s-g0-20261128/scripts -p test_nurabrowser_capture_observe_c6.py -v` passed **15 tests**; negative controls include missing Play, stale/frozen compositor samples, forged writer, wrong ancestry and missing capture.

## Exact missing acceptance fact

`scripts/qualify_nurabrowser_nura_native.sh` accepts navigation or soak, sleeps 15 seconds, takes a compositor first screenshot, then samples the soak only every 10 seconds and takes one last screenshot. It never commands an actual page HTMLMediaElement `play()`/button click, does not collect 60 one-second moving compositor frames, and cannot prove that a video decoded. Existing C4/C5/C6 scripts in sibling worktrees are not wired into the current launch. A private root is available, but its full media closure and exact source provenance are still unverified; CI run 46192624297 must not be assumed qualified.

**Result: DEVICE_NOT_RUN / PLAY_NOT_PROVEN.** No private playback, compositor mutation, production activation, reboot, or soak was attempted. This is an honest stop at the missing runnable Play/telemetry mechanism; optional physical-touch signature ceremony is not required.

## Smallest runnable G1 acceptance

1. Read active lane/claim information; claim only new isolated harness paths. Verify device identity, lock availability, current Sway/WayVNC PID/hash, production symlink and thermal/memory budget before touching session. Select an existing source-matched candidate by manifest and recursive ARMv7-musl/softfp/no-NEON plugin closure, or fail specifically with named missing ELF/codec.
2. Add a bounded private harness using actual `https://www.tagesschau.de/` navigation, **programmatic Play explicitly labeled as such** (or actual button click), monotonic 1-Hz media clock/caps/frame counters, screenshots with SHA256 and pixel differences, GPU/software path logs and strict abort/cleanup. Preserve a per-run identity and raw receipts. Integrate C4/C5/C6 without modifying the live compositor, WayVNC or `/opt/nuraloumi/current`.
3. Verify negative control using frozen pixels or missing media progression, then run **exactly 60 seconds** under exclusive lock if all safety checks pass. PASS requires actual page Play, advancing media timing, independently changing compositor pixels and 60 timestamped observations; static screen or synthetic fixture must fail.
4. Only after the real 60s PASS and all independent CI/source/runtime/release gates pass, prepare a versioned candidate stage plus exact rollback review. No production switch or 30-minute soak.

This report and successful host observer tests are reproducible artifacts, **not** a 60s device PASS.
