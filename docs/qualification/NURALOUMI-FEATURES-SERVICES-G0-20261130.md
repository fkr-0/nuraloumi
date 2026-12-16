# Features & Services — G0 verification

Canonical OCP: NURALOUMI-20261130-NURALOUMI-FEATURES-SERVICES-STATUS-G0-20261130-094D3C

## Source and scope

- `crates/nuraloumi-shell/src/feature_status.rs`: typed four-axis evidence,
  bounded, on-demand read-only process/binary observations.
- `crates/nuraloumi-shell/src/lib.rs`: sixth tab, stable status IDs and
  non-actionable menu rows, fixture tests.
- `crates/nuraloumi-shell/src/bin/{panel,menu}.rs`: refresh only when tab
  selected; no periodic process scan or subprocess from the renderer.
- No deployment, startup service modification, Sway/WayVNC change or device write.

## Interpretation

Columns are independent: Installed, Enabled, Running, Hardware. `unknown`
is never a PASS. The runtime currently has no authoritative service
configuration reader; **Enabled always reports unknown** on a live target.
Fixtures can explicitly assert enabled/disabled states for regression tests.
Hardware qualification remains unknown until a physical SL101 test records
correct polarity, notifications and observer behavior.

Installed checks only `/usr/bin` and `/usr/local/bin`, so a binary elsewhere
can be reported absent. Running scans up to 4096 entries of `/proc`, using
`cmdline` executable basename; inaccessible or truncated process scans
must not be treated as proof of physical absence. The current four rows are
slider observer, hardware observer, optional wvkbd, and mako. Other optional
components are omitted until grounded signal paths exist.

## Reproduce on host

    cargo test -p nuraloumi-shell --locked --offline
    cargo fmt --check
    cargo clippy -p nuraloumi-shell --all-targets --locked --offline -- -D warnings

Positive fixture: installed slider but disabled/not running with hardware
unknown; running notification daemon with hardware unknown. Falsifying
negative: absent keyboard binary and unknown running state, unknown
initial snapshot, and read-only rows without actions.

## Later physical SL101 acceptance (not executed in G0)

1. Record installed shell package version and exact observer executable paths.
2. Read service/autostart configuration without changing it; compare
   observation with `Enabled: unknown` until explicit signal support exists.
3. Read `/proc` on the tablet and compare process names and running status.
4. Open Launcher → More → Settings → Features & Services and verify all rows
   are reachable by touch and slider keyboard, minimum 48 logical px.
5. With owner present, independently qualify slider open/close event polarity,
   actual notification delivery and hardware-button effects. Preserve unknown
   qualification until such an exercise succeeds.
