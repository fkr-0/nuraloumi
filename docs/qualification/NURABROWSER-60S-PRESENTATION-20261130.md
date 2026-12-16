# NuraBrowser 60-second video presentation discriminator (2026-11-30)

## Follow-up: real Tagesschau HLS, 48-kHz audio, and actual Tegra GPU (2026-11-30)

**Status: hardware-GPU visible rendering and 60 seconds of real-site A/V are NOT qualified.** The concrete local AAC/PipeWire output path is functional. A loaded Grate driver and open DRM render nodes are *not* sufficient proof of GPU-presented pixels.

### Direct physical-device evidence

| Bounded private receipt | Rendering / media configuration | Observable result |
| --- | --- | --- |
| `native-MOniKb` | Actual Tagesschau24 site, native HLS, WebCodecs-video crash workaround, C2 metadata probe, Pulse route | Real broadcast frame appeared; media time advanced to 18.88 s, then paused/stalled. Pulse input existed but remained corked. Not a 60-second pass. |
| `native-epjcEF` | Actual site, 210 s, 1.26.3 adaptive-demux library default 1,800 kb/s, C2 on | Library loaded but upstream explicitly overrode its speed: the HLS plugin still switched to 5,640,800 b/s. WebProcess survived; playback stalled; audio corked. Installed release unchanged. |
| `native-mGnfag` | Actual site, 210 s, custom `libgsthls.so` directly capping variant selection at 1,800,000 b/s, C2 on | HLS selected `master360p1200.m3u8` as intended, but media/JS initialization stopped before moving video. Pulse input corked. No crash; software/buffer stall persists despite ABR cap. |
| `native-DKcdLp` | Actual site, 100 s, same plugin cap with C2 probing **off**, no transient remote clients | HLS still selected 360p; Pulse input corked; screenshots retained Tagesschau poster/overlay rather than moving program. Probe instrumentation is **not** the sole cause. |
| `native-MnClbO` | Local 75-s H.264/AAC control, normal Python HTTP server, 95-s guard | Invalid fixture: WebKit requested HTTP ranges and the server replied 200 rather than 206. Result is **not** an audio-device failure. |
| **`native-nEEILK`** | Local 75-s H.264/AAC, fixed HTTP 206 Range server, 95-s guard, CPU software browser path, same-user PipeWire Pulse socket | At 65.43 s: playing, readyState 4, 640×360, 1,448 WebKit `totalVideoFrames`, no media error; Pulse 48-kHz stereo input **uncorked**. Recorded sink monitor had nonzero signal both near start (mean −52.3 dBFS) and after 65 s (−52.1 dBFS). Physical speaker audibility was not independently observed. Separate Sway screenshots at 1.3-s separation were identical, so the totalVideoFrames counter **does not certify continuously changing visible pixels**. |
| **`native-mCCPGA`** | 65-s **real Grate GPU** browser CSS color control, native EGL/GBM/DRM path, no software-renderer override | WebProcess loaded **`libgallium-25.0.7.so`**, `libEGL`, `libGLESv2`, `libdrm_tegra` from Grate paths and opened **three `/dev/dri/renderD128` FDs**. EGL probe independently reported `EGL driver: grate`, `OpenGL ES renderer: Tegra`, ES 2.0 Mesa 25.0.7. Wayland submitted `zwp_linux_buffer_params_v1.create_immed` XRGB8888 (`0x34325258`) DMA-BUFs with linear modifier 0, but Sway screenshot was **all black**. The page loaded without a WebKit load error. **GPU pipeline selected, visible output FAIL.** |
| `native-HfdElg` | 40-s same Grate GPU runtime + `WEBKIT_SKIA_ENABLE_CPU_RENDERING=1` | Still submitted DMA-BUFs rather than `wl_shm` and still produced black CSS. This opt-in CPU painting knob does not resolve the Grate DMA-BUF presentation failure. |

