# Independent WPE final source/live review — 2026-12-02

OCP: NURALOUMI-NURALOUMI-WPE-FINAL-SOURCE-LIVE-REVIEW-20261202-20261202-6742D0
Dispatch: 39464e522cb240968c8e5f62a932ac10

## Disposition: REQUEST_CHANGES (live candidate)

- Graphics commit ec825873dfe05860c265ad815446553a4b827d97 (parent 8ea2a31e363b9a1dc174a4cec609b734f9fc7be9): positive independent source/replay evidence; no new demonstrated graphics regression. This is not a typed governance approval. Packet 6113f2ea-6276-40f3-9e13-f7e5c7defd69 must be corrected and admitted by its governance owner before review submission. Do not treat this note as admission.
- Live commit 0e46a862e93f8be93f5fa3e8ec0b9727828fdd9a: exact direct child of graphics commit; patch SHA256 8be92cce44305db80be29897cb1e570e474186aef4577412538defddb6364e93. Do not accept the candidate yet, even as disabled-only source candidate. No enablement or implementation edits authorized in this lane.
- Build profile CI_WPE_LIVE_PATCH=0 and runtime WEBKIT_GST_LIVE_SEEKABLE_RANGE off remain mandatory. No native WebKit/browser, GPU, ARMv7 or target qualification. No full build, device access, CI trigger, push or join-worktree mutation.

## Executed independent tests

Exported pinned Git trees into unique temporary scratch, verified exact release archive SHA256 f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56. Graphics replay reconstructed independent proposal source hashes, exactly twelve nonoverlapping files and one explicit TLS guard integration delta. All C++ compilation inside local Docker; no network, physical devices, host compilation or image pull. Python source processing on host for graphics replay only.

| Gate | Result |
|---|---|
| Graphics producer | 24 tests pass; 24 pristine/post-apply drift controls reject without writes; idempotence |
| Graphics factory | 216/216; sibling removal 82/216, expected failure |
| DRM | 93/93; sibling removal 49/93, expected-negative mode |
| Pbuffer | 15/15; sibling removal 13/15, expected failure |
| Transport | 27/27 across four profiles |
| Startup TLS integration guard | 5/5; removal 3/5 (stale-native and logical ANGLE fail), expected failure |
| Graphics source profile matrix | 8/8; exact changed paths and repeat rejection |
| Live candidate source matrix | 8/8; exact changed paths, repeat rejection and reverse hashes |
| Live extracted candidate/real native Gst ABI | 56/56; query/refcount/signal/weak/expiry tests |
| Real GStreamer software HLS | 12 live answers; EOS; zero errors |
| Finite VOD | 6 finite answers; zero errors |
| Unbounded live | 6 unavailable answers; zero errors |
| NEW independent cancellation negative | FAIL: actual generated cancelLoad body disables loaded no-op; active cancellation passes |

Logs are siblings of this README. Images (local immutable IDs): graphics sha256:59ad1c5ce0d00512810a28a7c0811c29378603ef7ef897b028c13de7762f126d; profile verifier sha256:c670709ee6324d142db84daf64290b2ed72ea4b6479bd6d087cf34a43071c88c; live ABI/native sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c.

## Graphics findings

Reconstructed exact source hashes for factory e3ca9f5fc4eb3a2a1a2b73ff477f86321e32fc7a, DRM ddbda818402920275bdfb1d8ef636bb616b71801, pbuffer ceb7be48b4de469416ea9e513ccffb79490ab404, and reviewed producer edits, including actual lifetime code. Startup rejects native EGL binding OR any wrapper TLS binding using currentContext(), rather than the newly native-validated current(). Destructor only unbinds its own EGL display/context. Scoped restoration retains exact read/draw surfaces and recognizes logical ANGLE. DRM error classification distinguishes missing/unsupported from permission denial and ambiguous failures; same-device primary fallback only for eligible failure classes. Atomicity here is guard-before-write, not filesystem crash atomicity. Replay preserves existing fallback, transport and stencil policies within source/mock coverage; it does not prove native EGL/DRM behavior. Full independent native translation-unit compilation was intentionally not attempted. The replay's exact source hashes are stronger than merely reading patch summaries, but not proof that every runtime path is safe.

## Live findings

