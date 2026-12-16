# SL101 Grate real-page video qualification — G0 (2026-11-30)

G1 follow-up: `docs/qualification/NURABROWSER-GPU-BOUNDARY-G1-F8B029-20261130.md`.
The physical 25-second **static-color** control ran privately, but still did
not establish source-FBO or Sway ROI pixel provenance. All gate states below
remain unchanged; 60s and 1800s cannot be claimed.

## Result

| Gate | Result |
| --- | --- |
| `GPU_PATH` | `UNKNOWN` — Grate libraries mapped, GPU pixels/presentation unproven |
| `REAL_PAGE_60S` | `BLOCKED` — no 60 consecutive seconds of frame-level visible playback |
| `REAL_PAGE_1800S` | `NOT_RUN` — strictly conditional on 60s PASS |
| `DEVICE_DEPLOY` | `PRIVATE_CANDIDATE` — private diagnostic verifier staged; no production release switch |

The 25-second bounded diagnostic used the **genuine** `https://www.tagesschau.de/multimedia/livestreams/livestream1` URL (browser load only; **no real-page Play control click evidenced**), existing private CI WebKit 46192624297 root and Grate Mesa25 path. It was intentionally *not* an acceptance test. Physical `.106` reports ASUS SL101, ARMv7 Linux `7.0.1-postmarketos-grate-dmavde1`. Host repo HEAD at entry: `f25a10bcbac17428431546dd901bdc93fb24016e`; dirty shared changes preserved.

## Physical evidence and controls

- Private run ID `native-nPjllD`; device UTC approximately 05:19:37–05:20:40, 2026-11-30. Runner: `local-state/operator-live-video-20261130/qualifier-grate-gles2-hls-noglsink.sh`; `NURA_QUAL_ROOT` set to `/home/user/.local/state/nura-media-60s-ci46192624297.BclaJB/runtime-root`, mode `soak`, hold 25. Tool exited 0; four resource samples at 11-second intervals.
- WebProcess PID 6179 maps `libgallium-25.0.7.so`, `libEGL.so.1.0.0`, `libGLESv2.so.2.0.0` from the private Grate group and `/usr/lib/libgstgl-1.0.so.0.2603.0`. This proves **library selection**, not active GPU commands, texture values or visible presentation.
- Decoder: `NOT_PROVEN` (libva initialization warnings; no confirmed Tegra VDE counter). GLES/Grate: `NOT_PROVEN` despite selected libraries. DRM/DMA-BUF Sway presentation: `NOT_PROVEN`. Codec/audio: `UNKNOWN`.
- `wayland-first.png` SHA256 `40f908d6c61f6239a926957dbb12ef5b34708c24edc02f03998cf65d7578bb5f`, `wayland-last.png` SHA256 `67a3207d612e8973f493114628ca712a4c4a1b02b7e234b63a04982c6c3bccad`. Different **whole screen** hashes are not evidence of moving video pixels. No per-second FPS histogram, video-ROI cadence or source manifest verification was obtained. In particular no 20-fps claim is made.
- Peak observed aggregate browser RSS 269584 KiB, minimum MemAvailable 697596 KiB, maximum CPU 39.5°C, skin 32°C; no configured resource abort. Sandbox and private candidate retained. On exit: `PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`, `WAYVNC_UNCHANGED=yes`; no surviving WebProcess. Original release link resolves to `/opt/nuraloumi/releases/59a198095c32c8416859eced1fbe1c4daae27397-video-hotfix-de0d47bc/bin`; Sway PID 1430, WayVNC PID 1469 before/after.
- One cleanup diagnostic reported `Permission denied` reading `/proc/6179/environ` after process exit. It did not alter the active session.
- Private device evidence `/home/user/.local/state/nura-sandbox-qualification-20261127/runs/native-nPjllD/` contains `engine.log`, `proc.txt`, `maps-*.txt`, `soak-samples.log`, and Sway first/last PNGs. No private paths should be included in outbound publication.

## New reproducible gate and private stage

`scripts/nurabrowser_gpu_presentation_gate.py` consumes **independently established per-displayed-frame** monotonic time/ROI hash/renderer/Wayland buffer/source/session receipts. It rejects sparse screenshot proxies, software pipes, wl_shm, duplicate/static video, short playback and session switches. `python3 -m unittest scripts/test_nurabrowser_gpu_presentation_gate.py -v`: **6/6 PASS**, including a positive synthetic 24fps unit fixture and five falsifying controls. The synthetic fixture validates the algorithm only, never the device. This evaluator cannot certify its input provenance; compositor instrumentation is mandatory.

Staged verifier on SL101 (private, not active release): `/home/user/.local/state/nura-media-60s-ci46192624297.BclaJB/gpu-presentation-gate-21cf83.py`, SHA256 `df91fd82a963402b8dada5a8fb2ae620f74e6c7c8e042b5c5a8a772635756c4b`. Existing versioned CI runtime was reused unchanged. Rollback: stop only owned candidate (already exited), remove this isolated verifier after review if desired; production symlink never touched.

## Exact gap and next experiment

The key missing fact is whether Grate produces nonblack pixel buffers that Sway really displays at >=20 distinct frames/sec while the real-page player runs without a freeze. Previous Grate controls were black and the software HLS fixture was non-GPU. Next: in exclusive private sandbox, inject a **known animated GLES2 color/texture control** into the already-compatible WPE runtime; sample source FBO, Wayland `zwp_linux_buffer_params_v1` / commit / release, Sway display ROI and frame timestamps on the same clock. If source pixels nonblack but Sway is black, investigate format/stride/fence import; if source black, fix EGL/texture context or GstGL interop. Confirm GPU command/activity counters independently. Only then click the genuine Tagesschau page Play control and collect 60 contiguous seconds of signed-off compositor receipts; evaluate with the new gate. Do not start 1800s until 60s passes. The sampler must never manufacture frame rows from a 1-Hz screen grab or from decode callbacks alone.

No source GPU repair, production promotion, 60s PASS or 1800s run is claimed for G0. The single narrower G1 follow-up owns the missing accelerated presentation discriminator.
