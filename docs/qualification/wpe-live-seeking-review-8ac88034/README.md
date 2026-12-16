# Independent review of exact WPE live-seeking R1–R3 revision

Task NURALOUMI-FU-INDEPENDENT-REVIEW-OF-WPE-LIVE-S-8AC88034
Dispatch 0c4fed612aba4457acfa57127b0a936c
Date 2026-12-02

**REQUEST_CHANGES — do not admit this exact live candidate to the combined
source join.** This is an independent source review, not a workflow packet
verdict or native WebKit/browser qualification. Operator owns subsequent
admission. Graphics and verifier lanes untouched. CI_WPE_LIVE_PATCH=0 and
runtime WEBKIT_GST_LIVE_SEEKABLE_RANGE default off remain mandatory.

## Provenance

Reviewed 4e0ce3078f3dfe06339c6f8ca779ff47f5b5a86d
on ocp/wpe-live-seeking-r1-r3-0a4577, direct parent
0e46a862e93f8be93f5fa3e8ec0b9727828fdd9a, graphics base
ec825873dfe05860c265ad815446553a4b827d97 (verified ancestor).
Patch SHA256 687bfee379725d78ada6744840ac41d5623b9e23dc8f1439cb09bc64cd03cd35.
Archive SHA256 f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56.
Local immutable native image sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c;
profile image sha256:c670709ee6324d142db84daf64290b2ed72ea4b6479bd6d087cf34a43071c88c.
Exact git archive export; two release files selectively extracted, zero-fuzz
patch application. All compilation in pinned isolated Docker, no pulls,
network access outside loopback, physical devices, host GPU, remote CI,
push, or full WebKit build. No changes to candidate worktree.

## Independently executed evidence

| Check | Result | Receipt |
| --- | --- | --- |
| Original independent parent negative | expected inner exit 1, outer exit 0 | original-review-negative.log |
| Expanded parent full cancelLoad test | expected inner exit 1 | parent-cancel-negative.log |
| Revised full cancelLoad idle/loaded/active and R2 eligibility source check | PASS | cancel.log |
| Production extraction + Gst ABI | 101/101 PASS | candidate.log |
| Release archive source profiles | 8/8 PASS, repeat rejection and reverse hashes | profiles.log |
| Native real playbin HLS/VOD/nonseekable, no seek-correlation flag | PASS, live 12 windows and EOS, finite 6, unavailable 6, no errors | native-no-correlation.log |
| Native real playbin seek correlation | PASS, both sink segments/buffers match, ASYNC_DONE distinct | correlation.log |
| Browser fixture/server | self-test PASS only; no browser executed | fixture.log |
| New independent stale completion + sink controls | 110/112; two failing assertions, exit 1 | independent-adversarial.log |
| New independent deferred rate failure path | 101/102; one failing assertion, exit 1 | independent-rate.log |

First native invocation accidentally passed NURA_PROBE_SEEK_CORRELATION=0;
the scripts interpret presence as enabled. The unflagged native rerun above
corrects this; no baseline conclusion relies on that first invocation.
An initial adversarial Docker mount of a mode-0700 scratch root was denied;
the file-only read-only mount reran successfully to the expected test failure.
git diff --check reports context lines of the unified patch containing a
single required context-prefix space; do not strip patch context blindly.
All reported assertion failures are observed; no skip counts as pass.

## Findings (generated release .cpp line numbers)

R1 closed at source/extraction tier. Full cancelLoad stock early return
precedes invalidation; active cancellation fences before READY. The original
reviewer negative was independently reproduced against the parent.

R2 closed at source/extraction tier. liveSeekableQueryEligible at 1287 uses
main snapshot m_currentState and atomic pipelineBelowPaused, not GST_STATE.
The real bus/metadata resumption controls pass. Not a TSAN or full WebKit
threading result.

### R3a — high: live-to-finite owner handoff still permits stale completion

seekToTarget (742 onward) rejects existing live owner, then creates a stock
promise when typed range is finite. rejectLiveOwnedSeek (1180 onward)
clears owner and flags. handleMessage ASYNC_DONE (2751) calls didPreroll
without event identity, and didPreroll (3425) only suppresses completion
while a live owner exists. The SUCCESS tail of updateStates (3644 onward)
likewise calls finishSeek when a nonpending stock seek exists. Neither
distinguishes an event from the retired live seek.

Independent test runs full extracted seekToTarget/prepareSeek, actual typed
query refresh and pending updateStates tail with deterministic adapters.
Start live seek A, publish finite duration=90, create finite seek B to 30,
then inject a delayed A completion. The retired correlated probe is harmless.
Both injected ASYNC_DONE and SUCCESS state update resolve B prematurely
(resolves=1 rejects=0 seeking=0). This is a falsifying source/adapter
schedule, not observed native DOM timing. Native real playbin separately
shows ASYNC_DONE does not carry the seek event sequence (matched=0 for HLS
and VOD), so do not simply compare those seqnums.

