# NuraBrowser WPE 2.54.2 media rebuild — 2026-11-27

**MEDIA_CANDIDATE_READY=no**. This is source-preparation plus a fail-closed
host preflight, **not** a built media candidate or video qualification.

## Pinned initial evidence

- Repository HEAD at inspection: `b5cd8268d7bb8df0f4934381b826b51edaa34bc7`.
- Existing WPE source tar expected SHA-256:
  `f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56`.
- Existing producer documented in `NURABROWSER-D16-FULL-CLOSURE-20261127.md`:
  run `45595341644`, source commit `844dc30c7885027d06ef3940dcf402607c981720`.
- Existing `local-state/build/nurabrowser-d16/assembled-crypto-graphics`
  has no `usr/lib/gstreamer-1.0` and no `libgst*` closure. Its prior private
  Wayland/page soak is **not** HTML5 video evidence.
- Existing builder unconditionally used `ENABLE_VIDEO=OFF`,
  `ENABLE_WEB_AUDIO=OFF`, `USE_GSTREAMER=OFF`.

## Source changes and reproducible qualification route

The original builder retains its default non-media behavior. Explicit
`CI_WPE_MEDIA=1` installs Alpine GStreamer build/decode candidates, requests
three CMake media features and rejects their disabled cache results. Resume is
forbidden in media mode to prevent reusing the video-disabled Ninja tree.

Build only under a **new private output directory** with the existing
`scripts/ci-build-nurabrowser-wpe-musl.sh` container contract, setting
`CI_WPE_MEDIA=1`, `CI_WPE_RESUME=0`, and the exact pinned `CI_SOURCE_SHA`.
The source tar and `/work` must be read-only; `/out` is a new private mount.
Do not reuse `local-state/build/nurabrowser-d16/` or install into `/opt`.

After build, run:

    python3 scripts/verify_nurabrowser_media_candidate.py \
      --root PRIVATE_OUTPUT/stage \
      --cmake-cache PRIVATE_OUTPUT/build/webkit/CMakeCache.txt

This preflight currently **always exits nonzero**. It has necessary but not
sufficient checks: CMake options, ARM ELF, explicit GStreamer link and core
plugins, H.264/AAC decoder candidate and MP4 demuxer. It refuses to issue a
readiness verdict even if all these filenames exist. Complete the verifier
with recursively pinned ELF `DT_NEEDED` plus `dlopen` plugin/codec SHA/SONAME
closure, musl hardfloat ABI, instruction disassembly (D16, no NEON, no
hardware division), actual GStreamer caps negotiation and decoded frames.

## Distinct media gates

| Feature | Evidence | Current result |
|---|---|---|
| WebKit video/GStreamer build | New CMake cache plus linked ARM objects | Not built |
| H.264 video + AAC audio | Pinned plugins/codec and negotiated caps | Unknown |
| HLS/DASH/MSE used by tagesschau24 | Real stream manifest and source-buffer behavior | Unknown |
| Software decode throughput | Decoded frame counts/time on Tegra2 | Unknown |
| VDE hardware decode | WPE-specific sink/decoder and DMA-BUF proof | Unknown; NuraPlayer evidence is separate |
| Wayland video presentation | Real advancing pixels in private browser | Unknown |
| 30–60 s candidate-only smoke | `ssh sl101` isolated private root, no production changes | Not run |
| 30 min tagesschau24 livestream | Separate dependent OCP qualification task | Not authorized in this task |

The new media-build option is **not a pinned-runtime closure**: Alpine package
versions, plugin hashes and exact WPE media CMake compatibility are only known
after a successful fresh build and must be captured before a candidate can
advance. The current media build has not been attempted, and no codec/licensing,
performance or hardware decode claim is warranted.

## Device and release safety

No production installation, symlink change, compositor/WayVNC restart, NuraPlayer
change, kernel/DRM/VDE mutation or 30-minute soak is part of this work.
Candidate readiness may switch to `yes` **only** following all of: a new media
enabled ARMv7-musl artifact, complete pinned plugin/ABI/ISA closure, real
HTMLMediaElement decoded-frame proof and isolated on-device 30–60 s video
smoke with visible frame advancement. Host-only passing tests remain `no`.

## Operator next action (one bounded continuation)

Provision a fresh private ARMv7 Alpine build root using `CI_WPE_MEDIA=1`,
record exact installed APK versions and CMake/Ninja outcome, then extend the
fail-closed verifier against its actual installed plugin graph. Do not start
the dependent livestream soak until the media gate is independently satisfied.
