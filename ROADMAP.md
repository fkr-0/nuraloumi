# NuraLoumi roadmap

## Mission

Ship a coherent, hardware-independent Wayland shell, browser and player suite,
with the SL101/Nura as a low-resource reference platform. Preserve a
software-rendered recovery path and independent subsystem tests.

NuraLoumi owns application source and generic build/test/package contracts;
sl101_linux owns board support, private platform runtime assembly, release
composition, deployment and physical qualification. sl101-integration is
temporary coordination only. See [the two-project boundary](docs/architecture/PLATFORM-BOUNDARY.md).
Source completion, host tests, ARM/ABI qualification and actual device
acceptance are distinct. See [release history](CHANGELOG.md) and
[the current steward queue](docs/qualification/STEWARD-20261217.md).

### Nura Browser migration — local integration, 2026-11-13

- [x] Move the native C/WPEPlatform engine source into NuraLoumi-owned
      components/nura-browser-engine; preserve the previous SL101 source.
- [x] Provide nuraloumi-browser with Rust/Cairo/wl_shm address editing,
      navigation, horizontal tabs and durable bookmarks, without GTK.
- [x] Implement independent native WebKitWebView tabs and bounded
      authenticated Unix-socket commands; keep NuraLoumi's recovery shell
      independent of WebKit.
- [x] Install and use genuine host WPE 2.54.2 development headers for a
      native C compile/link (not an ARMHF/device qualification).
- [ ] Validate real WPE sandbox and Wayland pixels/touch, correct focus and
      compositing, and the ARMHF VFPv3-D16/no-NEON dependency closure.
- [x] Implement supervised startup and lifecycle recovery in application source;
      subsequent lifecycle fixes are merged on main.
- [ ] Qualify the exact composed runtime and packaging on each platform:
      real WPE sandbox, start/load/play/normal close, visible media pixels,
      seek and recovery, resource bounds and no leftover owned processes.
      Media producer defaults ON; GBM remains separately opt-in until
      physical pixels are proven. No-video is a diagnostic profile.

The December 16–17 [F2 lifecycle evidence](docs/qualification/SL101-WPE-UNCLEAN-EXIT-20261216-F2.md)
records host tests and ARMHF SDK loader evidence, not physical product
qualification. Matched media/runtime closure and 30-cycle device evidence
remain outstanding.

See docs/architecture/NURA-BROWSER-20261113.md and
docs/ux/NURA-BROWSER-20261113.md for current contracts and release gates.

## Historical 0.0.x milestones — source status and remaining acceptance

These original milestone names are retained for context, not proposed
future version numbers. The 0.0.4-dev.1 changelog already records many of
the formerly planned 0.0.5–0.0.8 surfaces. Their presence in the workspace
does not certify every originally proposed behavior.

| Historical milestone | Present in source / release history | Remaining acceptance (not claimed complete) |
| --- | --- | --- |
| 0.0.4 | Dedicated run/files/windows binaries, XKB navigation and glyph support | Exact composed build on target: layer-shell, touch, slider keyboard (German layout), decorations, RSS and first-frame latency. |
| 0.0.5 | Resource monitor and task manager binaries, resource/process providers and glyph rendering | Verify live data, controls, panel/system integration, glyphs and performance on each target; exact ARMv7 ELF audit. |
| 0.0.6 | Music and notification surfaces, native notification daemon, media/player controls and provider adapters | Live MPRIS and notification actions, provider data and transient dismissal across surfaces; cross-build and hardware smoke. |
| 0.0.7 | Terminal/editor launchers, configurable quick-launch slots, clipboard surface | Verify configured launch geometry/lifecycle, clipboard behavior and touch/keyboard UX. |
| 0.0.8 | Calendar surface and bounded calendar/weather providers | Real event integration, weather presentation, bounded refresh and idle resource measurements. |

Retain the detailed acceptance targets from those milestones:
- Resource/task surfaces: per-core CPU, RAM/swap, disk, thermal and network
  data; bounded refresh without idle animation; sort/filter and confirmed
  process actions; panel/system launch paths and readable glyphs.
