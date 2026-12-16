# B3 — bounded opt-in WPE lite-player DOM-work candidate (2026-12-16)

Task SL101-UNIFIED-20261216-B3 attempt 1. **Partial: candidate and focused
offline work-count regression pass; ordinary playback CPU/FPS improvement
unmeasured.** Not a release or physical qualification.

## Inputs and selection

Base b45752b0345ed11f6960bf04879f898f16d57004 includes the exact lite integration
344ff782ef275f30b2666c224ba1bf5afb74748d as an ancestor (merge-base equals
344ff782). Their unmodified lite-player.h hashes are identical:
edf4f7e0eb02a7877c2a0562b71d8b846c31c12a70e3cca3f218b0979fe67cc5.
B1 completed offline attribution at sl101_linux
8cbf848c8fa4877a05cb432cc06d1d67148d36d8; rehashed retained archive
86c81d91471515d6d9d947ae905523ec1bfcbaeedeade33550bb7641e5df4f7a.

B1's representative reference-only policy has 17 eligible pictures/s, not
20/25. Its private/public observations (77.65% versus 137.34% of one core)
are not matched content/transport and cannot attribute the 59.69-point
difference to browser layout. The single sequential fakesink trace pair
243.634395 versus 281.289545 ms has identical 137 PTS timestamps; it is not
a physical observer-cost measurement. Paired scene/ROI evidence does not
establish distinct visible rate.

Reviewed prior matched decoder checkpoint SL101-LINUX-01-TARGET25-20261207-5D8FE7
(839e9963963bb567fb7be54abe7a717940afb0fc, graph-level matched CPU saving
14.63–18.49%, exact kept-plane/PTS oracle), SL101-LINUX-DECODER-20261209-1386D1
(thread/allocation discriminator, no additional source change justified), and
5b972b7ef479086a98b29ad780622f75a0116055 (519 to 47 drops with deblocking
skipped, unmatched live intervals and no current matched quality).
The latter is not authority to disable loop filtering. Keep quality, decoder
policy, auto/headroom512 and all fallback defaults unchanged. Do not copy
decoder changes into the app. Existing historical NuraLoumi main-thread
checkpoint NURALOUMI-PERF-B2-MAINTHREAD-LAYOUT-20261202 falsifies general
equal-write elision on arbitrary page-owned attributes; mutation observability
matters. This candidate changes only a button created by the opt-in lite script.

## Candidate

In lite-player.h's update(), compare the live aria-label and textContent before
writing. Redundant play/pause/error notifications and duplicate promise/state
updates need not rewrite the owned control. Read live values (rather than
cache last written values) so a changed label or text is repaired.
Intentional reduction of observable no-op mutations is limited to the owned
control; this is not a general WebCore DOM semantics patch. No playback state
machine, event subscription, source/codec selection, observer lifetime,
CSS, activation/CI/lifecycle, browser chrome, HLS, engine security or default
quality changed. Benefit may be small: these media events are not per-frame,
and equality checks themselves cost work. There is no measured net CPU saving.

## Verification

Docker only, local image
sha256:c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2
(nuraloumi-merge-host:b4dfd41a). No pull, no network, read-only source.
Native x86-64 glibc WPE 2.54.2; no SL101 producer artifacts used for build.

The standalone test_lite_player_dom_work.py executes the exact C-embedded
JavaScript with the SDK's real JavaScriptCore GObject API. It uses a deliberately
small DOM/media/URL double, the same retained reduced Tagesschau fixture and
same event sequence, no WebView, site scripts or external media. Counts are
setter calls, not real DOM mutation records or CPU time. The baseline header
was extracted by git show from exact 344ff782. Baseline negative exits 1;
candidate plus baseline comparison exits 0.

| Phase | Baseline label/text writes | Candidate label/text writes |
|---|---:|---:|
| Initial | 1/1 | 1/1 |
| 64 idle pause events | 64/64 | 0/0 |
| Start | 1/1 | 1/1 |
| 64 pending play events | 64/64 | 0/0 |
| Stop | 1/1 | 1/1 |
| 64 stopped pause events | 64/64 | 0/0 |
| Repair changed label/text | 1/1 | 1/1 |
| Retry | 1/1 | 1/1 |
| Error | 1/1 | 1/1 |
| 64 repeated error events | 64/64 | 0/0 |

Ten state snapshots and selected source URL identical, 512 redundant setter
calls removed out of 524 total (12 required writes remain). No claims about
normal event frequency, pixels or decoder throughput. Added real DOM
MutationObserver regression to existing sandbox-required WPE GI fixture suite,
not executed in this SDK: GI is absent and Meson correctly does not register
the optional tests. Do not count these as passing.

Fresh native Meson compile/link PASS. First Meson test invocation: 1/7 PASS,
6 failures because temporary executable paths were on Docker's non-executable
/tmp tmpfs. Repeated clean configure/build with ordinary private writable
test build directory (TMPDIR=/evidence/test-tmp), leaving the read-only root,
network isolation and /tmp restrictions unchanged: 7/7 registered groups PASS.
No full Rust workspace or ARM/no-NEON build claim. Genuine core headless
about:blank smoke with normal enabled WebKit sandbox, unprivileged user,
no network, read-only source: bwrap namespace creation denied and WebProcess
credential connection failed, exit 134. No sandbox override, permission
change or host/device fallback. Consequently the matched actual WPE
local-file/loopback transport and minimal/ordinary page playback experiment
could not run.

Reproduction from a governed worktree, use the same local image and a private
scratch directory, with baseline.h from exact git show above:

    docker run --rm --pull never --network none --read-only \
      -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD:/repo:ro" \
      -v "$SCRATCH:/evidence:ro" -w /repo --entrypoint python3 "$IMAGE" \
      components/nura-browser-engine/tests/test_lite_player_dom_work.py \
      --baseline-header /evidence/baseline.h

    docker run --rm --pull never --network none --read-only \
      --tmpfs /tmp:rw,nosuid,nodev -e TMPDIR=/evidence/test-tmp \
      -e PYTHONDONTWRITEBYTECODE=1 -v "$PWD:/repo:ro" \
      -v "$SCRATCH:/evidence:rw" -w /repo --entrypoint sh "$IMAGE" -c \
      'meson setup /evidence/build-rerun /repo/components/nura-browser-engine && meson compile -C /evidence/build-rerun && meson test -C /evidence/build-rerun --print-errorlogs'

## Handoff / missing acceptance

Retain the small candidate for review; do not promote as a measured CPU/FPS
fix. The next operator-authorized qualification needs a normal sandbox-capable
WPE 2.54.2 environment (with GI for the existing DOM suite), run the actual
DOM fixture cases, and compare same archived media bytes, same clock/audio,
quality, renderer and source policy in ordinary/minimal page and local
transport ABBA pairs. Count actual paint/layout/timer/deadline pressure,
per-thread running CPU, QoS, selected source PTS and independent visible
frame identity, report repeat variance and observer overhead. Preserve
ordinary fallback and default quality. No new physical work or successors
in B3; the owner/operator controls subsequent qualification. No integration
or branch promotion here.
