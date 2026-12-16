# Qualify and repair the NuraBrowser WPE media producer/runtime contract

## Goal
Establish whether the exact ARMv7-musl VFPv3-D16 WPE WebKit 2.54.2 candidate can play Tagesschau H.264/AAC video, and repair reproducible host-side media build/runtime omissions where feasible. Never call the page-only 30-minute soak a video test.

## Evidence and context
- Private candidate: `local-state/build/nurabrowser-d16/assembled-crypto-graphics/` (candidate-only, no runtime.json). Producer run `45595341644`, source SHA `844dc30c7885027d06ef3940dcf402607c981720`.
- `docs/qualification/NURABROWSER-NURA-NATIVE-BWRAP-20261127.md` records 1805 seconds of stable one-tab HTTPS/Wayland, not video playback.
- Preliminary local read-only inventory on 2026-11-27 found no `usr/lib/gstreamer-1.0` or GStreamer/FFmpeg libs under the exact assembled browser root. This is evidence of a missing private media closure, not yet evidence of WebKit's build flags.
- The separate NuraPlayer's private VDE/GStreamer/Grate stack is not automatically wired into WPE. The browser soak explicitly used software rendering (`softpipe`).

## Scope / ownership
- Read exact producer manifests, WebKit CMake/Meson flags, ELF `DT_NEEDED`, plugin searches and GStreamer feature checks. Authenticate inputs and report enabled/disabled/unknown HTML5 video, MediaSource, audio output and codec support separately.
- Produce a deterministic host-only feature/runtime verifier with negative controls; prefer new unique `scripts/verify_nurabrowser_media_20261127.py`, tests and `docs/qualification/NURABROWSER-WPE-MEDIA-CONTRACT-20261127.md`, after narrow path claims. Fix a source/build omission only within independently claimed files and with reproducible tests.
- Keep complete library/codec/loader/ABI SHA evidence, D16/no-NEON assurance, and clear distinction between software decode, Grate rendering, and the VDE hardware path.
- No SL101 device mutation, CI dispatch/push/release, no live service changes. Preserve dirty files and active sandbox-worker claims.

## Acceptance
1. Exact pinned producer feature flags and media dependency closure are demonstrably tested; do not infer support merely from WebKit version or `strings`.
2. Show whether a playable H.264/AAC `video/mp4` path is feasible in the current exact root, naming the first deterministic blocker and a minimal, bounded fix.
3. Test host verifier against the candidate plus at least one negative fixture (missing plugin, disabled feature or codec) and report exit codes.
4. If code changes are made, run relevant narrow tests, inspect final diff and commit only own reviewed files; otherwise provide a falsifiable host-only qualification report and next steps.

## Handoff
Checkpoint all material milestones with `agent_checkpoint`, exact tests, paths, hashes and follow-ups. Final status must distinguish HOST PASS, DEVICE PENDING, and release NO-GO. If another substantial independent issue emerges, provide scoped followUpTasks; do not duplicate active workers or touch their files.