- Music/notifications: track metadata, player selection, 48 px controls,
  bounded history, dismiss/action/confirmed clear-all; battery, brightness,
  network and rapid touch/keyboard dismissal regression checks.
- Terminal/editor/clipboard: configured terminal/editor selection, font
  and geometry, close-on-exit, quick-launch touch targets, paste-on-tap;
  section-header/separator rendering refinements.
- Calendar/weather: today/month navigation, selected-day event list and
  optional khal/ICS integration; bounded HTTP/cache, temperature,
  condition and forecast; re-measure idle refresh overhead.

Use the current reviewed application and matching platform runtime for
physical acceptance, not a newly installed historical 0.0.3 binary.
Record real qualification results, including the 35 MiB combined idle
RSS goal and first-frame latency, rather than inferring them from host tests.

## Release 0.1.0 — operating vertical slice

### What 0.1.0 means

The workspace version and local tag are 0.1.0 (2026-12-06). The tagged
release contains menu dismissal corrections and opt-in hardware feedback;
the changelog explicitly describes it as host-tested. Current main also
contains later browser lifecycle and feature inventory fixes. All six
crates built and the generic host checks passed in the December 17
steward run; this is not a qualified deployment bundle.

The intended vertical slice remains a usable daily touch shell with live
providers, configuration, IPC and independently qualified platform
composition. Device readiness is a separate acceptance goal, not a
property inferred from the 0.1.0 version or tag.

### Upstream blockers (grate GPU driver, informational)

NuraLoumi itself is software-rendered and unaffected, but the SL101
compositor stack benefits from these grate driver fixes being developed in
parallel:

- **Texture pitch alignment** — grate rounds internal texture storage to
  64-byte pitch, causing horizontal distortion in labwc context menus and
  foot terminal when client SHM buffer stride does not match. A
  glTexSubImage2D patch is in progress (sl101_linux task 42959).
- **GR3D multi-context fencing** — grate lacks dma_fence/dma_resv
  integration, so concurrent GR3D contexts (compositor + GPU client)
  corrupt each other. Kernel + Mesa patches are being designed
  (sl101_linux task 2ed89). Required for sway on grate.
- **Sway EGL shim** — wlroots 0.20 attempts EGL_PLATFORM_DEVICE before
  GBM; the device-path failure is a suspected cause of broken Grate fallback.
  On SL101 (2026-11-05), the existing wrapper libEGL.so.1 was **confirmed to
  resolve via LD_LIBRARY_PATH under musl** (ldd), and a read-only ctypes probe
  verified its eglGetProcAddress interception: eglQueryDevicesEXT returns
  EGL_TRUE with zero devices. The older claim that musl cannot load it is
  disproven. This is not yet proof of Sway renderer/DRM startup or correct
  pixels: isolate and test the complete pinned EGL/GBM/wlroots library group
  without taking the active labwc KMS/seat ownership. See
  sl101_linux/docs/sl101-sway-egl-no-upstream-review-20261105.md.
  NuraLoumi's Cairo/wl_shm software path remains unaffected.

These historical platform issues do not invalidate the host-tested 0.1.0 tag. They may affect physical compositor/media qualification; current status and any required platform fixes belong to sl101_linux.

### Milestone detail

The M0–M8 lists describe original design and exit criteria, not a fresh
qualification verdict. Current source includes config validation/migration
and IPC tooling; complete runtime integration and target acceptance must
be evaluated separately.

### M0 — contracts and repository skeleton
- [x] Register project and Git repository.
- [x] Establish six non-overlapping crates.
- [x] Freeze initial cross-crate contracts.
- [x] Establish independent-review agent workflow.
- [x] All six crates build on the generic host (see the steward evidence).

### M1 — semantic core
Deliver `nuraloumi-core`.
- MenuModel/MenuItem/MenuAction with stable IDs.
- Row kinds: action, submenu, checkable, text/status/section/separator.
- Selection/navigation invariants.
- Search/filter and quick-select.
- confirmation flow for destructive actions.
- dark/light design tokens with 48 px touch minimum.
- motion primitives with reduced-motion mode.
- pure deterministic tests and serde fixtures.

