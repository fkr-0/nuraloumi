# Downstream WPE live seeking review candidate

## R1–R3 revision (2026-12-02)

The source-only continuation of the historical candidate below is documented
in [R1-R3-REVISION.md](R1-R3-REVISION.md). Its patch is the current 0002.
The older identity, measurements and reproduction record remain below as
historical evidence, not the current patch identity. Do not enable or publish.

## Identity and disposition (2026-12-02)

- OCP: NURALOUMI-NURALOUMI-LIVE-SEEKING-REPAIR-20261202-20261202-D08064
- Dispatch: 4a6851d379644c7a8d7f0f3e258bc254
- Exact graphics source base: ec825873dfe05860c265ad815446553a4b827d97
- WPE WebKit 2.54.2 archive SHA-256:
  f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56
- Historical patch reference: 7640e0a9db633fc1f0aed4c6787cfe29550b7fc7
  (same patch bytes on the graphics base; SHA-256
  70d0246bbc648d7fe36da3c2ab22e141ae13ab6714b63a43594a95fb56fe298f).
- Candidate patch SHA-256:
  8be92cce44305db80be29897cb1e570e474186aef4577412538defddb6364e93
- G6 experimental harness provenance:
  e16dbd69f8f9b9e45967c45174e110782a6e0552.
- Status: **review candidate, not native WebKit qualified.** Neither enable
  the build profile nor set the runtime switch in production. No merge,
  push, upstream submission or CI trigger.

Scope is only patch 0002 and this qualification directory. The generator
takes two exact release source files and produces the review patch using
unique anchors. It does not replace the shared source producer or verifier.
The 0002 patch touches only the MediaPlayerPrivateGStreamer header and
implementation. It does not change application code or the graphics join.

## Why preserve an opt-in implementation?

The original release source (not a stock browser execution) has these
branches: maxTimeSeekable returns positive infinity when m_isLiveStream
is true; seekToTarget completes a live seek at the current position rather
than sending a seek to the demuxer. The old downstream patch tries to
expose a native sliding window but the G6 extraction reproduces the stale
window/callback defect: 16/28 pass. The experimental G6 guard passes
28/28, but is not the replacement: it lacks real lifecycle integration
and retains a main-thread duration query.

The actual GStreamer experiment provides a reason to retain a narrowly
opt-in review candidate rather than retire the patch without testing:
TIME seeking responses on local HLS had valid finite ordered endpoints
while TIME duration was -1. This establishes backend capability, not a
generic WebKit bug. Whether the stock browser already exposes a usable
DVR window through another path is still a native comparison gate.
If it does, prefer retiring the downstream patch.

## Candidate state and safety decisions

- Query TIME duration then TIME seeking on the async worker; classify finite,
  valid live window, or unavailable, including format, signed bounds and
  ordering validation. Never obtain a new synchronous duration answer in the
  callback or window getter. Pre-existing normal duration queries remain.
- Every request carries a load generation, monotonically increasing request
  serial, URI/media revisions and start time. A stale completion is rejected
  before clearing pending, replacing cache or notifying. Actual GObject
  current-uri is checked before and after the query, off main.
- Main load, URI assignment, cancel/READY, teardown, direct errors, EOS and
  suspension invalidate. The sync bus and current-uri notification advance
  independent atomic fences before queued main-thread callbacks arrive.
  Metadata readiness prevents admitting requests during initial preroll.
  A duration event revokes the previous window and allows a new typed answer.
- GstElement is explicitly retained in each request; player reference is weak.
  Logical expiry is two seconds from request start, minimum refresh cadence
  one second. Retired requests may still execute. Admission limits two
  physical calls per player and eight globally (including destroyed players).
  A hung call is not forcibly interrupted; it keeps its physical slot until
  destroy notify. Retries are demand/position driven, never unbounded.
- A failed or expired live window is not a seekable infinity. Confirmed live
  duration may remain infinity while seekability is unavailable; a finite
  answer following confirmed live updates cached duration and notifies.
  Preserve normal stock duration handling for finite and EOS paths.
- Clamp against the available window before target submission and again at
  dispatch. Reverse seek uses its lower endpoint, rejects a zero-length
  reverse interval, and invalid live targets fail closed. Pending dispatch
  failure settles the backend promise instead of leaving it pending.
  Actual WebKit/DOM event settlement and playback at moving boundaries remain
  browser gates, not established by the extraction harness.
