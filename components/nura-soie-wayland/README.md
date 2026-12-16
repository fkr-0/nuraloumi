# NuraSoie page surface (S3)

Optional, generic Linux/Wayland component. NuraBrowser's existing Rust/Cairo
chrome and IPC adapter remain separate; this module owns an xdg-shell
toplevel with **page content only**, not a second toolbar. No WPE changes,
no mandatory GPU/EGL/XWayland, no SL101-specific dependencies.

## Source and integration contract

Verified against the public Soie mirror (the provided pankso/soie URL redirects
to SliTazOS/soie):
- Git revision: 0cca51b69b8bd775c99db4aedc45265e607cc400 (Makefile VERSION=0.2.1).
- S1 canonical archive SHA256: a1428b67b77ff57b74a2d420058ef8ca6b46749c730059c207626f32cb6e706a.
- Original standalone smoke archive SHA256: 6fbe35c4d151a1980022efb1b6805fb2715869cd828acd4f373d10a74ed79e60 (same upstream revision, different tar bytes).
- Apply both reviewed S1 portability patches. S1 producer: c1811e0c4a1e57a5fd23647c9015b794c2cab155. S2 adapter: 244974a7557a22fa5ae58ed6b61b8c3f0fb12cc5.
- Upstream LICENSE: BSD terms, Git blob 2009113ceb4e845427e9bd86640d64d02c86d17b.
- Wayland reference: browser/wsoie.c; public shell API: shell/shell.h.
- New component is MIT (NuraLoumi); preserve upstream notices when packaging
  the linked Soie code. The upstream pin agrees with S1.

S2 creates and owns shells, runs shell_init/shell_tick, navigation, IPC and
tab visibility. Call ns_surface_open on the shell thread, then
ns_surface_set_shell with a caller-owned active page and logical zoom.
Poll ns_surface_fd alongside shell and IPC descriptors; bound the timeout by
ns_surface_timeout_ms whenever nonnegative, and invoke ns_surface_dispatch
after events and timeouts. Invalidate after shell_tick reports repaint. On
switch/close detach before freeing a shell; no callbacks from another thread.
Set title from the adapter. A negative dispatch return is an engine failure;
a positive return is compositor close. Keep the existing WPE selection intact.

The presentation baseline is deliberately conservative: two release-tracked
wl_shm XRGB8888 buffers, 16 MiB per slot maximum, no write into a busy buffer,
frame callback throttling, full damage after a complete paint, and no
buffer reallocation until that slot is free. Repaint requests coalesce.
Integer preferred scale is handled if announced; the legacy path tracks
wl_output scale and surface enter/leave, choosing the largest entered output
scale. Without scale metadata, scale 1 remains the default. Touch is
single-finger tap/vertical scroll; horizontal drags, multi-contact gestures,
cancellation and tab switches do not synthesize a tap. Keyboard uses XKB
and compose with compositor-advertised repeat (seat v4), a bounded rate,
and no catch-up burst; release, focus loss, tab switch and keymap change
cancel it. Pointer supports left click, selection, wheel and an immutable
24-logical-pixel ARGB arrow cursor without theme dependencies. Clipboard
supports UTF-8/plain text via wl_data_device and bounded asynchronous pipes
(256 KiB, 3-second deadline); ownership replacement, focus loss and page
changes cancel pending paste. No DnD, primary selection or text-input/IME.

## Local Docker smoke

The standalone test intentionally uses real Soie HTML layout and pixels;
it does not require the other backend, a device, or public network pages.
Build only in Docker. Supply a writable scratch extraction of the pinned
archive and an isolated output directory. For the test-only synthetic pointer
use wlr-protocols revision b010a03648b88d143236de193bddbfea0c08bc84,
unstable/wlr-virtual-pointer-unstable-v1.xml (Git blob
ea243e7c80e4e19f3a19bf35f0c4b1e8ddee8471, upstream MIT notice).

Inside the existing Debian trixie test image, install make, libxkbcommon-dev,
wayland-protocols, libfreetype-dev, libpng-dev, libjpeg-dev, libgnutls28-dev,
zlib1g-dev, libbrotli-dev, sway, grim, wtype, wl-clipboard, fonts-dejavu-core.
The existing image must also provide cc, pkg-config, wayland development
headers/scanner and python3. Run:

    SOIE_SRC=/work/src WLR_POINTER_XML=/work/wlr-pointer.xml OUT=/work/out ./build-smoke.sh
    /work/out/nurasoie-wayland-state-smoke
    OUT=/work/out ./run-headless.sh

