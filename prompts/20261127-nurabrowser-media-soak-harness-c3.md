# Implement a gated SL101 video smoke and 1800-second livestream evidence harness (C3)

## Goal
Provide the missing reproducible, fail-closed on-device test harness so a future approved ARMv7-musl WPE candidate can prove a real tagesschau24 Play interaction, decoded/presented frame progression, device safety, and an uninterrupted 1800-second stream. This task BUILDS THE HARNESS ONLY and must not run it while MEDIA_CANDIDATE_READY=no.

## Starting evidence
- Project nuraloumi, source branch base SHA 76aa5046ce1d1da1de691e126b2491cbc4ea9654; media CI run 46029696057 still asynchronous. Read AGENTS.md, roadmap/architecture/contracts and existing docs/qualification/NURABROWSER-WPE-MEDIA-CONTRACT-20261127.md plus prompts/20261127-nurabrowser-tagesschau-livestream-30m-v2.md.
- Existing 1805-second tagesschau page soak was STATIC, not video. The safe target is physical configured SSH alias sl101, UID 10000, current Sway/WayVNC must remain intact. Live video has not been qualified.

## Exclusive lane
- Create owned worktree local-state/worktrees/nurabrowser-media-soak-c3-20261127, branch nurabrowser-media-soak-c3-20261127, based on 76aa5046ce1d1da1de691e126b2491cbc4ea9654. Claim only NEW scripts/qualify_nurabrowser_video_soak_c3.py and scripts/test_qualify_nurabrowser_video_soak_c3.py plus docs/qualification/NURABROWSER-VIDEO-HARNESS-C3-20261127.md. Do not edit C1/C2 files, producer or dirty main.
- Host-only implementation and tests. Never authenticate to the device or run a live test until a later explicit integration gate receives proven MEDIA_CANDIDATE_READY=yes, exact staged candidate hash and verified device identity. No packages, kernel/DRM/VDE, compositor/WayVNC restart, reboot, or release symlink.
- Implement dry-run default and explicit locked target gate; isolate candidate processes and evidence directory. Record actual page Play gesture (not only URL open), player state, monotonic time, decoded/presented frame counters with freshness, at least two disjoint nonidentical rendered frames and audio evidence/UNKNOWN. Distinguish player seek/time stagnation vs stream stall/geo/network/auth.
- Two phases: <=60s smoke THEN 1800s continuous soak, independently gated. Hard abort: aggregate candidate RSS >=700 MiB, MemAvailable <=100 MiB, CPU >=70 C, skin >=60 C, process/Wayland identity changes, repeated decoder errors, stagnant frames, shell termination. Bounded cleanup only of marked candidate descendants and before/after current release/session invariants. Evidence output machine-readable and timestamped.
- Device probe source may be mocked; tests MUST NOT execute SSH, mutate /opt or interact with Wayland. Refuse stale/missing evidence and artificially repeated frames; no synthetic PASS on manufactured samples.

## Acceptance
- python3 -m unittest scripts/test_qualify_nurabrowser_video_soak_c3.py -v and git diff --check.
- Negative fixture cases: one static page or repeated screenshot, absent click, time jump, frame counter reset, 1799s or gaps, CPU/RAM/temp overlimits, PID/compositor changes, malformed path, Ctrl-C cleanup. Reject all.
- Documentation states precise safe future invocation but reports DEVICE_TEST=NOT_RUN; no fake 30m completion.

## Deliver
- Commit exclusive files in worktree, exact SHA and tests, agent_checkpoint with correct OCP ID; no push, no device action, no follow-up child prompts/legacy go.