All five listed 95–210-second A/V guard windows and both 40/65-second GPU guard windows completed without changing `/opt/nuraloumi/current`, Sway, or WayVNC (`PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`, `WAYVNC_UNCHANGED=yes`). No test file was installed as a production library or release. All plugin/core overrides were hash-checked mounts inside the owner-authorized private Bubblewrap qualification namespace. Device receipts and screenshots reside under `/home/user/.local/state/nura-sandbox-qualification-20261127/runs/`.

### Current technical distinctions and next gate

1. **GPU selection versus actual presentation:** Sway itself uses Grate Mesa 25.0.7 and DRM render nodes, and the GPU-mode WPE process loads the same Grate family. However the CSS color control is entirely black through XRGB8888 DMA-BUF, so neither hardware-visible browser CSS nor hardware-visible video has passed. The WPE/Wayland DMA-BUF producer-to-compositor import path needs independent pixel/fence/modifier testing. Do not label an EGL context or render-node FD as successful visible GPU rendering.
2. **Actual HLS/ABR versus robust audio:** Native HLS can parse the real manifest and select a 360p variant. The real WebKit media pipeline still stalls and corks its Pulse sink; 60 s of moving *actual-site* video **and** live audio remain unmet. Capping ABR and disabling the C2 probe independently did not resolve it. The two alternate audio tracks visible in HLS diagnostics warrant a stream-selection/clock examination, without assuming that they cause the stall.
3. **Known working audio control:** The controlled 75-s AAC test demonstrates decode/transport to PipeWire with real monitor samples over 65 s. It is **not** proof of loudspeaker audibility or of live HLS audio stability.
4. **Repeatable candidate-only workflow:** `local-state/operator-live-video-20261130/run-private-grate-gpu-control.sh` (Grate GPU A/B), `run-private-av75-diagnostic.sh` (quiet AAC/PipeWire), and `run-realstream-av-diagnostic.sh` (HLS ABR/telemetry A/B). Companion scripts and source patches stay ignored and private. The new C2 browser metadata probe in `components/nura-browser-engine/src/engine/engine.c` is opt-in (`NURABROWSER_HLS_PROBE_C2=1`); it adds no default runtime behavior. Its ARMv7 core diagnostic hash is `59f32e938b737184506cfd610fd70e975c90a82c845ccff41996e5e64ffbb8cc`.

A next candidate must show an independently captured **nonblack, changing GPU-origin image** in Sway for ≥60 s **and** noncorked, nonzero PipeWire monitor samples from the same real HLS session before the real-site A/V acceptance requirement can be closed. Preserve the release and compositor baseline until then.


## Updated result: controlled live HLS fixture PASS (2026-11-30)

**The owner-authorized, private 60-second visible-playback test on the physical SL101 (`.106`) passed for the controlled Tagesschau live-HLS fixture.** It has **not** been promoted or separately qualified on the real Tagesschau website.

- Winning runtime: unchanged GitHub-CI WebKit `46192624297`, the separately rebuilt ARMv7 GStreamer GLES2/EGL library/plugin, `WEBKIT_GST_ENABLE_HLS_SUPPORT=1`, `LIBGL_ALWAYS_SOFTWARE=1`, `GALLIUM_DRIVER=softpipe`, and `WEBKIT_GST_DISABLE_GL_SINK=1`. It is a mixed, private diagnostic root, not a releasable package.
- Evidence run `native-CgpcJD`: 90-second guarded soak, exit 0, 57 HTTP heartbeat samples. Between wall 20s and 125s, `video.currentTime` advanced **104.72 s**. End: **1,375 total frames**, 59 dropped, 17 video-frame callbacks; `stalled=0` throughout and no media error.
- Independent Sway screenshots: the central video rectangle `(x=120..780, y=160..440)` had visible, nonblack content in all eight analyzed images from `wayland-soak-1.png` through `wayland-last.png`, spanning **99 seconds** by device file timestamps. All seven adjacent pairs visibly differed (minimum **180,639 of 184,800 raw RGB pixels changed**). The ROI analyzer returned `ROI_ACTIVITY_OBSERVED_UNATTESTED` (`moving_pairs=7`, `nonblack_samples=8`, `unique_video_roi_hashes=8`, median thresholded nonblack fraction 0.87736). The earlier startup shot was black during buffering. The video pixels, not only the DOM clock or browser chrome, changed.
- Safety: sandbox retained, no unexpected process or thermal/resource guard trip, and the cleanup attested `PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`, `WAYVNC_UNCHANGED=yes`.

