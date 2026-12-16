# Optional NuraSoie engine (S2)

This component uses the real upstream Soie shell, libsoie and the S3 page-only
Wayland surface. It does not replace WPE or add SL101 dependencies to the
ordinary Rust/x86_64 build.

## Build and installation contract

- Soie 0.2.1, mirror commit `0cca51b69b8bd775c99db4aedc45265e607cc400`;
  use the S1 verified archive (SHA-256
  `a1428b67b77ff57b74a2d420058ef8ca6b46749c730059c207626f32cb6e706a`)
  and S1 portability patches. Preserve upstream license notices.
- S3 surface source is retained at `445f99e8c9b09f2bbe131070cc05b34d36a1503c`
  in the separate `components/nura-soie-wayland` directory. Build all native
  objects for the same ABI; use a fresh patched source extraction for each ABI.
- Run in the selected isolated Docker SDK with compiler, make, pkg-config,
  wayland-scanner/protocols, JSON-GLib, Wayland, xkbcommon, FreeType, PNG,
  GnuTLS, zlib, JPEG and optional Brotli development libraries.
- `SOIE_SRC=/work/src SOIE_SURFACE=/work/surface OUT=/work/out ./build.sh`
  builds the pinned shell objects and static libsoie (HARFBUZZ=0) and links
  the S3 surface. For musl set `INTL_LIBS=-lintl`. The platform job supplies
  its own validated target compiler/flags and runtime dependency closure.
  For a cross SDK, set `CC` to the target compiler executable and export
  `CFLAGS` (ARMv7: `-O2 -march=armv7-a -mfpu=vfpv3-d16 -mfloat-abi=hard`).
  Set `PKG_CONFIG_LIBDIR` and, if needed, `PKG_CONFIG_SYSROOT_DIR` to target-only
  metadata; unset host `PKG_CONFIG_PATH`. The upstream Makefile and adapter
  must see the same pkg-config selection. `XDG_SHELL_XML` may specify the
  host-readable protocol XML; `wayland-scanner` runs on the build host.
  Required JSON-GLib metadata is checked before any compilation. A linked
  target build still requires separately qualified SDK and ELF/loader closure.
- Package the executable as a root-owned regular non-writable-by-group/other
  file `/usr/libexec/nuraloumi/soie/nurasoie-core` under a trusted root-owned
  installation directory. The supervisor clears inherited loader and WPE
  configuration; do not rely on arbitrary LD_LIBRARY_PATH.

## Selection and protocol

Unset `NURABROWSER_BACKEND`, or set it to `wpe`, to retain the WPE default.
Set `NURABROWSER_BACKEND=soie` explicitly for NuraSoie. Invalid selections
fail closed. No automatic fallback. Normal chrome startup requires Wayland,
initial page completion and a first surface commit from the real engine.
Use `NURABROWSER_BACKEND=soie nuraloumi-browser --remote capabilities` to
query the selected running backend. The existing JSON BrowserRpc vocabulary
is retained for navigation, URI/title/loading/history state and tabs. A
separate same-UID Unix socket `nura-soie.sock` in the private XDG runtime
and a separate private Soie profile prevent WPE-state collisions.

Protocol 1 capabilities disclose supported navigation/history/tabs and the
Soie version. Six tabs maximum; closing the last creates a blank page.
RPC errors are explicit, and the engine's genuine load-error page is reported
through the normal URI/title/loading state. No structured load-error API,
JavaScript, downloads, stop, recent list or bookmark mutation is claimed;
bookmarks returns an empty paginated snapshot for shared chrome compatibility.
This profile is not a security-sandbox qualification; scripts and downloads
are disabled, not a substitute for process isolation. Use isolated fixtures
for qualification, not untrusted websites as a production-security claim.

The existing owned-process guard supervises the native child. A terminal
failure is sticky for that chrome instance. After reaping the authenticated
owned child and cleaning its matching socket, a fresh invocation may relaunch.
An attached engine is never adopted/killed; a collision or unauthenticated
stale socket fails closed. No implicit restart loop or socket sweeping.

## Private qualification

Only for an unprivileged user explicitly selecting Soie:
`NURABROWSER_SOIE_PRIVATE_ROOT` selects a canonical, user-owned 0700
directory containing the user-owned executable `nurasoie-core`. Supply a
separate empty user-owned 0700 XDG runtime directory and an absolute Wayland
socket path. The private launcher rejects root, unsafe paths and existing
Soie sockets rather than attaching. Installed Soie and default WPE paths
remain unchanged. This mode does not provide a security sandbox.

## Tests

