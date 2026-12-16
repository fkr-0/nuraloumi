# Native application boundary — verified candidate

Date: 2026-12-02. Actual local combined code revision: 18b12bd3dd99da4958ce909ad51c89e0e62207f5.
Branch: integration/two-project-exit-20261202. Main boundary dc839674 plus E2 8e31a7d (merge 7aca245) and cherry-picked D2 38ef8ea. D2 df8a6e9 stable patch-id matches main f25a10b exactly (b2fb068c5a75db6c572126f3be96f86d2ec715a1), so no duplicate cherry-pick.

## Actual independent native build

x86_64 Linux host, GCC 16.2.1, Meson 1.12.1, system pkg-config /usr/lib/pkgconfig, WPE WebKit and WPEPlatform 2.54.2, json-glib 1.10.8, Rust 1.100.0. Clean isolated checkout; fresh private tmpfs build, HOME, temporary and runtime directories; env -i plus only ordinary toolchain/cache locations, software renderer preferences and build flags. No private SL101 producer artifacts or custom WPE sysroot passed to build; no SL101 checkout required by these commands. This was environment isolation, not a hermetic container or a filesystem-access trace.

Executed Meson setup with --wrap-mode=nodownload, compile -j2 and test: all seven real host targets passed; genuine ELF64 x86-64 browser linked system libWPEWebKit-2.0.so.1. Rust fmt, full workspace build and test --locked --offline, strict clippy --workspace --all-targets --locked --offline -- -D warnings passed. Existing unused workspace.package.repository warning did not fail compilation; at least one existing test ignored. Initial long private TMPDIR caused two Unix-domain socket SUN_LEN fixture failures; both passed on short private scratch rerun, overall exit 0. Host qualification with --no-nested: FIXTURE_HEADLESS=PASS, FIXTURE_PNG=PASS count=2, MENU_HEADLESS=PASS, HOST_QUALIFICATION=PASS. Independent menu JSON verified mode=headless and nonempty reports.

Reproduce from a clean x86-64 worktree with ordinary native WPE >=2.54 development deps, Cairo/Wayland/GLib/json-glib and Rust 1.100.0, Meson/Ninja. Keep temporary Unix socket paths short and use sufficient disk/RAM; no network needed with cached Cargo deps.

    meson setup /tmp/nura-browser-build components/nura-browser-engine --wrap-mode=nodownload
    meson compile -C /tmp/nura-browser-build
    meson test -C /tmp/nura-browser-build --print-errorlogs
    cargo +1.100.0 fmt --all -- --check
    cargo +1.100.0 build --workspace --locked --offline
    cargo +1.100.0 test --workspace --locked --offline
    cargo +1.100.0 clippy --workspace --all-targets --locked --offline -- -D warnings
    WLR_RENDERER=pixman LIBGL_ALWAYS_SOFTWARE=1 cargo +1.100.0 run --offline --locked -p nuraloumi-xtask -- qualify-host --no-nested

## Limits and handoff

The merge retains exact upstream unified-diff patch bytes, which git diff --check reports as context/trailing whitespace including an existing blank EOF in the live-seek patch. Non-patch changed files passed scoped diff check; do not strip patch context or claim a clean full-tree whitespace check. No remote publication. No nested Weston/sway/labwc available in host PATH; headless Cairo is real but not compositor/browser video runtime acceptance. No native ARM, APK/DEB/runtime qualification at combined SHA. C media engine still contains hardwired Grate vendor / named VDE H.264 / capture alignment and platform-root build; generic media exit lane N1 owns portable path and non-regression. P1 owns platform production composition in sl101_linux. CI generic gate not yet hosted. Keep existing SL101-specific producer compatibility until replacement is verified. Full combined ref must be reviewed for outgoing history/private data before authorized publication. Do not equate headless PASS with physical acceptance.