Required: establish completion ownership across live-to-stock-finite
handoff (including retired live operations and rate/loop flushes); use a
correlated or otherwise demonstrably serialized completion boundary.
Preserve stock behavior for runtime-off and ordinary finite media. Add
negative schedules for cancelled AND successfully completed live seek
followed by finite seek, old ASYNC_DONE and state update, then prove correct
new completion and no duplicate settlement. Do not blanket-suppress all
ASYNC_DONE; legitimate finite seek must settle.

### R3b — medium/high: deferred rate change lacks failure retirement

updatePlaybackRate (877 onward) returns while m_liveOwnedSeek. Successful
didObserveLiveSeekBuffer clears owner, finishes seek, then calls
updatePlaybackRate when m_isChangingRate. rejectLiveOwnedSeek does not
settle or reevaluate the rate flag. updateStates only calls updatePlaybackRate
on SUCCESS; NO_PREROLL with no owner does not enter the tail. Independent
test injects m_isChangingRate=true while owner active, rejects the owner,
then invokes actual extracted NO_PREROLL state tail. Observed changing=1,
seekRejects=1. The expected no-unresolved-flag check fails. This is a
reachable-state conditional source result, not a demonstrated native rate
hang: setRate still rejects known stock-live rates and may not enter this
path for every stream; typed-live classification can differ. The harness
adapts rate application. Define whether a pending rate is cancelled with
notification or reapplied at a safe boundary on timeout/overlap/terminal
failure. Exercise typed live with stock live flag false, reverse, zero,
rate change while owner pending, rejection and NO_PREROLL, plus finite
successor. Check that no new unowned flush invalidates a newer operation.

### Actual doSeek and sink review

The actual generated doSeek wrapper retains the original virtual signature;
prepareSeek and pending tail explicitly call doSeekInternal with owner
serial. doSeekInternal (615–739) checks ownership at entry, refreshes/clamps
target (reverse uses lower endpoint), forces FLUSH rather than SEGMENT,
installs per-active-sink probes before one send_event and returns directly,
not through stock seamless second event. Native Gst playbin HLS and VOD
independently show matching audio/video SEGMENT+BUFFER and unmatched
pipeline ASYNC_DONE; not proof of actual WebKit sink topology or doSeek
translation unit compilation. Existing harness executes only the actual
dispatch clamp, mocks the full doSeek and deterministic WebKit promises.
The additional independent native-pad test proves missing required video
sink fails closed and owner rejection removes already installed audio probe;
a later audio buffer cannot resolve it. Real WebKit hole-punch/quirk sink
replacement and track selection, sink availability at dispatch, audio-only
and video-only, paused live/no-preroll buffers and rate/loop competing seeks
remain integration risks. In particular play() can initiate an unowned
asynchronous seamless segment seek and updateStates can issue an unowned
resume seek; review arbitration before claiming all seek producers fenced.
No native reachability claim for those paths.

R3 positives: serial/URI/terminal ownership and age, expiry rearm, new-live
overlap, late correlated callbacks, cancellation/READY, error/EOS/suspend
fences, actual extracted prepareSeek NO_PREROLL and pending failure
retirement, snapshot range, partial probe cleanup. Source checks and
adapter tests do not establish native DOM settlement, redirect/reload
behavior, stock-disabled equivalence, DASH, MSE/MediaStream integration,
ARMv7, GPU, target or native compilation. No changes to implementation.

## Reproduction

Export reviewed commit into REPO and verified release media files into STOCK
as in the revision README. Mount both read-only at /repo and /stock.
For each independent script mount that file read-only at /review.py and run:

    docker run --pull never --rm --network none --read-only --cap-drop ALL \
      --security-opt no-new-privileges --pids-limit 128 --memory 1g \
      --tmpfs /tmp:rw,exec,size=128m -e HOME=/tmp -e GST_REGISTRY=/tmp/gst-registry.bin \
      -e CI_WPE_LIVE_PATCH=0 -e WEBKIT_GST_LIVE_SEEKABLE_RANGE=0 \
      -v "$REPO:/repo:ro" -v "$STOCK:/stock:ro" -v "$REVIEW_SCRIPT:/review.py:ro" \
      --entrypoint python3 sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c \
      /review.py /repo/patches/wpewebkit-2.54.2/0002-gstreamer-live-seekable-range.patch /stock

Both scripts extend exact committed test-candidate.py with independent
schedules and keep its existing assertions. Exit 1 is current falsifier;
repair must make assertions pass, not change expectations to accept stale
completion. Separate native browser comparisons remain required.
