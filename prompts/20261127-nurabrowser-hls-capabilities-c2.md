# Prove and instrument the WPE HTML5/HLS media path (C2)

## Goal
Find and fix a reproducible WPE 2.54.2 browser-engine/media API gap that prevents the actual tagesschau24 page's HLS video from progressing, with direct observable HTMLMediaElement evidence and honest HLS/MSE capability classification. Build host-only probes and tests while ARMv7 media CI compiles.

## Starting evidence
- Project nuraloumi, exact fresh media branch SHA 76aa5046ce1d1da1de691e126b2491cbc4ea9654, pending CI run 46029696057. Read project AGENTS.md and its required architecture/contract docs before edits.
- Actual page: https://www.tagesschau.de/multimedia/livestreams/livestream1; at last source inspection, HLS master https://tagesschau.akamaized.net/hls/live/2020115/tagesschau/tagesschau_1/master.m3u8, advertised H.264/AAC variants. Source negotiation may change; preserve capture timestamp and do not hardcode a success claim.
- Static 1805-second NuraBrowser page soak has no Play/decoded-frame proof. NuraPlayer VDE stack is separate.

## Exclusive lane
- Create owned worktree local-state/worktrees/nurabrowser-hls-capabilities-c2-20261127 on new branch nurabrowser-hls-capabilities-c2-20261127 based at 76aa5046ce1d1da1de691e126b2491cbc4ea9654; never modify dirty main/media CI worktree.
- Claim only components/nura-browser-engine/src/engine/**, components/nura-browser-engine/tests/**, NEW scripts/probe_nurabrowser_hls_caps_c2.py, scripts/test_probe_nurabrowser_hls_caps_c2.py, docs/qualification/NURABROWSER-HLS-CAPS-C2-20261127.md as needed. Do not touch C1 verifier, producer scripts/CI, C3 harness, production release.
- Investigate existing WPE options, GStreamer URI demux/decoders, MSE support and actual tagesschau player path. Separate native HLS URL support, MediaSource.isTypeSupported, canPlayType, buffered ranges, play promise/rejections, decode/present progress, audio, and page/player errors. Implement bounded, opt-in browser diagnostics/probes without compromising nav/bookmarks or logging private content.
- Use deterministic local media fixtures and a negative control to show nonmoving image cannot be PASS. If needed upstream WebKit lacks a required feature, document precise unsupported configuration and smallest viable builder follow-up rather than changing shared CI behind active job.
- No device side effects; no production browser replacement, no push, no 30-minute soak, no browser fleet task spawning.

## Acceptance
- Existing engine narrow tests in components/nura-browser-engine/tests/run-crosslane-host.sh or documented viable subset; python3 -m unittest scripts/test_probe_nurabrowser_hls_caps_c2.py -v; git diff --check.
- Tests falsify MediaSource missing, unsupported H.264/AAC codecs, stalled currentTime/frames, autoplay/Play rejection, manifest/network failure. Clear machine-readable verdict UNKNOWN/UNSUPPORTED/PROVEN, never PASS merely from page load.
- Document exact code paths, instrumentation capture and remaining hardware unknowns.

## Deliver
- One exclusive committed branch/worktree and exact SHA, agent_checkpoint at milestones and terminal state. No auto child prompts, no broad go/legacy retry. Preserve all others' dirty files.
