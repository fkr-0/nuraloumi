# SL101 CI + media + 60s page-Play integration — G0

Task: `NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G0-20261129-170D9B`

## Actual remote source evidence (2026-11-29 UTC)

- GitHub `CI` run `46192621230`: completed **failure**, SHA
  `d16a48677d8353a438bf1aaa7e5ceb3b19490fec`; Format, Check, contracts
  and Test succeeded, **Clippy failed**. This is not a green Rust receipt.
- WPE candidate run `46192624297`: completed **success**, same SHA, event
  `workflow_dispatch`, on branch `nurabrowser-gstgl-integration-4lane-20261128`.
  Uploaded `nurabrowser-wpe-musl-unqualified-<SHA>` (53,071,372 bytes),
  GitHub digest
  `sha256:675992f8c0e25073de5dbeecc51e66a458e8aa4c5442c27c4d80cc147c722947`.
  The upload label and workflow provenance explicitly say **UNQUALIFIED**.
  A successful producer job is not an approved runtime/ELF/media closure.
- A second build-log artifact digest is
  `sha256:3d4f882326ce7de07cb5ed0ba91c15ee70454e2c43b405bf52615e4e48223d96`.
  These are GitHub *archive* digests, not installed ELF file hashes.
- Current checkout HEAD is `89063322d89462554752512f5b5cfaf2f31f8d80`,
  with concurrent uncommitted work. Neither older run qualifies HEAD.

## Local repeatable integration contract

`python3 -m unittest scripts/test_verify_sl101_ci_video_integration.py scripts/test_sl101_live_play_g1.py -v`

The standalone verifier is
`python3 -m scripts.verify_sl101_ci_video_integration RECEIPT.json`.
Its receipt JSON keys are `source_sha`, `runs.rust`, `runs.wpe`, `artifact`,
and `video`. Runs require `id`, `headSha`, `status`, `conclusion`, and
`workflowName`. Artifact requires matching `run_id`, `source_sha`, SHA-suffixed
`name`, GitHub `sha256:` digest, `expired=false`, `runtime_qualification=QUALIFIED`,
ARMv7 musleabihf/VFPv3-D16/no-NEON and independently qualified loader,
plugin and decoder (`PASS`). Video requires matching source SHA and archive
digest, relative `receipts_path` and its SHA256, and explicit verified device,
exclusive session, rollback, thermal/resource abort, raw-frame manifest and
process-origin evidence. The referenced JSONL must pass the 60 one-Hz
page-owned media clock/frames plus independent compositor hashes verifier.

**Trust limit:** The receipt is reviewable, not cryptographically attested.
Boolean `verified` fields are only claims until a reviewer cross-checks the
raw device records, source process logs and frame SHA256 manifest. A successful
local invocation returns `INTEGRATION_RECEIPT_CONSISTENT_REVIEW_REQUIRED`,
never hardware PASS. Unit-test fixtures are synthetic and not device evidence.

## Version-pinned, bounded live test procedure (not executed)

1. **Upstream source:** review exact Clippy and WPE sibling patches and
   ownership; choose one commit SHA and ensure reviewed outgoing diff is free
   of private infrastructure. Only after one authorized upstream trigger,
   retrieve remote run status, head SHA, job conclusion, artifact name, size,
   GitHub digest and downloaded payload SHA256. Reject any run from a different
   SHA, or a merely successful `UNQUALIFIED` producer.
2. **Offline qualification:** inspect the actual payload's ELF interpreter,
   recursive DT_NEEDED/dlopen and GStreamer plugin closure, musl versus glibc,
   ARM32 hardfloat/VFPv3-D16 with no NEON/D16+ registers, video/audio feature
   availability, and manifest source hashes. Bind exact qualified runtime and
   test binaries to the same pinned SHA and archive digest. Keep old runtime.
3. **Device preflight, only once online:** read trusted `sl101` identity (model,
   SD/eMMC CID, kernel/DTB, boot root), current release link/hash, Sway and
   WayVNC PIDs and renderer, memory/free storage, CPU/thermal measurements.
   Acquire exclusive device/session ownership; a busy or changed session is an
   abort. Preserve known-good software renderer and rollback hashes.
4. **Candidate-only session:** launch the qualified private WPE binary without
   modifying `/opt/nuraloumi/current`, live Sway/WayVNC, seat/KMS ownership,
   boot parameters or global loader paths. Use a scoped Play-only action on
   the actual `https://www.tagesschau.de/` page. Record whether Play was
   programmatic, pointer, keyboard or touch; never imply physical input.
5. **Bounded 60 seconds:** each monotonic second collect page-owned URI,
   HTMLMediaElement Play event/current time/presented frames, candidate PID,
   immutable release/Sway/WayVNC PIDs, independent `grim` compositor capture
   SHA256 and original capture file, plus audio/codec errors and CPU/RSS/thermal.
   Abort immediately on temperature/resource threshold breach, loss of Sway,
   WayVNC/SSH, release mutation, crash, uncontrolled growth or ownership loss.
   Set quantitative thresholds based on live preflight and existing device
   limits before start; do not invent a temperature bound here.
6. **Cleanup:** terminate only the candidate; verify unchanged release hash,
   Sway/WayVNC continuity and recovered resources, release lock, retain raw
   JSONL, browser/media logs, frame files and digest manifest. Run G1 receipt
   verifier and integration receipt verifier; reviewer independently checks
   original device provenance. Do not upgrade an unattested structural PASS
   to physical PASS.

**Forbidden in this lane:** production promotion, flash, reboot, deep suspend,
30-minute soak, or a device attempt while ownership/qualification is unresolved.

## Runnable next action

After sibling CI/ELF fixes are reviewed and integrated into a clean,
source-pinned commit, retrieve **both** new GitHub run and artifact responses;
require remote Rust Clippy green and a qualified media payload at the exact
same SHA. Populate the evidence receipt only from observed metadata and
independent ELF/media test logs. Then execute the bounded 60s procedure when
the SL101 is online and exclusive ownership can be established.