### A/B explanation

| Private run | Rendering path | Observed outcome |
| --- | --- | --- |
| `native-JjfJBl` CI media, `native-dgFbCI` older WPE | Grate Gallium25, Wayland DMA-BUF | CSS control entirely black, despite commits and frame callbacks |
| `native-Bhnbjl` older WPE, `native-ChLJlE` CI media | Mesa26 software, Wayland `wl_shm` | Purple/cyan CSS visible; 25-second runs passed |
| `native-mHjElc` CI media | Software with GStreamer GL sink enabled | HLS pixels briefly visible but then image and media clock stalled around wall 40s |
| `native-FhcFKP` and `native-CgpcJD` CI media | Software with GStreamer GL sink disabled | Visible changing live HLS; full 90-second fixture passed |

The Grate DMA-BUF rendering/presentation path remains defective. The WPE protocol accepts the DMA-BUF commits, but this does not establish whether pixels were black at source or sampled as black by Sway. In the passing software path, WPE submits `wl_shm` buffers. The previous software `EGL_NOT_INITIALIZED` negative `native-JggNab` is superseded by a successful **different qualifier** with the rebuilt GLES2 GstGL binding; it is still historically valid as a failed test.

The HTML fixture's `ended=true` telemetry was inconsistent with `paused=false` and advancing time; the pass depends on independent screenshots and time progression, not this field. A real-page click/play 60-second qualification, longer soak and repeatability, dropped-frame/CPU-performance review, and independent sandbox/network/release review remain required. Do **not** change production based on this private fixture result.

Reproduction runner: `local-state/operator-live-video-20261130/run-media-soft-hls-noglsink-90s.sh` with qualifier `qualifier-media-soft-hls-noglsink.sh`; screenshots in `noglsink90-shots/` and telemetry `hls-soft-noglsink-90s-http.log` under the same ignored local-state directory. Device receipt: `/home/user/.local/state/nura-sandbox-qualification-20261127/runs/native-CgpcJD`.

## Real-site WebProcess crash: stack trace and isolated fix (2026-11-30)

**Crash regression on the actual Tagesschau24 page: fixed in an opt-in, private ARMv7 candidate; the 60-second *moving-video* acceptance test is still NOT PASSED.** The installed release and compositor stack are unchanged.