- Runtime gate remains WEBKIT_GST_LIVE_SEEKABLE_RANGE=1 only; compile profile
  CI_WPE_LIVE_PATCH defaults to 0 as before. No deployment defaults changed.
  Ordinary VOD, MSE and MediaStream must pass the native comparison before
  approval. For opt-in ordinary media with no cached finite duration yet,
  the candidate can temporarily expose an empty seekable range until an
  asynchronous finite answer arrives; validate that timing against stock.

The candidate is deliberately conservative, not a claim that the actual
2.54.2 WebKit translation unit has compiled. In particular, review actual
preroll/redirect ordering for same-URI reload, sync-message ordering and
possible repeated duration events, and verify min/max DOM range snapshot
consistency and seek promise completion after the final dispatch. A query
window can move after the last validation but before a native seek executes;
actual rejection/settlement is a native integration gate.

## Executed evidence

| Tier | Result | Evidence |
| --- | --- | --- |
| Historical extracted methods | 16/28; G6 experimental guard 28/28 | historical.log |
| Candidate extracted methods + native GstQuery/GObject/GstBus ABI | 56/56 | candidate-tests.log |
| Native GStreamer 1.26.2 HLS | 12 live-window answers; [0,3], [2,5], [4,7] seconds; duration -1; EOS | native.log |
| Native finite VOD | 6 finite answers, duration 12 s | native.log |
| Native unbounded live source | 6 unavailable answers; stop -1 despite seekable=true | native.log |
| Generated release source | exact archive, 32 selected members; all 8 profiles apply, repeat rejected, exact reverse hashes | candidate-profiles.log |
| DOM fixture/server | self-test PASS | browser-fixture.log |
| Exact stock/disabled/patched WPE browser | NOT RUN | no verified exact software browser artifact available |
| Native DASH, MSE, MediaStream, DOM seek settlement | NOT RUN | browser/stream-specific gates |

The extraction test uses actual native GStreamer query objects, a real
GObject element/property, GStreamer bus signal callbacks, reference counts
and worker threads, but deterministic mock WebKit and mock async scheduling.
It tests adverse ordering, identity, expiry, retry, weak teardown, malformed
query responses and actual native signal fences; it is not the full WebKit
backend. The separate native GStreamer probe uses real gst_element_call_async
and a real HLS pipeline, software sinks and local HTTP. The live fixture
terminates with EOS; no intermediate finite duration was observed before EOS.
Live-to-finite without EOS is an extracted-state test only. The unbounded live
control is not a proof of every nonseekable stream type.

## Reproduction (inside Docker only)

Existing local verifier image:
nuraloumi-wpe-verifier-revision:20261202
sha256:c670709ee6324d142db84daf64290b2ed72ea4b6479bd6d087cf34a43071c88c.

The native image was built from the above local tag using Dockerfile with
pinned direct Debian package versions and the complete resolved dpkg manifest
(native-packages.tsv). Image:
nuraloumi-live-seeking-test:20261202
sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c.
Verify these IDs before reuse. No host dependency install, cache prune or
physical device/GPU. The image is local, not published.

From the isolated repository root:

    D=docs/qualification/wpe-live-seeking
    P=patches/wpewebkit-2.54.2/0002-gstreamer-live-seekable-range.patch
    docker build --pull=false -t nuraloumi-live-seeking-test:20261202 "$D"

    docker run --rm --network none --read-only --cap-drop ALL \
      --security-opt no-new-privileges --pids-limit 128 --memory 1g \
      --tmpfs /tmp:rw,exec,size=128m -e HOME=/tmp -e GST_REGISTRY=/tmp/gst-registry.bin \
      -v "$PWD:/repo:ro" -v "$STOCK_MEDIA_FILES:/stock:ro" \
      --entrypoint python3 nuraloumi-live-seeking-test:20261202 \
      "/repo/$D/test-candidate.py" "/repo/$P" /stock

    docker run --rm --network none --read-only --cap-drop ALL \
      --security-opt no-new-privileges --pids-limit 128 --memory 1g \
      --tmpfs /tmp:rw,exec,size=128m -e HOME=/tmp -e GST_REGISTRY=/tmp/gst-registry.bin \
      -v "$PWD:/repo:ro" --entrypoint python3 nuraloumi-live-seeking-test:20261202 \
      "/repo/$D/run-native.py"

    ARCHIVE=/absolute/path/to/wpewebkit-2.54.2.tar.xz
    docker run --rm --network none --read-only --tmpfs /tmp:rw,exec,size=128m \
      -v "$PWD:/repo:ro" -v "$ARCHIVE:/archive.tar.xz:ro" \
      --entrypoint python3 nuraloumi-wpe-verifier-revision:20261202 \
      "/repo/$D/replay-profiles.py" /archive.tar.xz

