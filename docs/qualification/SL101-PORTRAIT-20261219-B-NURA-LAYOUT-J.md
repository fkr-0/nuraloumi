# Portrait shell layout — local qualification

Task `SL101-PORTRAIT-20261219-B-NURA-LAYOUT-J`, attempt 1 (2026-12-22).
Application-only lane; no device access, deployment or publication.

## Source and changed behavior

The predecessor task `NURALOUMI-PORTRAIT-LAYOUT-20261218-A` was recorded
blocked without a checkpoint, but current main already included responsive
transient menus at `21363dc7da7a4ea9c1e611bb619dc3a29cc1f8a6`. This lane
builds on that exact commit in an isolated managed worktree. Source candidate:
`4a51ff9a3328afb510e8a99d1cb01c6702c141f6` (local branch
`portrait-layout-20261222-j`). Canonical main and its dirty owner paths were
not edited or integrated by this lane.

- Retain compositor-owned logical transforms and existing physical-to-logical
  touch mapping. Responsive transient menu fixtures include 800x1280.
- Panel: the horizontal strip narrows with the compositor; configured panel
  edge stays authoritative, including bottom and side choices. Top is not
  forcibly relocated. All four edges, including the optional OSK affordance,
  have bounded 48px primary targets at both orientations. Rotation cancels
  stored panel presses and dismisses pre-rotation transient menus.
- Standalone browser and image viewer request bounded, taller portrait layer
  sizes in place and preserve application state. Compositor Configure remains
  the rendering authority; stale presses and scroll drags across geometry
  changes are invalidated. Browser grid and actual Cairo scene are tested at
  both logical dimensions. Viewer close buttons are painted at 48px.
- Notification swipe state is cancelled on changed Configure geometry; the
  threshold uses the current logical row width. OSK passes the same configured
  height for both wvkbd orientation arguments and reuses its owned child.

## Executed generic gates

Source mounted in local Docker image
`nuraloumi-merge-host:b4dfd41a` (sha256
`c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2`);
Rust 1.94.1, network none, only task-local mutable Cargo registry/target.

| Command (inside Docker) | Result |
| --- | --- |
| cargo fmt --all -- --check | PASS |
| cargo test --offline --locked --workspace | 779 passed; 0 failed; 2 ignored |
| cargo build --offline --locked --workspace | PASS |
| cargo clippy --offline --locked --workspace --all-targets -- -D warnings | PASS |
| cargo run --offline --locked -p nuraloumi-render-cairo --example render_fixtures -- OUT 800 1280 | PASS; launcher and system PNGs 800x1280 |
| same example with OUT 1280 800 | PASS; launcher and system PNGs 1280x800 |
| git diff --check | PASS |

The initial test compilation exposed a misplaced test definition; it was
corrected, and the complete unweakened final gates were executed again. Logs
are retained including the initial failure. These are synthetic Cairo/layout
and resize-state assertions, not a sensor sample, a physical touch receipt, or
a live compositor transform command.

## ARMv7 local candidate

Established `scripts/build-sl101-armv7.sh` in the local, network-disabled
Docker image `sl101-nura-recovery-builder:20261217-f1` (sha256
`87571c3bb23498c9f11c99976d9b045448cea24661123b0f18b0c9339521a336`),
Rust 1.94.1, Clang/LLVM 19.1.7. Reused the retained signed-package-derived
musl SDK `b2659d2d9e9da28494d63e860a84b0f77ee94ab88a7df51a33cb03e994ac27e6`
(`sysroot.tar`, SDK package manifest and producer log all checksum-verified).
Task-local sysroot/pkg-config directory, offline Cargo and target. No
`--prepare`, network fetch, device operation or shared-cache mutation.

- Producer `SL101_CROSS_BUILD=PASS`, 30/30 exact declared runtime binaries;
  every binary passed the existing ELF/decoded ISA gate (ELF32 ARM,
  VFPv3-D16, no detected NEON, D16–D31, or hardware divide).
- Additional readelf checks: 30/30 hard-float ABI, VFP register calling
  convention, `/lib/ld-musl-armhf.so.1` interpreter.
- Network-disabled ARMv7 Docker emulator with retained SDK loader/libraries:
  30/30 loader lists, panel/menu/browser/viewer/notifications --help,
  panel fixture system view, browser fixture/headless, viewer PNG fixture
  PASS. This is emulation, not Tegra20 execution or actual media playback.
- Producer binary SHA-256 values match staging and a re-extraction of the
  saved CAS archive (30/30). Candidate is application-only, not a complete
  composed WPE/media release or Ansible/device qualification.

## Retained CAS identities (under sl101_linux/work/artifacts/sha256)

| SHA-256 | Archive |
| --- | --- |
| `cfcd40a6a88d54ce0ae17a27138d941a8d3c91099b32a85d2feeb558947a5fe3` | portrait-j-armv7-musl-candidate.tar.gz (30 bins, manifest, ELF/loader/smoke/build evidence) |
| `4ad590d3a9b34f30af46dda97ec3c9db2a92f155992643a59aa14ef910989009` | portrait-j-host-evidence.tar.gz (generic logs and four PNGs) |
| `eb7543419b26fe998000d8756d2bcf1d9e091fffeba0a1a47f1db1ce21b59d82` | portrait-j-host-primary-binaries.tar.gz (five verified x86-64 application binaries) |

All three archives were rehashed at the canonical CAS path; the ARM archive
was also extracted and all 30 embedded binary hashes rechecked. Only the
lane's disposable target/SDK/Cargo copies were removed; the worktree and
small raw logs remain.

## Integration boundary

SL101 integrator must review overlap with the dirty owner panel and backend
changes, compose the exact application candidate with the compatible existing
platform/browser/media runtime, then perform the separately authorized
portrait rotation Ansible check/apply/idempotence/rollback and commanded
normal/90/270/normal readbacks under the existing device/graphics locks.
Only real observed closed-slider sensor vectors and physical touch/pixel
and playback checks can qualify the automatic rotation and live session.
No device or shared runtime change was performed in this lane. No successor
proposed (relength 0).