- A fresh on-device GDB reproduction (`native-oPeiNB`) attached to the sandbox-owned WebProcess while activating the real player. The fatal signal was a **SIGSEGV in `gst_caps_set_simple_valist()`** (GStreamer), reached through `gst_caps_set_simple()`, `WebCore::GStreamerInternalVideoDecoder`, `WebCore::GStreamerVideoDecoder::create`, `WebCore::VideoDecoder::create`, and **`WebCore::WebCodecsVideoDecoder::isConfigSupported`** in a `WebCore: Worker` thread. This proves the immediate crash path is the GStreamer-backed *WebCodecs video capability probe*, rather than merely an audio-output error. The deeper reason for the invalid caps/type arguments remains unresolved; the stack alone does not establish an upstream GStreamer defect.
- Small, **opt-in** source change: `components/nura-browser-engine/src/engine/engine.c` honors `NURA_DISABLE_WEB_CODECS_VIDEO=1` for each initial/activated view. It uses WPE 2.54's public `WebKitFeatureList` / `WebKitSettings` API to disable the `WebCodecsVideo` feature, verifies it is disabled, and fails closed if the feature is unavailable. Unset/`0` retains default behavior; HTML video, MSE and HLS were not disabled. A native feature probe confirmed that `WebCodecsVideo` exists and is normally enabled. The change does **not** patch the underlying decoder; sites requiring the WebCodecs video API will lose that API when the workaround is explicitly enabled.
- Host Meson component build succeeded; **7/7 tests passed**. Rebuilt only `nurabrowser-core` for ARMv7 inside the existing Alpine build image. Candidate SHA256: `0aad8c6e1da3c4eb962dd389407b05c495c7d8e5c2d945f89b2324e4589a5e52`. It was staged exclusively in the device's private state at `/home/user/.local/state/nura-browser-core-compat-20261130/nurabrowser-core`; the sandbox binds the SHA-checked candidate over its private core path and passes the opt-in flag. No WebKit or installed release binary was rebuilt or replaced.
- Device regression receipt **`native-ijgbKP`**: real `https://www.tagesschau.de/multimedia/livestreams/index.html` loaded, its poster appeared in Sway, and a focused pointer click activated HLS (`hlsdemux0` messages observed). The guarded **120-second soak completed with exit 0**, `SOAK_SAMPLES=11`, **no WebProcess crash or GObject critical**, and `PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`, `WAYVNC_UNCHANGED=yes`. This is an **on-device crash-stability pass** for the private workaround, not proof of live playback.
- Independent compositor screenshots `wayland-soak-1..11.png`, in `local-state/operator-live-video-20261130/compat-ijgbKP-shots/`, did **not** establish continuously changing video: the central real-page player predominantly remained on the Tagesschau24 poster. E.g. player ROI (300,360)-(755,700) was pixel-identical between soak samples 5 and 6; later small changes do not meet a 60-second moving-pixel criterion. **Actual-page visible 60 seconds remain unmet.** The controlled live-HLS fixture's previous 99-second screenshot pass remains independent and valid.

Reproduce via ignored diagnostic scripts `local-state/operator-live-video-20261130/build-webcodecs-compat-armv7.sh`, `run-realstream-webcodecs-compat.sh` and `qualifier-media-soft-hls-noglsink.sh`; retain the explicit SHA256 approval and test-only sandbox. Raw GDB backtrace: `local-state/operator-live-video-20261130/webprocess-realpage-crash-gdb3.log`; 120-second receipt: `realstream-webcodecs-compat.log` and the device directory `/home/user/.local/state/nura-sandbox-qualification-20261127/runs/native-ijgbKP`.

Next: diagnose the poster/static real-site player separately (media elements/JS events, HLS segment progression, frame delivery and compositor ROI) and repeat 60+ seconds of **independently visible moving actual-page video**. Also resolve Grate/DMA-BUF black presentation, repeatability and release qualification before considering production promotion.

## Official Tagesschau website, private follow-up (2026-11-30)

The fixture success above **does not transfer to the real website**. Three
new, exclusively locked, software-rendered CI-WebKit sandbox observations on
the physical `.106` device gave the following evidence:

| Device receipt | Page / action | Observed result |
| --- | --- | --- |
| `native-iKiOLd` | `https://www.tagesschau.de/`, 25 s | The actual homepage rendered in compositor screenshots; no live player was opened. Qualifier exit 0. |
| `native-OHDDJM` | `https://www.tagesschau.de/multimedia/livestreams/index.html`, 25 s | Actual tagesschau24 live page and the player poster rendered. The player ROI was static across the final screenshots; **no video playback established**. Qualifier exit 0. |
| `native-HOKOLO` | Same official livestream page, guarded 75 s requested; one synthetic pointer move/click towards the visible player while its browser was Sway-focused | **WebProcess crashed**; the process-liveness safety check aborted at its second sample (the first sample was healthy). Qualifier exit 1, no playback PASS. |

In `native-HOKOLO`, the sandbox's GStreamer log shows attempts to open
PulseAudio/ALSA/other audio sinks without an available sound device; HLS
manifest parsing then selected `master360p1200.m3u8`. The final process
messages were `GLib-GObject-CRITICAL: type id '0' is invalid`, `can't peek
value table`, and `NuraBrowser: WebProcess crashed; shutting down without
automatic restart` at **06:15:08 UTC**. This is a crash correlation, **not
yet a proven root cause**. In particular, the audio-sink failures and the
pointer event should not individually be asserted to cause the crash without
an isolated reproduction or stack trace.

