# Build a hermetic WPE ARMv7 media/GStreamer runtime closure (C1)

## Goal
Turn the source-only media-enabled WPE producer into a verifiable, self-contained candidate runtime with exact GStreamer plugin, H.264/AAC decoder, dynamic-library, ISA and provenance checks. Host-only. Do not assert playback readiness without device evidence.

## Starting evidence
- Project nuraloumi. Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md, current state/claims.
- Public, isolated media CI branch nurabrowser-media-ci-20261127 at 76aa5046ce1d1da1de691e126b2491cbc4ea9654; workflow 46029696057 has media_enabled=true and is asynchronous. Previous run 46029317248 failed on missing gst-plugins-bad-dev, already fixed in 76aa5046ce1d1da1de691e126b2491cbc4ea9654. Do not launch duplicate CI or change producer flags.
- The private older D16 browser root lacks all GStreamer media plugins. A green CMake build is not readiness.
- ARMv7 musl hard-float Cortex-A9 VFPv3-D16; absolutely no NEON/hardware divide/D32 assumption.

## Exclusive lane and workflow
- Create a fresh owned Git worktree local-state/worktrees/nurabrowser-media-closure-c1-20261127 on new branch nurabrowser-media-closure-c1-20261127, starting EXACTLY at 76aa5046ce1d1da1de691e126b2491cbc4ea9654, only through projmgrauth workspace tools. Do not alter dirty main or other worktrees.
- Claim the worktree and files; coordinate presence. Own scripts/verify_nurabrowser_media_candidate.py, scripts/test_verify_nurabrowser_media_candidate.py and NEW scripts/assemble_nurabrowser_media_closure_c1.py, scripts/test_assemble_nurabrowser_media_closure_c1.py, docs/qualification/NURABROWSER-MEDIA-CLOSURE-C1-20261127.md.
- Do NOT edit .github/workflows/, scripts/ci-build-nurabrowser-wpe-musl.sh, browser engine source, NuraPlayer, or another worker's files.
- Pin and verify the exact artifact SHA/build provenance before use; if CI is not complete, build deterministic fixtures and explicitly mark artifact verification pending. Inspect actual Alpine 3.22 ARMv7 plugin packages and enforce transitive DT_NEEDED / SONAME / dlopen module resolution, ABI/ISA disassembly, hashes, H.264/AAC + MPEG-TS/HLS plugin candidates. Do not assume gst-libav alone is proof.
- Make the candidate-private copied library/plugin tree hermetic; reject host/system fallback, symlink escapes, silent optional missing media roles, stale producer/source SHA, and non-D16/no-NEON binaries. Resource-safe bounded processing.
- MEDIA_CANDIDATE_READY remains no until actual physical HTML video frame/playback and sandbox evidence exists. Provide machine-readable preflight fields distinct from device gate.

## Acceptance
- python3 -m unittest scripts/test_verify_nurabrowser_media_candidate.py scripts/test_assemble_nurabrowser_media_closure_c1.py -v
- sh -n scripts/ci-build-nurabrowser-wpe-musl.sh, git diff --check.
- Falsification fixtures: missing MPEG-TS plugin, missing codec, wrong SONAME, unresolved dlopen, wrong ELF ISA/ABI, manipulated checksum, and symlink breakout all fail closed.
- Document actual observed vs still unknown; no production install, SL101 login, CI push, reboot or media PASS.

## Deliver
- Commit only claimed files to this exclusive branch, retain full SHA and isolated worktree, no push. Final agent_checkpoint for exact OCP task ID with artifacts, test output, blockers. No automatic children/followUpTasks, no chatgpt-ops go/retry. Do not touch 58 cancelled/archived historical prompts.
