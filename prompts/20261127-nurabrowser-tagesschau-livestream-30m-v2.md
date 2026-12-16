# NuraBrowser SL101: real tagesschau24 livestream 30-minute qualification (V2)

## Dependency gate — do not start the soak early
This is a NEW dependent task in project nuraloumi. Do not retry cancelled
historical OCP tasks. Execute only after the media-rebuild V2 checkpoint
supplies `MEDIA_CANDIDATE_READY=yes` with exact artifact/hash evidence.
If the gate is missing or no, do not start any physical 30-minute test;
report `BLOCKED_MEDIA_CANDIDATE`, preserve evidence and stop cleanly.

## Target and observable result
- Official page: `https://www.tagesschau.de/multimedia/livestreams/livestream1`
  (international tagesschau24); optionally contrast the Germany-only
  `https://www.tagesschau.de/multimedia/livestreams/livestream3` but do not
  confuse geo denial with decoder failure.
- Read-only source check 2026-11-27: the international page embeds HLS
  `https://tagesschau.akamaized.net/hls/live/2020115/tagesschau/tagesschau_1/master.m3u8`
  (`application/vnd.apple.mpegurl`). At inspection, this advertised 50-fps
  H.264/AAC variants: 480x270 `avc1.4d401e,mp4a.40.2`, 640x360 and
  960x540 `avc1.4d401f,mp4a.40.2`, 1280x720
  `avc1.640020,mp4a.40.2`. Reinspect at test time and record whether the
  page actually selects HLS. Direct URL playback is a separate probe, not
  acceptance for the actual player.
- On physical `ssh sl101` as UID 10000, launch ONLY the proven private
  ARMv7-musl WPE candidate through the existing owner-authorized Bubblewrap
  test method. Interact with the **actual page Play control**, record a
  timestamped gesture, verify playback begins, then maintain **1,800
  consecutive seconds of moving livestream video**.
- Record periodically monotonic player time/state, decoded/presented frame
  progress, at least two disjoint nonidentical on-screen frames, audio
  evidence or explicit AUDIO_UNKNOWN, network segment/manifest/codec
  negotiation, actual GStreamer plugin/sink and VDE-vs-software decoder
  provenance, errors/rebuffer, CPU/skin temps, available memory, per-role RSS,
  PIDs and exit/cleanup.

## Safety and exact validation
1. Open one nuraloumi projmgrauth workspace, read project instructions,
   current status/claims and dependency checkpoint. Use only configured
   `ssh sl101`. Never request credentials, change SSH policy, install
   packages, alter production release, reboot, restart Sway/WayVNC,
   replace Mesa/VDE/kernel, or kill unrelated processes.
2. Assert exact staged root hash, architecture and device identity; snapshot
   current release symlink and Sway/WayVNC PID before/after; reject if
   another candidate WPE run already owns the session/lock.
3. Use a dedicated per-run evidence directory and bounded cleanup trap;
   monitor every <=10 seconds and abort on aggregate browser RSS >=700 MiB,
   MemAvailable <=100 MiB, CPU >=70 C, skin >=60 C, missing browser/helper,
   compositor change, repeated decoder error or video stall. Never
   silently restart the browser to hide a failure.
4. Distinguish (a) webpage opened, (b) Play clicked, (c) stream
   buffered/decoded, (d) live moving pixels and monotonic progress, and
   (e) audio output. Record each separately. A 30-minute static page
   with 163 samples is **not** a PASS.
5. Collect exact screenshots/hashes, logs, device command receipts,
   input/decoder/sink evidence, return codes, and the entire 1,800-second
   sample sequence. Explicitly report geo/network/auth/codec/player
   blockers. Keep original 2026-11-27 qualification files untouched.

## Deliverable
New `docs/qualification/NURABROWSER-TAGESSCHAU-LIVESTREAM-30M-20261127.md`
with `LIVESTREAM_30M=PASS/FAIL/BLOCKED`, tested URL, stream start/end
timestamps, frame/time evidence, safety/cleanup result, and release NO-GO
until independent security/touch gates close. Create no further automatic
OCP follow-up tasks; checkpoint one self-contained next action if blocked.