The no-input official-page run `native-OHDDJM` had **zero** occurrences
of `autoaudiosink`, `hlsdemux0`, `WebProcess crashed`, or
`GLib-GObject-CRITICAL` in its engine log. The click run had respectively
11, 6, 1, and 2 occurrences. This supports media activation during the
click canary, while leaving the faulting GObject operation unresolved.

All three private canaries reported `PRODUCTION_UNCHANGED=yes`,
`SWAY_UNCHANGED=yes`, `WAYVNC_UNCHANGED=yes`; they did not activate the CI
candidate as a release. `native-HOKOLO` had no surviving WebProcess after
cleanup. The already-qualified **99 seconds of moving software-rendered
fixture pixels** still stand independently; Grate/DMA-BUF presentation,
real-site 60 seconds of visible playback, and extended soak remain **unmet**.

Private runners: `run-realpage-soft-observe.sh`,
`run-realstream-soft-observe.sh`, and `run-realstream-click-canary.sh` under
`local-state/operator-live-video-20261130/`, using the existing guarded
`qualifier-media-soft-hls-noglsink.sh`. Original device evidence is under
`/home/user/.local/state/nura-sandbox-qualification-20261127/runs/native-{iKiOLd,OHDDJM,HOKOLO}`.
The earlier next discriminator (WebProcess crash stack) was completed in the isolated WebCodecs-video workaround above. The original `native-HOKOLO` crash observation remains historical evidence; the next blocker is **visible motion on the real player for 60 seconds**.

## Measured result (historical Grate path)

**60-second visible HLS playback with Grate: NOT PASSED.** The earlier private media
experiment (`local-state/operator-live-video-20261130/RESULTS.md`) advanced
the Tagesschau HLS clock by 27.18 seconds with 435 video-frame callbacks before
stalling. It used GitHub-CI WebKit and a separately rebuilt ARMv7 GStreamer
GLES2/EGL GL library/plugin. The private runtime is a mixed diagnostic root,
not a production-qualified package. Candidate-only CPU painting did not
restore a visible frame. Its 80-second *test window* does not establish
60 seconds of visible video.

## Independent screenshot discriminator

The new host analyzer `scripts/analyze_nurabrowser_video_frames.py` checks
the actual video rectangle in captured PNGs; comparing whole-compositor
SHA256 values alone is unsound because clocks, cursors and browser chrome
can change while video pixels remain black.

Using the central rectangle `(x=120, y=130, w=1040, h=570)` of the preserved
1280x800 compositor images yielded:

| Existing evidence under `local-state/operator-live-video-20261130/` | Region nonblack fraction |
| --- | ---: |
| `gles2-color-current.png` (CSS purple/cyan control) | 0.0000 |
| `gles2-mp4-first.png` (local H.264) | 0.0000 |
| `gles2-hls-live-a.png` (live HLS) | 0.0000 |
| `gles2-hls-cpu-live.png` (CPU-painting retry) | 0.0000 |
| `native-gEhkIc-last.png` (fresh known-good software WPE baseline) | **0.9973** |

The first three controls were also passed to the ROI analyzer as a
cross-experiment **negative** (not as a time series): exit `1`, verdict
`BLACK_OR_STATIC_VIDEO_ROI`, `unique_video_roi_hashes=1`, `moving_pairs=0`.
The explicitly colored HTML control being black demonstrates a general
presentation failure of the media/Grate candidate, not merely a video sink
or HLS-specific decoder failure. The positive baseline is a **different,
older non-media software runtime**: it proves the live display/capture path
can show browser pixels; this was written before the successful, separate CI-media software control reported at the top of this document.

## Fresh device controls

Both were bounded, isolated Bubblewrap runs against the owner-designated
ARMv7 Nura device, with sandbox kept enabled. Neither changed the installed
release, Sway, WayVNC, or the boot/session state.