Exit: core crate has no GUI/window-system dependency.

### M2 — software renderer
Deliver `nuraloumi-render-cairo`.
- renderer-neutral scene/layout tree.
- Cairo image-surface renderer.
- rounded panels/cards, borders, separators, selected rows.
- icon placeholder/glyph path, title/subtitle/shortcut geometry.
- deterministic hit regions.
- bounded shadow/gradient effects designed for Tegra20.
- PNG fixture renderer for review and CI.
- no X11/XCB dependency.

Exit: a menu fixture renders to a deterministic PNG from the command line.

### M3 — native Wayland backend
Deliver `nuraloumi-wayland`.
- connection/registry/output/seat discovery.
- wl_shm double-buffered surfaces.
- layer-shell anchored panel and popup roles.
- keyboard, pointer and touch events mapped to a small platform-neutral event enum.
- scale/transform awareness.
- configure/resize/damage/commit lifecycle.
- clean shutdown and reconnectable error model.
- no EGL/GLES requirement.

Exit: an example binary opens, paints, receives input, and exits under a normal Wayland compositor.

### M4 — operating shell
Deliver `nuraloumi-shell`.
Initial executable surfaces:
- `nuraloumi-panel`: small top strip with Apps / Network / Audio / Battery / Clock.
- `nuraloumi-menu`: generic menu runner driven by JSON/TOML fixtures.
- launcher sheet with search.
- system sheet with brightness, volume, suspend/restart/power confirmation rows.
- keyboard + touch parity.
- one-menu-at-a-time lifecycle.
- reduced-motion mode.

Exit: both binaries run with fixture providers before hardware providers are available.

### M5 — providers
Deliver `nuraloumi-providers`.
- battery/power from sysfs.
- brightness from sysfs with explicit writable capability.
- network snapshot/action adapter around NetworkManager/nmcli or DBus.
- audio snapshot/action adapter with a minimal backend boundary.
- clock/session providers.
- bounded command runner, timeouts, error/stale states.
- fixture backend for all providers.

Exit: `nuraloumi-probe` emits a stable JSON snapshot and does not mutate state unless explicitly given an action command.

### M6 — extensible configuration schema

Evolve the existing `ShellConfig` (TOML/JSON, XDG discovery) into a
modular per-surface configuration that new binaries inherit without
code changes.

- Shared base config section: panel geometry, theme, reduced motion,
  keybindings — loaded by every surface binary via `load_config_or_default`.
- Per-surface config sections keyed by surface name (`[surface.music]`,
  `[surface.resources]`, `[surface.calendar]`, …). Unknown sections are
  preserved and ignored so third-party surfaces can add their own.
- Typed provider config: refresh intervals, backend selection, command
  overrides (e.g. `terminal = "foot"`, `editor = "nvim"`).
- Quick-launch slot definitions: panel touch targets mapped to surface
  binaries or arbitrary `.desktop` entries.
- Config schema versioning: version field, forward-compatible unknown-key
  policy, clear error on unsupported version.
- `nuraloumi-config validate` subcommand (in xtask or standalone): parse
  and report warnings/errors without launching a surface.
- Serde-based schema with `#[serde(deny_unknown_fields)]` on strict
  sections, `#[serde(flatten)]` on extensible sections.

Exit: a single config.toml drives all surface binaries; adding a new
surface does not require config code changes.

### M7 — IPC socket

External scripts, status bars, and automation tools can push data into
NuraLoumi and query surface state.

- Unix domain socket at `$XDG_RUNTIME_DIR/nuraloumi.sock`.
- Line-delimited JSON protocol (one request, one response per line).
- Commands:
  - `push-item`: inject a temporary menu item into a named surface
    (e.g. a script adds a "Deploy status: OK" row to the panel).
  - `set-status`: update a named status slot in the panel strip.
  - `notify`: emit a notification through the notification provider.
  - `surface-state`: query whether a surface is open, its current
    selection, and provider health.
  - `navigate`: send a semantic navigation/action message to the
    focused surface (open, close, select, scroll).
  - `reload-config`: trigger a config re-read without restarting.