To reproduce the historical failure, export historical 0002 at the above
Git reference to bounded scratch and pass it to historical-lifecycle.py
inside the verifier container; both old and experimental results are printed.
To regenerate the candidate, extract the two exact media source members
from the verified archive, and invoke generate-candidate.py with the
directory containing the two files inside Docker; compare its output hash
with the committed patch. Do not copy release source files into Git.

## Native browser acceptance (coordinator gate)

No exact stock/patched software WPE browser was available for this lane.
The existing ARMv7 media runtime has WPEWebDriver and libWPEWebKit but no
verified stock/patched pair or ready software browser launcher; Debian WPE
2.48.3 is not the required 2.54.2 baseline. No full local WebKit rebuild.

The browser fixture and runner are checked in. They create local 1-second
HLS segments, a controllable sliding manifest ending in ENDLIST, a finite
HLS VOD and fragmented MP4 for MSE. The self-test verifies the fixture,
HTTP server, segment count and three stages including redirect; it does not
execute JavaScript in a browser.

When the separately produced software WebKit runtime is available, run
run-browser.py **inside its isolated container**, with Python and FFmpeg
available and a software-only foreground browser launcher. Use the same
software display/launcher and same GStreamer ABI for all three cases.
Example command pattern inside that container (launcher supplied by runtime):

    python3 /repo/docs/qualification/wpe-live-seeking/run-browser.py \
      --mode stock -- /path/to/software-wpe-launcher '{url}'

Repeat with --mode disabled on the patched build (runtime switch 0), then
--mode candidate on that same patched build (switch 1). Runner binds only
127.0.0.1, sets LIBGL_ALWAYS_SOFTWARE=1 and records JSON DOM evidence.
Use --network none, no /dev/dri, no host/target sockets, bounded tmpfs and
deadline. The launcher must manage its software compositor if needed.
The runner cannot attest that the provided launcher actually belongs to the
claimed exact build; record artifact SHA, build profile, library identity
and launcher/environment separately.

Accept only after:
1. Exact stock and patched-disabled controls agree in VOD/MSE/MediaStream,
   including normal seek event settlement and no artificial live window.
2. Actual opt-in live HLS window finite, moving and correctly clamped at
   both boundaries, stale targets settled, invalid targets rejected,
   reverse seek settled or capability rejection explicitly justified.
3. Same-element reload, redirect, cancel/reset, teardown, EOS/finite
   transition, async failure and expiry cannot publish prior-generation
   state or leave a pending seek. Review backend instrumentation as needed.
4. Repeat for deterministic local DASH if the exact runtime supports it;
   do not infer DASH behavior from HLS. Explicitly record unsupported
   cases and provide corresponding native integration coverage before
   enabling any supported profile.

DOM runner exercises the visible HTMLMediaElement behaviors; extracted
harness exercises exact request identity and adversarial scheduling.
Neither alone substitutes for full native acceptance. Compare actual stock
DVR behavior first; retire 0002 instead if stock suffices. No generic upstream
defect is established by this downstream lifecycle regression.

## Join instructions

Coordinator: review the isolated local commit containing this directory and
0002 against ec825873dfe05860c265ad815446553a4b827d97. No dependent graphics
code changed. Keep CI_WPE_LIVE_PATCH=0 and WEBKIT_GST_LIVE_SEEKABLE_RANGE off.
Cherry-pick only after independent source review, then verify the exact
generated-source profile matrix again on the current combined base. Treat
any reviewed source join as disabled candidate only, not a release or
qualification. Native stock/patched tests are a separate blocking gate for
enablement. Do not request a full local WebKit build just for this lane.