1. **Media root with the software qualifier:** `native-JggNab`, exit `1`
   after `Surfaceless EGL display initialization failed: EGL_NOT_INITIALIZED`;
   WebProcess exited before a displayable page. The qualifier confirmed
   `PRODUCTION_UNCHANGED=yes`, `SWAY_UNCHANGED=yes`,
   `WAYVNC_UNCHANGED=yes`. Thus the *same media root* software A/B test has
   **not** successfully started.
2. **Known-good software-only WPE root:** `native-gEhkIc`, exit `0`,
   25-second observation after startup, visible `example.org` pixels in
   the final compositor PNG (0.9973 nonblack central-region fraction).
   Release, Sway and WayVNC identities unchanged; no leftover browser
   required termination outside the qualification script.

Read-only SHA256 comparison of both private roots showed identical
`usr/lib/libEGL.so.1`, `libGLESv2.so.2`, `libgbm.so.1`, and
`libgallium-26.2.4.so` objects, but the media root also contains
`libgallium-25.1.9.so`. The Grate test additionally uses an explicit
Mesa 25/Grate path and the rebuilt GstGL objects. These observations
identify a library-selection/presentation axis; they do **not** prove
which one of WPE, EGL, GL, compositor buffer export or Grate is at fault.

## Reproducible host tests

    python3 -m unittest scripts/test_analyze_nurabrowser_video_frames.py \
      scripts/test_sl101_live_play_g1.py \
      scripts/test_verify_sl101_ci_video_integration.py -v

12 tests passed. The negative controls cover all-black video with a changing
status bar, static colored video with a changing status bar, wrong viewport
coordinates and incomplete frame count. The HLS fixture now captures buffered
range, buffer-ahead seconds, network state and event counters for
`waiting`, `stalled`, `progress`, `playing`; absent `video.play()` is reported
without aborting its heartbeat loop. Inline JavaScript parsed with `node --check`.

`sl101_linux`: focused browser tests 17/17, `make check` succeeded. The broad
`make test` ran 2670 tests and failed with 2 failures and 2 errors in
unrelated existing Ansible/kernel/source-fixture contracts. None of the
changes in this note modifies `sl101_linux` source.

## Original bounded plan (historical; the software fixture step now passed)

1. **Solve presentation using the purple/cyan CSS control first.** Keep
   identical CI WebKit and private sandbox, and compare the Grate and
   Mesa26 paths by the actual WebProcess maps, EGL platform/GBM selection,
   wl_buffer/dma-buf format/modifier negotiation, frame callbacks and
   compositor screenshot rectangle. Fix the smallest selected-library or
   surface-export issue and require visible CSS control pixels before any
   HLS claim. The failed media-root software probe must not be labelled a
   successful CPU-rendered A/B test.
2. **Then isolate HLS stall.** Re-run the local H.264 clip and live fixture
   with one current runtime; correlate wall time, `currentTime`,
   `requestVideoFrameCallback`, `buffered`/`ahead`, media error,
   `waiting`/`stalled` events and HTTP segment requests. Distinguish network
   playlist exhaustion from decoder or render stalls.
3. **Actual-page 60 seconds.** Once the static control and the HLS path
   have visible pixels, perform a single owner-authorized, exclusive,
   candidate-only `https://www.tagesschau.de/` Play attempt with 60
   monotonic one-Hz DOM and independent compositor PNG samples. Bind all
   receipts to the same process and candidate; identify the actual video
   rectangle and validate it with the ROI analyzer. Use
   `scripts/sl101_live_play_g1.py` for structural verification; require
   independent raw-image/process/source evidence for any physical PASS.
4. **Protect the device:** preserve rollback hashes and the established
   software renderer; abort on the existing resource/thermal thresholds,
   changed release/Sway/WayVNC identities, busy lock, or loss of process
   ownership. Do not promote the mixed root or alter production.

The controlled Tagesschau HLS **fixture** visibly passed for >60 seconds in
`native-CgpcJD`. The separate **actual-page** 60-second test remains pending.
No firmware change, publish, or release promotion occurred.