Inside isolated Docker, `python3 test_rpc.py /work/out/nurasoie-core` uses real
Soie and a loopback HTTP fixture. Optional `NURABROWSER_RPC_CLI` points to the
built Rust browser to additionally exercise the real CLI transport. In an
isolated headless Sway/pixman session with the binary installed at its trusted
path, the Rust ignored test `browser::activation::tests::soie_real_owned_relaunch`
checks actual graphical readiness, owned-child termination, cleanup and fresh
activation. Ordinary Rust tests cover selector/transport and ownership negatives
without requiring any Soie/platform artifact. These host smokes are not ARMv7
ABI qualification, a remote CI run or deployment authorization.

## C1: dedicated JS1 qualification adapter (2026-12-16)

The ordinary installed/private backend remains JS0. Do not install the
JS1 test executable as the ordinary engine. It intentionally rejects
ordinary launch and requires the explicit `--headless-js1-test` argument.
It is **not** a production sandbox or a qualified Wayland JS1 browser.

Use the same pinned upstream source and portability patches as above.
In an isolated Docker SDK for the matching ABI, set
`SOIE_JS1_LIB_DIR` to the verified JS1 producer's staged usr/lib directory
before invoking build.sh. The distinct output is nurasoie-core-js1-test.
It links the producer's shared libsoie.so.0 rather than the static library
so the script extension and shell use one extension registry. The normal
build without this variable still emits nurasoie-core. Select the matching
shared library using the isolated process's loader environment and a
dedicated SOIE_EXT_DIR containing only the verified script.so. Missing
extension registration fails before a page is opened; capability reporting
does not claim process_sandbox. No downloads or media extension are enabled
by this qualification profile.

In the network-none disposable container, as an unprivileged user with
no effective capabilities and NoNewPrivs, run:

    python3 -B test_js1.py /path/nurasoie-core-js1-test --js1
    python3 -B test_js1.py /path/nurasoie-core
    python3 -B test_rpc.py /path/nurasoie-core

The JS1 test also accepts repeated --representative arguments for the
committed lite-player-fixtures/live.html and tagesschau.html fragments.
It admits only inert div metadata and adds its own ordinary local probe;
no site JavaScript, media source or remote request is executed.

### Executed C1 receipt

- Base 31a1b0e0391407227956952dcf3811bbc1c4a4bf; platform producer
  c1811e0c4a1e57a5fd23647c9015b794c2cab155; packaging 2138b5e reviewed.
  Debian SDK image SHA256
  47fd6840344852532e05231255c5804413ffd1197af31b11e0fcf0c1eee325df.
  Reused sealed armhf JS1 package
  c3777397d4db1ce062527b5068dbad3a57a04b8171262e81eb4b350da121a49e
  and retained JSON-GLib package inputs from integration archive
  fd7eb862d24b3f5181e83b6e26226c2978a0d0080c4551829d97cd6d216903b2.
  Fresh adapter builds with ARMv7 hardfloat/D16 flags, QEMU Cortex-A9
  neon=off,vfp-d32=off; both build and replay commands exited zero.
- JS1 actual external script, DOM mutation, computed CSS, FormData, GET
  submission, fetch, script navigation, DOM scroll and two tabs passed.
  JS0 negative control fetched CSS but no script; existing JS0 RPC suite
  passed. Missing script extension and wrong executable launch arguments
  rejected. Mock build-contract regression passed.
- First fixture load/script/navigation: 352 and 373 ms in initial run,
  367 and 624 ms in second replay. These are not first visible pixels.
  QEMU process RSS/HWM was 23872 KiB after JS0 single-tab fixture and
  36280 KiB after JS1 two-tab fixture (36552 KiB after the replay including
  retained metadata). Not a matched memory overhead comparison.
- API presence only: URL, URLSearchParams, XMLHttpRequest, observers,
  Worker, Storage, customElements, ReadableStream and AbortController.
  MediaSource, ServiceWorker, WebSocket and video.requestVideoFrameCallback
  were undefined. Retained live and on-demand MediaPlayer data-v JSON
  decoded to the expected HLS and MP4 descriptors. video.play,
  canPlayType and getVideoPlaybackQuality were functions, but canPlayType
  returned empty strings for HLS and MP4 in this script-only profile.
  No playback, video frame or site compatibility claim follows.

### Integration handoff to C2

Keep the media implementation and media-extension ABI in C2's ownership.
Use the shared-library/extension-registry contract when composing JS1
and the native media extension; do not infer MSE or frame callback support
from the presence of a video element. Native media decoding, HLS and
application JS web-player behavior require separate evidence.

Remaining: JS1 Wayland first visible frame and visual scroll, Rust
chrome/ordinary activation, generic full workspace tests, musl linked
JS1 adapter, and actual isolated real-site qualification. Do not change
the JS0 package contract, advertise ordinary app JS, or visit untrusted
sites until a suitable browser isolation contract has been verified.