Positive: actual patch includes std::atomic/memory/algorithm/string and WTF MonotonicTime. Real GStreamer headers confirm gst_element_call_async callback and destroy-notify signature; release headers confirm Range start/end, ThreadSafeWeakPtr deduction, GUniqueOutPtr usage and AutoRejectProducer seek promise type. Each RequestData retains GstElement and shared fence; weak player is promoted only in main dispatch. Physical admission two per player/eight globally, retained until destroy notify; no claim that hung native call is interruptible. Generation/serial/URI/media revisions, age and exact current-uri checks reject stale completions before publish; metadata eligibility gates initial preroll. Finite, unavailable and live interval are separate typed responses; MSE/MediaStream and runtime-off short circuit the new query mode. Real native GstQuery and local HLS evidence is not native WebKit behavior.

### R1 — loaded cancelLoad no-op revokes admission (confirmed independent negative)

In generated MediaPlayerPrivateGStreamer.cpp, cancelLoad sets m_liveSeekableQueryAllowed=false and invalidateLiveSeekableRange(true) **before** the stock early return for network state below Loading or equal to Loaded. A loaded pipeline stays in its current state, no transition is made, and this call unnecessarily disables future refreshes until another successful changePipelineState. Existing 56-case extraction does not execute this full method. Independent test applies the exact patch at zero fuzz, extracts full generated cancelLoad and compiles it in Docker with small state adapters. Observed: loaded no-op preserved: 0 allowed=0 invalidations=1 transitions=0; active cancellation invalidates: 1. Expected negative exit 1. Preserve stock early-return semantics; on actual cancellation invalidate before a state transition. Add loaded/idle/active cases and resumed admission test.

### R2 — unsynchronized raw GStreamer state read (source-level defect)

liveSeekableQueryEligible uses GST_STATE(m_pipeline.get()) on main. Actual installed GStreamer gstelement.h defines GST_STATE(elem) as GST_ELEMENT_CAST(elem)->current_state; _GstElement lists this field under 'with LOCK', not an atomic. Async streaming state changes can race this added raw read. Replace with existing main-thread state snapshot or a correctly synchronized, nonblocking admission observation; avoid introducing a blocking main-thread query. Add transition race/metadata-ready tests; check actual GStreamer synchronization contract. No TSAN/full native WebKit claim.

### R3 — promise settlement not integrated into generation invalidation (source-level lifecycle gap)

The new patch turns stock live no-op seeks into genuine pending seeks, but load resets m_isSeeking/m_isSeekPending without clearing/rejecting m_seekPromise. loadingFailed and direct bus-error branches invalidate range without explicit promise settlement. cancel/READY similarly do not tie promise ownership to generation. Pending dispatch failure only rejects when liveSeekableMode && sawLive; a new-load fence can clear sawLive before failure. Existing stock behavior is inherited in part, but a newly admitted live seek adds paths that need explicit settlement. Exact generated-source audit confirms load clears flags and lacks m_seekPromise, and loadingFailed lacks it. This is not a reproduced native DOM hang. Require explicit cancellation/error settlement of the live-owned promise and correlate pending seek with generation; exercise reload, redirect, error, EOS, cancel, expiry, overlap and late ASYNC_DONE. Native stock/patched browser comparison remains required before enabling. Also check prepareSeek's existing NO_PREROLL rejection and updateStates SUCCESS-only pending dispatch for actual opt-in live pipelines, and min/max range snapshot consistency. These are native integration questions, not separate proven regressions.

## Reproduction

Re-run pinned checkout export and existing graphics/live scripts as described in each candidate README. Mount exact original release MediaPlayerPrivateGStreamer.cpp/.h as /stock:ro (selective extract only), exact 0e46a862 Git tree as /repo:ro, and independent-negative.py as /negative.py:ro in live image above. Execute:

    docker run --pull never --rm --network none --read-only --cap-drop ALL --security-opt no-new-privileges --pids-limit 128 --memory 1g --tmpfs /tmp:rw,exec,size=128m -v "$LIVE_TREE:/repo:ro" -v "$STOCK_MEDIA_FILES:/stock:ro" -v "$REVIEW/independent-negative.py:/negative.py:ro" --entrypoint python3 sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c /negative.py

Test exits zero when it successfully reproduces the current negative; repair should invert the asserted cancellation result and extend the fixture. The generated source findings are independent from candidate extraction. No implementation repair attempted; verifier and governance remain separate scopes. Downstream owner receives REQUEST_CHANGES, not a verified approval receipt.
