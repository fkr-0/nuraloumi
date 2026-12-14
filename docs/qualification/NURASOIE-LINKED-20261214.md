# NuraSoie linked input / ARMv7 qualification receipt

Task: NEXT-20261214-NURALOUMI-1; dispatch 388e89efef8c450a8afcf8318a6b38fc.
Status: host replay PASS; linked ARMv7 adapter HOLD (both libcs).
Workspace: ws-8f5340e1-7316-44dc-99e0-2318051c7778, nuraloumi-f08c607c.

## Source custody

- Exact base S2: 244974a7557a22fa5ae58ed6b61b8c3f0fb12cc5.
- Retained S3 clean HEAD: 445f99e8c9b09f2bbe131070cc05b34d36a1503c.
- Merge base: b97f3cef2b9f5b96d10f4a1624bdcca5d2cc0918; S2 is not
  an ancestor of S3. Restore only components/nura-soie-wayland from S3
  onto S2. All 13/13 restored file Git blob IDs verified against S3.
  Do not merge the divergent WPE/HLS/platform tree.
- S2 native adapter source, Rust chrome/selector, and WPE code unchanged.
  Adapter build script now honors CC for both upstream make and final
  link, resolves required pkg-config metadata before compiling, and
  supports explicit host protocol XML. This is cross-build plumbing,
  not a target-qualified binary.
- Read SL101-QUALIFICATION.md, platform boundary, repository instructions,
  SL101 build policy, S3 checkpoints D402CF8E and 8E6DF279 and S1/S2/S4
  receipts. Coordination channel after sequence 10394 returned no notes.

## Executed on 2026-12-14

All archive paths below are relative to the permanent SL101 repository
work/artifacts/sha256 directory; the directory name is the verified SHA256
of the archive. No new containers, installs, native builds, live compositor,
device or remote CI operations were used.

| Gate | Actual outcome |
|---|---|
| Archive sha256sum | S2, S3 chrome, S3 touch/SDK, S3 native follow-up, S4 Debian, S1 ARM musl/glibc JS1 and their evidence archives match their content-addressed paths |
| Host executable member hashes | Both S3 final engine and Rust CLI match archive SHA256SUMS |
| Host loader / link | x86-64 glibc ELF; /lib64/ld-linux-x86-64.so.2 --list resolves engine and CLI against present host libraries, including libjson-glib-1.0.so.0 |
| Real headless linked RPC replay | PASS, sealed S3 engine + S2 CLI, actual local HTTP titles/history/reload/tabs, bounds, unsupported actions, socket collision, process restart, default WPE routing does not route to Soie, WPE sentinel unchanged |
| Callback state replay | PASS, sealed S3 native state executable; tap/cancel/multi-touch/horizontal, drag/cancel/tab switch, clipboard 16 iterations, repeat detach |
| Standard evdev chrome / wire touch | Prior sealed S3 evidence retained, not rerun: plain T negative, Ctrl+T / Ctrl+W positive, restored pixels; real isolated wl_touch 4 down, 2 up, 4 motion, 2 cancel; compact wtype keycode 1 negative retained |
| S1-only ARM ELF inspection | Both sealed S1 wsoie binaries ELF32 ARM EABI5 hardfloat, v7, VFPv3-D16, VFP register args; musl /lib/ld-musl-armhf.so.1 and glibc /lib/ld-linux-armhf.so.3; existing instruction audit exits 0 for both. NOT linked adapter evidence |
| Falsifying ELF negatives | Actual audit exit 1 for malformed text (readelf-header-failed) and real x86-64 engine (not-ELF32) |
| Shell syntax / diff | PASS all Soie shell scripts, git diff --check |
| Build command regression | python3 -B components/nura-soie-engine/test_build_contract.py -v: 1/1 PASS; mocked command routing only, no compilation |
| Real missing metadata preflight | empty PKG_CONFIG_LIBDIR, exit 1, no output created; no build attempted |
| Fresh Rust workspace build/tests | NOT RUN; sealed CLI replay above is not a fresh build |
| Linked ARMv7 adapter / JSON-GLib / target execution | HOLD for both libcs; no linked target ELF exists in inspected sealed receipts |

Host replay commands (fresh private scratch, only verified archive members):

    env -i PATH=/usr/bin:/bin HOME="$scratch/home" TMPDIR="$scratch" LC_ALL=C \
      NURABROWSER_RPC_CLI="$scratch/nuraloumi-browser" timeout 60s \
      python3 components/nura-soie-engine/test_rpc.py "$scratch/final/nurasoie-core"
    env -i PATH=/usr/bin:/bin HOME="$scratch/home" TMPDIR="$scratch" LC_ALL=C \
      timeout 30s "$scratch/state/final/nurasoie-wayland-state-smoke"
    sh scripts/inspect-armv7-elf.sh "$scratch/musl/usr/bin/wsoie" "$scratch/glibc/usr/bin/wsoie"
    sh scripts/inspect-armv7-elf.sh "$scratch/malformed.elf"  # expected 1
    sh scripts/inspect-armv7-elf.sh "$scratch/final/nurasoie-core"  # expected 1

Actual host stdout:

    Soie control socket: Address already in use
    PASS: real Rust BrowserRpc CLI backend selection and action
    PASS: real HTTP titles/history/reload/tabs, bounds, unsupported actions, socket collision, WPE isolation
    PASS: process restart after graceful shutdown
    touch_callback_tap_cancel_multitouch_horizontal=PASS
    touch_callback_drag_cancel_tab_switch=PASS
    clipboard_callback_oversize_nul_tab_deadline_epipe=PASS iterations=16
    repeat_callback_detach=PASS

