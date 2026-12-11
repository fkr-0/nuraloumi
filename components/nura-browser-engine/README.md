# Internal NuraLoumi WPE browser engine

**NuraLoumi owns the browser application.** This directory is the internal C
WebKit 2.54+/WPEPlatform component. The graphical browser is
nuraloumi-browser, implemented in Rust using NuraLoumi Core, Cairo and
Wayland wl_shm. **There is no GTK or page-injected browser chrome.**

The engine is deliberately a separate process, not a separate project. It
retains WebKit lifecycle, tab objects, session resume and private same-UID
AF_UNIX control. It does not install a second public browser command. The
old SL101 Linux nura-browser source remains untouched as a migration
reference until independently reviewed replacement acceptance.

## Source boundaries

- src/engine: WebKitWebView / WPEPlatform process, single GLib event thread,
  sandboxed WebProcess; no GUI toolkit
- src/navigation: six actual WebKit tab instances, validated URLs, in-memory
  recent visits and saved resume state
- src/control: bounded JSONL AF_UNIX control using kernel peer credentials
- src/bookmarks: private atomic durable bookmark JSON, max 64 entries
- include/nurabrowser/contract.h: small native engine/control ABI
- packaging and scripts: historical ARMHF qualification sources. These
  are not automatically promoted into NuraLoumi release artifacts.

## Host build

    meson setup /tmp/nuraloumi-browser-engine-native components/nura-browser-engine
    meson compile -C /tmp/nuraloumi-browser-engine-native
    meson test -C /tmp/nuraloumi-browser-engine-native --print-errorlogs

Genuine host development dependencies: WPE WebKit >=2.54.0,
WPEPlatform, GLib/GIO, JSON-GLib. This component has no GTK linkage.
Meson installs the executable only beneath libexec/nuraloumi/browser.
The public NuraLoumi Rust binary is built by Cargo.

## Private control vocabulary

Native URL/query/navigation: open, back, forward, reload, stop, uri, recent.
Native tab commands: tabs, tab-new, tab-select (index), tab-close (index).
Bookmarks: bookmarks (page 0..7), bookmark-toggle.

All commands are strictly allowlisted; only open takes a URL. The Rust
frontend checks the same UID and a private 0600 socket beneath 0700
XDG_RUNTIME_DIR. The engine validates HTTP(S) URL authority/ports/escapes.
No TCP server, shell/eval, or WebKit page API reaches the control channel.

## Release gates

An x86_64 WPE 2.54.2 link and host C tests do not prove:
ARMv7/VFPv3-D16 no-NEON closure, device-safe sandbox, real compositor
pixels, native WPE tab toplevel handoff, or SL101 input. No device promotion
or replacement of the existing Cog path is permitted without separate
qualification and a rollback. The NuraLoumi UI does not automatically launch
an unqualified WPE process.

See ../../docs/architecture/NURA-BROWSER-20261113.md and
../../docs/ux/NURA-BROWSER-20261113.md.

All development and validation is local-only. Do not publish or dispatch
GitHub, external CI, Git network or device operations without explicit approval.

### Opt-in Tagesschau lite video

Set `NURABROWSER_LITE_VIDEO=1` before launching the engine or the regular
`nuraloumi-browser` launcher. On runtimes requiring explicit native HLS
activation, also set `WEBKIT_GST_ENABLE_HLS_SUPPORT=1`. The regular launcher
forwards only these exact opt-ins to a newly started engine; an existing
engine keeps its launch configuration. Unset (or `0`)
leaves ordinary site rendering unchanged. The top-frame document-start user
script is restricted to HTTPS tagesschau.de and www.tagesschau.de. For an
unmounted 16:9 `MediaPlayer` container with a main video HLS source in its
`data-v` JSON, it removes just that container from the site's bootstrap
selector and inserts a native video and tap-to-toggle button. Native HLS
capability is checked before modifying the container. A runtime without native
HLS retains the original site player; the mode does not silently enable a
global WebKit media setting. No timer,
requestAnimationFrame, timeupdate listener or built-in media controls are
introduced. The source is not set until the first tap. The last user-started lite player
is paused when another lite video is started; unrelated site players are not
paused. Pending play requests can be canceled and stale promise completions
cannot overwrite the current button state. Inline/audio players, unknown
schemas and nonempty or already mounted players are left to the site. The
initial observer also recognizes attributes assigned during page loading and
disconnects at DOMContentLoaded; later dynamic insertions are not intercepted.
Native media errors are shown on the button; restart with the mode disabled for
ordinary player features (subtitles, audio rendition UI, seek, etc.). No
URL rewriting, credentials, proxy, geo-unblocking or playlist pinning occurs.

This mode does not enforce ABR itself. A resource-constrained deployment must
supply its independently qualified native HLS cap (e.g. the SL101 1.8 Mbit/s
plugin). Check actual resolution and plugin selection in each run: a bitrate
cap does not universally imply 360p for arbitrary ladders. Keep the optional
`NURABROWSER_HLS_PROBE_C2` separate from ordinary use.

Fixture tests (desktop WPE 2.54.2): Meson registers them automatically when
the host GI modules are available. Configure with
`-Dlite_player_fixtures=enabled` to require this dependency, or
`-Dlite_player_fixtures=disabled` to omit the optional tests. Direct invocation:

    WEBKIT_GST_ENABLE_HLS_SUPPORT=1 /usr/bin/python3 components/nura-browser-engine/tests/test_lite_player_wpe.py
    WEBKIT_GST_ENABLE_HLS_SUPPORT=0 /usr/bin/python3 components/nura-browser-engine/tests/test_lite_player_wpe.py --no-native-hls

The fixture suite uses projected public page configurations and a mock of the
observed bootstrap selector. It verifies source selection, untouched off and
unsupported cases, header DOM and box geometry, parser-time and delayed
attributes, multi-video selection and pending-play/error races. C2 follows the
last user-started lite video rather than blindly sampling the first DOM video.
It is not a full-site layout,
site-timer or 60-second playback qualification.