To force the legacy protocol on a modern compositor, rebuild in a separate
output directory with SMOKE_CFLAGS=-DNS_COMPOSITOR_VERSION_CAP=4 and repeat
the headless smoke.

The state smoke invokes actual listener callbacks with real Soie page objects,
without a compositor or physical input. It checks tap, scroll, multi-touch and
horizontal drag suppression, cancellation, tab switching and sixteen iterations
of oversized/NUL/stale/timed-out clipboard reads and closed-receiver writes.
The headless smoke creates a private Sway/pixman session as nobody, verifies
compositor capture colors, resize, synthetic pointer and keyboard input,
exact clipboard copy/paste, held-key repeat, scroll and integer scale round
trip. The client rejects oversized geometry. Peak RSS and first client
commit are reported (not physical display latency).

The additional wire-level touch smoke uses a disposable single-surface
wlroots 0.20.2 compositor with a pixman renderer and its own touch-only seat.
It advertises wl_seat touch capability and sends actual down/motion/up/frame/
cancel events through libwayland; the client uses the production listeners
and real Soie page. Stage synchronization uses only files in the private
runtime directory, with a Wayland roundtrip before checking client state.
It verifies a cancelled tap cannot focus the input, a subsequent tap does,
a drag scrolls exactly 80 logical pixels, and cancellation ends a drag
without a pending touch contact. It requires the exact wire event counts.
Both processes must exit successfully.

In the same disposable Docker SDK with the normal Soie dependencies plus
libwlroots-0.20-dev (Debian package 0.20.2-1 was tested):

    SOIE_SRC=/work/src OUT=/work/touch sh ./run-touch.sh

This does not use a physical device, host input injection, Sway touch
routing or a rendered output. It qualifies the page surface's real protocol
delivery independently of the Sway/pixman pixel smoke. Neither wlroots nor
the fixture is a new production dependency.

The separate run-adapter-chrome.sh accepts OUT, ENGINE (real linked S2/S3
native executable), BROWSER (unmodified S2 Rust chrome build) and KEYBOARD
(the test-only standard evdev XKB fixture). It requires a disposable Docker
container, refuses to replace an existing trusted engine, starts an isolated
compositor and loopback HTML fixture, and checks actual page and Cairo
chrome pixels, plain T (negative), Ctrl+T opening a tab, Ctrl+W restoring
the original page and restored page pixels. It retains a client-side Wayland
trace for the fixture only.

Build the keyboard helper inside the same Docker environment (requires
libxkbcommon-dev, xkb-data, Wayland headers/scanner). Supply the standard
virtual-keyboard-unstable-v1.xml, e.g. from wlroots 0.20.2, SHA256
7ad7870003ecd592cae47dc19d277a609b7f18fd7b7be012623cf3225a7294f5:

    wayland-scanner client-header "$WLR_KEYBOARD_XML" "$OUT/virtual-keyboard-client.h"
    wayland-scanner private-code "$WLR_KEYBOARD_XML" "$OUT/virtual-keyboard-protocol.c"
    cc -std=c11 -O2 -Wall -Wextra -Werror -I"$OUT" smoke-keyboard.c \
        "$OUT/virtual-keyboard-protocol.c" $(pkg-config --cflags --libs wayland-client xkbcommon) \
        -o "$OUT/smoke-keyboard"
    KEYBOARD="$OUT/smoke-keyboard" ./run-adapter-chrome.sh

The wtype compact virtual keymap may assign T to code 1, which the existing
Rust backend interprets as Escape before consulting XKB; this is a separate
generic keymap-translation limitation, not missing layer-shell focus or
modifier delivery. The standard mapping fixture exercises actual compositor
keyboard events with evdev codes 20 (T) and 17 (W), not physical input.
Do not run either fixture against a host or device compositor.

The smoke builds only the core and shell (HARFBUZZ=0, scripts disabled);
it does not qualify optional extensions, network policy or production
sandbox/lifecycle. This is a local component test, not remote CI and not a
claim that the platform's Alpine/musl or Debian/armhf CI job was reproduced.
Target ABI and media qualification remain separate platform gates. Host
tests do not imply ARMv7, physical touch, remote CI or deployment
qualification. S4's web/media gate is not proof of the linked S2/S3 ABI.
