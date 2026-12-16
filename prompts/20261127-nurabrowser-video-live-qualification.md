# Run a bounded real Tagesschau video playback experiment on the SL101

## Goal
Perform the owner-requested, supervised **real** video Play test in the isolated ARMv7/musl NuraBrowser on physical Nura SL101, ideally 30–60 seconds of playback, and capture what happens to picture, audio, WebKit, GStreamer decoder, CPU/RAM/temperature and compositor. Do not substitute the 30-minute static page soak or a direct MP4 URL for clicking the actual page player without labeling the distinction.

## Existing evidence and first blocker
- Prior NuraBrowser 1805-second stable page run `native-goJdjP`: 163 health samples, 177 URI/tab pairs, three unchanged WPE processes, real 1280x800 pixels; independent verifier PASS only for static one-tab stability.
- Test candidate and launcher: `local-state/build/nurabrowser-d16/assembled-crypto-graphics/`, `scripts/qualify_nurabrowser_nura_native.sh`, device-private candidate staging described in `docs/qualification/NURABROWSER-NURA-NATIVE-BWRAP-20261127.md`.
- At 2026-11-27T08:26Z the canonical `ssh sl101` read-only probe failed `Permission denied (publickey,password,keyboard-interactive)`. This is an explicit auth blocker: use only the existing configured identity and stop on another refusal; do **not** invent/copy credentials, switch accounts, modify SSH, tunnel around controls or retry alternate routes. Host-only preparation can proceed meanwhile.
- The private root appears to lack GStreamer libs/plugins; a separate media-contract worker may be active. Coordinate, do not modify its files or claims.

## Safety / ownership
- Preserve current NuraLoumi release, symlink, Sway, WayVNC and desktop PIDs; no system installation, package overwrite, reboot, kernel/DTB/Mesa/VDE changes, blanket process kill or root-shell operation.
- Explicitly verify device+user identity, baseline processes, UID-owned isolation and source-root hashes before each launch; only use the already owner-authorized candidate-only Bubblewrap session and the known SL101 SSH alias if it authenticates normally.
- Build a unique, bounded, cleanup-safe test harness under e.g. `scripts/qualify_nurabrowser_video_20261127.sh`, its tests and a new qualification report; request narrow workspace path claims. Capture logs and screenshots in a separate `local-state/qualification/nura-video-20261127/` tree, do not overwrite the earlier 30-minute run or active worker files.
- Before attempting page interaction, establish a reliable, target-scoped input method and timestamp the actual Play gesture; if only direct media URL can be opened, label that as a separate probe. Never claim physical wl_touch, audio output or fps from screenshots or menu metadata alone.
- Monitor process identities, memory/thermal thresholds (RSS <700 MiB, available RAM >100 MiB, CPU <70 C, skin <60 C), WebKit/JS/media bus errors, active decoder and sinks. Abort on threshold, crash or unrelated desktop change; cleanup only marked candidate processes. Capture before/after baseline and verify it.

## Acceptance
1. Either a real physical-device 30–60-second player experiment with timestamped Play action, WebKit/media logs, two or more nonidentical rendered frames, sound evidence or explicit audio-UNKNOWN, decoder/plugin provenance, resource samples, crash and cleanup checks; or a precise AUTH_BLOCKED report without claiming a device run.
2. Cross-check video codec negotiation vs the actual private WebKit/GStreamer root, distinguish software decode, VDE decode and Grate presentation. A nonmoving screenshot is not proof of playback.
3. Provide a repeatable negative control (missing codec or invalid media), bounded command and rollback procedure; no release promotion until sandbox, touch and media gates are qualified.
4. Preserve dirty tree, document exact run receipt and hashes; coordinate with the media-contract worker and publish self-contained follow-ups for any remaining implementation gaps.

## Handoff
Milestone and final `agent_checkpoint` with exact artifacts/tests and `DEVICE_PASS` / `DEVICE_FAIL` / `AUTH_BLOCKED` status. Never dispatch duplicate live device tests. Stop after the bounded test, no production deployment.