The host RPC replay used the already built linked binary, not a rebuild with
the modified build script. Neither callback tests nor existing host chrome
pixel tests constitute physical input or target execution.

## Retained evidence archives

- a7f284e58058860f3b49970662d9230e09e63743ef7a7ee2ead3c3db64020a1b/s2-backend-evidence.tar.gz
- d490fe01bd651d5d3efb9e0f7f1ca7957c148d5e65c0a84c59679773aa87bbde/s3-chrome-keymap-evidence.tar.gz
- 8cf5179678ceb40a6b31d440e1af14e8f24af1c9cb274aa47da9aa2d6bc94bd3/s3-touch-sdk-review-evidence.tar.gz
- 03c8ef845e604baa8781aebbcb6c4b8e8450ff3a5f0205846eea1698b5ab64df/s3-native-followup-evidence.tar.gz
- a0eebe0a75ee14683065bd234f6c264cba2ded7fe1481c6d7471107da9253a1c/s4-debian-cross-evidence.tar
- 4d36e73834319e6c82c119183759f008a682019f0472bab12402a1fb91c0a733/nurasoie-armv7-musl-js1.tar
- 6fffbba535010d2112ac9ce3bb1b4a15e1516d4bd9affa8b8c39d9d46f27a010/nurasoie-armv7-musl-js1-evidence.tar
- c3777397d4db1ce062527b5068dbad3a57a04b8171262e81eb4b350da121a49e/nurasoie-armhf-glibc-js1.tar
- 114a800756a5b402607e345d6f5966bad2b73f956f72861c063e1b75895283f0/nurasoie-armhf-glibc-js1-evidence.tar

## HOLD and exact resumption condition

The sealed ARM artifacts contain standalone Soie binaries, libs and
extensions, not a JSON-GLib development sysroot or linked S2/S3 engine.
Host PATH has no ARM gcc for either ABI; qemu-arm exists. Inspected old
musl sysroots (work/sl101-egl-gles-docker-20261113/musl-sysroot and
work/sl101-grate-production-20261004/sysroot) contain musl loaders but no
JSON-GLib metadata or library; the latter contains an old compiler, not
an authenticated S1/S4 SDK. Other inspected SDK directories did not yield
target JSON-GLib. The current task prohibits starting containers or
installing dependencies. SL101 build policy requires Docker builds.
Do not start a build using an unrelated sysroot, a host library or an
unreviewed container derivation.

Prior SDK simulations: Alpine base b95e36f5296cfde1ece23405cfacab2b981ef3aa8c22d7dd94ed5eb337a566bb
requires json-glib and json-glib-dev 1.10.8-r0. Debian test-only base
8a33218edec9ec3cbdcce080699889b35b6a50ab4c1b2d3c53fe679d72eab00a
requires four additive packages 1.10.6+ds-2 (libjson-glib-dev:armhf,
libjson-glib-1.0-0:armhf, gir1.2-json-1.0:armhf, libjson-glib-1.0-common).
No reviewed derivation present after note 10394. Owner must provide
already authenticated usable target SDKs and an allowed build execution
context, or explicitly authorize the reviewed isolated Docker SDK
derivations/builds. Preserve S1 patches and Debian private scalar D16
WebP/sharpyuv closure; no broad loader override.

In each approved isolated SDK, use fresh extraction of S1 pinned source
and both verified portability patches. Set source/build paths and the
SDK-specific target pkg-config directory and sysroot, not host paths.
Run the following from the retained candidate repository root:

    unset PKG_CONFIG_PATH
    export CC=armv7-alpine-linux-musleabihf-gcc  # musl SDK
    # Debian SDK instead: CC=arm-linux-gnueabihf-gcc
    export CFLAGS='-O2 -march=armv7-a -mfpu=vfpv3-d16 -mfloat-abi=hard'
    export PKG_CONFIG_LIBDIR="$TARGET_PC_DIRS"
    export PKG_CONFIG_SYSROOT_DIR="$TARGET_SYSROOT"
    export XDG_SHELL_XML="$SDK_XDG_SHELL_XML"
    export SOIE_SRC="$FRESH_S1_PATCHED_SOURCE"
    export SOIE_SURFACE="$PWD/components/nura-soie-wayland"
    export OUT="$ISOLATED_OUTPUT"
    export INTL_LIBS=-lintl  # musl; for glibc use empty value
    "$CC" -dumpmachine
    pkg-config --modversion json-glib-1.0
    pkg-config --cflags --libs json-glib-1.0 wayland-client xkbcommon freetype2 libpng gnutls zlib
    sh components/nura-soie-engine/build.sh
    readelf -hW -lW -AW -dW "$OUT/nurasoie-core"
    sh scripts/inspect-armv7-elf.sh "$OUT/nurasoie-core"

Verify exact target compiler and flags, package hashes, loader, all
DT_NEEDED libraries and their actual resolved paths/ISA; audit the
complete runtime dependency closure and D16 private libraries.
In the qualified target execution environment, run:

    python3 components/nura-soie-engine/test_rpc.py "$OUT/nurasoie-core"

Run target RPC through an authenticated target runner if not native;
record its CPU/HWCAP and exact loader/rootfs. Include real positive
and negative RPC/ABI outcomes for each libc. Retain the host chrome
compact/evdev and touch cancel evidence. Rebuild and rerun the host
regression with the new build script in approved SDK; run ordinary
Rust tests/default selection and graphical fixtures in isolated SDK.
Seal and rehash linked artifacts and test logs under permanent
platform artifact custody before cleanup. Do not mark the gate PASS
if either ABI or any required execution remains unavailable.

No WPE lifecycle, HLS, W8, platform source or device changes.
