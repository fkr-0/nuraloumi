# NuraBrowser SL101: media-enabled WPE 2.54.2 candidate and verifiable closure (V2)

## Canonical task
Project: nuraloumi. This is NEW bounded work, not a retry of the cancelled
2026-11-25 queue or the cancelled 2026-11-27 media-contract task. Do not
resurrect, replay, or generate children from those historical tasks.

## Goal
Fix the exact ARMv7-musl VFPv3-D16 NuraBrowser WPE WebKit 2.54.2 build so
HTML5 video can actually negotiate/decode and present the tagesschau24 live
stream; produce a separately staged candidate and falsifiable proof. The
existing software-rendered 1805-second page soak is not video qualification.

## Deterministic starting point (verified 2026-11-27)
- Builder `scripts/ci-build-nurabrowser-wpe-musl.sh` explicitly passes
  `-DENABLE_VIDEO=OFF -DENABLE_WEB_AUDIO=OFF -DUSE_GSTREAMER=OFF`.
- Exact candidate
  `local-state/build/nurabrowser-d16/assembled-crypto-graphics/` has no
  `usr/lib/gstreamer-1.0` plugin tree or `libgst*` runtime objects, and
  `usr/lib/libWPEWebKit-2.0.so.1.11.5` has no libgst DT_NEEDED edge.
- Candidate is `UNQUALIFIED` with no runtime.json. The separately qualified
  NuraPlayer VDE/GStreamer path is NOT automatically a WPE video backend.
- Hardware is Tegra2 ARMv7 VFPv3-D16, no NEON/D32/hardware-divide; system
  kernel `7.0.1-postmarketos-grate-dmavde1`; real device `ssh sl101`.

## Execution contract
1. Open one nuraloumi workspace through projmgrauth. Read AGENTS.md,
   ROADMAP.md, DESIGN.md, architecture/qualification documents, git status,
   active sessions and path claims before edits. Preserve every existing
   dirty file, especially both 2026-11-27 qualification docs. Claim exact
   paths. Do not overwrite a concurrent worker's implementation.
2. Read WPE 2.54.2 upstream media build configuration, actual producer
   provenance, Alpine packages and exact candidate ELF/plugin closure. Make
   the smallest source-level media enablement with signed, pinned target
   libraries/plugins/codecs. Verify CMake cache and target compile/link.
   Distinguish support for H.264/AAC, DASH/HLS/MSE, software decode, audio,
   VDE hardware decode and actual Wayland presentation; do not infer one
   from another.
3. Create a deterministic fail-closed host verifier with negative controls,
   including feature-disabled, missing GStreamer/plugin/codec/ABI cases.
   Provide a complete SHA/SONAME/dlopen closure and D16/no-NEON audit.
4. Work only in an isolated private staging root; do not touch production
   `/opt/nuraloumi/current`, installed packages, compositor, WayVNC,
   boot/kernel, DRM/VDE or NuraPlayer services. No production deployment,
   CI publish, service restart, forced memory cleanup or broad process kill.
5. Produce `docs/qualification/NURABROWSER-WPE-MEDIA-CONTRACT-20261127.md`
   with exact commands, tests, build IDs/hashes, blockers and a precise
   `MEDIA_CANDIDATE_READY=yes/no` gate for the dependent 30-min test.
   If rebuilding exceeds local resources or needs authorization, stop
   truthfully at an actionable, reproducible blocker. No fake PASS.

## Acceptance
- `MEDIA_CANDIDATE_READY=yes` requires a newly built ARMv7-musl candidate
  with video/GStreamer enabled, pinned verified plugin/codec closure, loader
  and ISA checks, a live HTMLMediaElement playback/decoded-frame proof, and
  a candidate-only on-device 30–60-second media smoke that preserves
  production. If only host build is complete, report `no`.
- The **final 30-minute tagesschau24 livestream test belongs to the
  separate gated qualification task**; do not initiate a second parallel
  device soak or label generic MP4 playback as the livestream.
- Checkpoint exact artifacts/results through projmgrauth. Do not issue
  additional OCP followUpTasks automatically; give operator one bounded
  proposed next action if blocked.