- Bounded: max 64 pushed items, max 4 KiB per message, 1-second
  timeout per request. Pushed items expire after a configurable TTL.
- Auth: socket permission (owner-only by default). No token scheme.
- `nuraloumi-ctl` binary: thin CLI client for the IPC socket.
  `nuraloumi-ctl push-item --surface panel --label "VPN: up" --glyph ""`
  `nuraloumi-ctl notify --summary "Build passed"`

Exit: `nuraloumi-ctl push-item` injects a visible row into a running
panel; `surface-state` returns structured JSON.

### M8 — build and target qualification
Deliver `nuraloumi-xtask`.
- dependency/features audit.
- release build and size report.
- ARMv7 target configuration and no-NEON audit helpers.
- package staging directory.
- host nested-Wayland smoke script.
- SL101 deployment manifest, rollback notes and resource probe integration.
- reproducible fixture screenshots.

Exit: one command produces host release binaries plus an SL101 qualification bundle.

## Release 0.2 — daily-driver surfaces

The tablet becomes a usable daily device with its own personality.

### Surfaces already present in source

- Initial Cairo maps and feed reader binaries, screenshot tool and toast
  surface exist. Qualify offline cache/OPML behavior, capture/preview and
  clipboard integration, and notification rendering/lifecycle on target.
- Optional OSK integration uses an owned wvkbd-mobintl child (not a built-in
  input-method-v2 keyboard). Its fixed argv passes both orientation heights;
  compositor protocol support and physical typing remain to be qualified.

### Infrastructure
- Four-corner touch calibration and rotated output testing.
- On-device RSS/CPU/startup latency measurements across all surfaces.
- Application discovery through `.desktop` entries with icon theme
  lookup and bounded icon caches.
- Suspend/resume recovery for all surfaces and providers.
- NetworkManager, audio, and bluetooth backend hardening.
- Packaging for the Nura userspace (Alpine APK or plain tarball).

## Release 0.3 — polished daily shell

### New surfaces and features
- Launcher favorites exist; refine recent-items behavior and qualify the UX.
- Workspace/window integration and Sway workspace switcher exist in source;
  qualify compositor-specific behavior and remaining window-to-workspace actions.
- Lock/session screen affordances.
- Configurable panel edge exists; qualify geometry on all supported edges.
- Compact file browser and confirmed file operations exist in source;
  qualify open-with, rooted mutation, home/removable-media browsing and
  live interaction. The separate full xdg_toplevel file-manager entrypoint
  remains a fail-closed stub, not a shipping graphical file manager.
- Timer/stopwatch surface exists; qualify actual target interactions.
- Optional GPU-backed compositor operation with identical software fallback.

### Quality
- Accessibility pass: contrast ratios, text scaling, focus visibility.
- Config validation/migration CLI exists; maintain migration fixtures and qualify integration.
- Light and dark themes exist; refine accessibility and verify real rendering.
- Config live-reload via IPC `reload-config` without surface restart.

## Release 0.4 — connectivity and integration (exploratory)
- Bluetooth file transfer surface (obexftp).
- Wi-Fi captive portal detection and browser launch.
- CalDAV/CardDAV sync for calendar and a minimal contacts surface.
- Graphical Emacs (pgtk) or neovim-qt launcher with NuraLoumi-aware
  window placement (preferred geometry, layer-shell adjacency).
- Composable panel widgets: user picks which segments appear via config.
- Plugin/extension contract: third-party surfaces register via a
  manifest and appear in the launcher automatically.
- IPC event subscriptions: external tools subscribe to surface events
  (menu open/close, selection change, provider updates) for scripting.

## Non-goals through 0.4
- replacing labwc/wlroots;
- requiring WebKit/EGL for the recovery shell (the separate NuraBrowser
  WPE engine and chrome are in scope);
- full desktop settings daemon;
- animated blur, shader effects, or EGL-only rendering;
- Phosh/GNOME/Plasma compatibility layers;
- XWayland as a mandatory dependency;
- mandatory GPU acceleration for ordinary browser or shell startup; browser
  streaming media and the separate native player remain in scope.
