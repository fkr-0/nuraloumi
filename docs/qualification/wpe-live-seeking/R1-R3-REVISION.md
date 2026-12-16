# Live seeking R1–R3 — independent-review revision

Canonical OCP: NURALOUMI-NURALOUMI-LIVE-SEEKING-R1-R3-20261202-20261202-0A4577.
Dispatch: cc02d84626904614a29b774acdcd4f9c.
Exact parent 0e46a862e93f8be93f5fa3e8ec0b9727828fdd9a; graphics parent
ec825873dfe05860c265ad815446553a4b827d97 unchanged. The independent
REQUEST_CHANGES review is preserved, not modified. Patch SHA-256:
687bfee379725d78ada6744840ac41d5623b9e23dc8f1439cb09bc64cd03cd35.

**Source review candidate only; not native WebKit qualified.** The independent
reviewer must review this revision; build profile CI_WPE_LIVE_PATCH=0 and
runtime WEBKIT_GST_LIVE_SEEKABLE_RANGE default off remain mandatory.
No release, push, CI, device, host GPU, or full local WebKit build.

## R1 — actual cancellation, not stock no-op

The loaded/idle early return now precedes the admission and generation fence.
Active cancellation fences before the READY transition. The original reviewer
script was executed against the exact parent and reproduced the defect.
The expanded full generated cancelLoad test passes idle, loaded and active
cases, including fence-before-transition. Resumption and metadata tests exercise
the admission state independently with native Gst bus messages.

## R2 — state synchronization

Use the existing main-thread m_currentState snapshot (updated by updateStates)
and a shared atomic below-PAUSED observation from the pipeline's sync bus
STATE_CHANGED message. No new gst_element_get_state/query or raw GST_STATE
read in the admission method. A queued READY message closes admission before
the main-thread PAUSED snapshot updates; resumption requires PAUSED and
metadata. The native Gst query/signal ABI is exercised by the harness. This is
not TSAN or full WebKit runtime proof.

## R3 — explicit live promise owner

A live-owned seek holds a monotonic operation serial, URI/terminal seek
revisions, start time, explicit GstEvent sequence and per-active-sink arrival
mask. Existing stock m_seekPromise is touched by live reject/finish only while
the exact owner is current. Cancel, load, redirect, READY, errors, EOS,
suspension, overlap and a five-second completion deadline retire the owner,
clear pending flags, remove probes and settle the promise. A duration refresh
alone does not retire an in-flight seek. A stale early timer re-arms rather
than rejecting the newer owner. The URI signal schedules main-thread
validation with a weak player reference. Pending live dispatch uses the actual
NO_PREROLL gate and does not rely on sawLive after invalidation.

Native playbin evidence rejects the tempting but incorrect assumption that
the pipeline ASYNC_DONE sequence is the original seek sequence. The real HLS
and VOD probes report accepted seek events, matching audio and video SEGMENT
and first BUFFER observations, and a distinct pipeline ASYNC_DONE sequence.
The revision therefore uses correlated downstream sink events/buffers for
live-owned completion; stock finishSeek/didPreroll and SUCCESS-only completion
cannot resolve a live owner. The live path uses the existing doSeek code with
an explicit serial and a single flush event; no second seamless seek. Both
active linked sinks must report; unavailable/unlinked sinks fail closed.
Stock doSeek virtual signature and non-live dispatch remain intact. Rate
updates are deferred while live ownership is active, then reevaluated on
successful correlated completion. Native error/expiry recovery and rate
change interactions still require browser evidence.

The DOM seekable() override composes a live interval from one typed snapshot,
not independent min/max calls at an expiry boundary. Non-live and runtime-off
paths retain the stock interface; opt-in finite typed results use zero to
duration. The original native-browser fixture now includes overlapping seeks
and cancel during an outstanding seek.

## Evidence

| Gate | Result | Receipt |
| --- | --- | --- |
| Original independent R1 negative on 0e46a86 | reproduced exit 1 inside reviewer script | r1-original-negative.log |
| Full generated cancelLoad revision | idle/loaded/active pass, expected exit 0 | r1-cancel-full.log |
| Intermediate R1/R2 extraction | 60/60 | r1-r2-candidate-tests.log |
| Final full-source extraction + Gst ABI | 101/101 | r1-r3-candidate-tests.log |
| Exact release source profiles | 8/8, repeat rejection and reverse hashes | r1-r3-profiles.log |
| Real software GStreamer HLS/VOD/nonseekable controls | all pass; live window moves and reaches EOS | r1-r3-native.log |
| Real playbin seek correlation | audio/video SEGMENT and BUFFER match seek; pipeline ASYNC_DONE differs | r3-native-segment-buffer.log |
| DOM fixture/server | self-test pass, no browser execution | r1-r3-browser-fixture.log |

The extraction applies the patch at zero fuzz to the full release files, then
compiles production query/fence/owner methods, full seekToTarget, prepareSeek,
finishSeek and didPreroll, the actual pending updateStates branch and dispatch
clamp. It uses real Gst query/state/bus/pad/event/buffer APIs; WebKit player,
promise, timer and actual doSeek dispatch are deterministic adapters.
The native probe uses real playbin and real event sending; it is not the full
WebKit translation unit or DOM. No synthetic evidence is labeled native DOM.

## Reproduce

Use the immutable local image IDs documented in README.md; no pull. Verify
the archive SHA-256 f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56.
Selectively extract the release MediaPlayerPrivateGStreamer.cpp/.h into
STOCK_MEDIA_FILES. Mount that directory read-only at /stock and the candidate
tree read-only at /repo. Execute inside the pinned live image with network
none, read-only root, bounded tmpfs, no device mounts:

    python3 /repo/docs/qualification/wpe-live-seeking/test-candidate.py \
      /repo/patches/wpewebkit-2.54.2/0002-gstreamer-live-seekable-range.patch /stock
    python3 /repo/docs/qualification/wpe-live-seeking/test-cancel-full.py \
      /repo/patches/wpewebkit-2.54.2/0002-gstreamer-live-seekable-range.patch 0
    python3 /repo/docs/qualification/wpe-live-seeking/run-native.py
    NURA_PROBE_SEEK_CORRELATION=1 python3 /repo/docs/qualification/wpe-live-seeking/run-native.py
    python3 /repo/docs/qualification/wpe-live-seeking/run-browser.py --self-test

The original independent negative remains in the canonical review directory;
rerun it against the exported parent tree, not this revision. Replay the
eight exact source profiles as in README.md using the verifier image.
The native correlation probe must find both matching sink buffers and
moving HLS intervals; missing observations are failures, not skips.

## Independent review and remaining gates

Review the exact revision locally against the parent. In particular validate
full doSeek integration, sink availability, late native callbacks, deferred
rate changes, and live-to-finite transitions. Uncorrelated ASYNC_DONE cannot
settle a newer live-owned promise in the tested source paths; behavior of
late native messages after a live-to-stock-finite transition is not established
by the extraction and requires exact native WebKit comparison. Stock finite
completion logic has not been redesigned. Exact stock/disabled/patched
browser execution, real DOM seek settlement, DASH, MSE, MediaStream, native
GPU/ARM/target and full translation-unit compilation remain unverified.
The coordinator alone may compose/push a disabled source candidate after
independent review and the other gates. No enablement is implied.
