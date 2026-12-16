# Local worktree reconciliation — 2026-12-16

Task `WTMERGE-NURALOUMI-20261216`, attempt 1. Local-only, no publication or device mutation. Candidate `integration/combined-nuraloumi-20261216` is based on `577d2d734d23a12c2a1e1a1c0dfab076683e95ee`, which contains main `b97f3cef2b9f5b96d10f4a1624bdcca5d2cc0918`. Main was and remains dirty (118 porcelain entries); no checkout, stash, reset or merge was performed there. All archive refs remain intact.

## Dispositions

| Archive / commit | Decision and reason |
| --- | --- |
| `archive/wt-20261216/nuraloumi-425e35d7` (`bc401f53b3b00c2a6d23fc170d2972dada53891b`) | Rejected as written, not silently discarded. The ordinary default launcher would automatically select an UNQUALIFIED candidate on directory presence, replacing the existing regular qualified manifest contract and delegating isolation to an installed launcher. Preserve the archive for a separately selected and qualified experimental route; do not make a local experiment the ordinary default. This is a deliberate scope/qualification choice, not a claim that the commit is malicious. |
| `archive/wt-20261216/nuraloumi-5ac2d391` (`406e4c54d5d984382eb9a343829924ab71ed3a2f`) | Merged at `2506cf4c33bb514179627cf9e55741c5894c5efa`, resolving six conflicts. |
| `2a49df2`, `fc8a524`, `2f1d4d9`, `5bc130f` | Keep newer composed patches 0005/0006/0007 from `21cbd58` (includes paint validation, bounded trace budget and relative header locations). Retain its opt-in 0008 presentation feedback, which the older archive does not have. Merge archive handoff, historical logs and host control fixtures, not a new hardware qualification. |
| `c89e441`, `74bc320`, `c2c39f4`, `43e8ab8` | Engine source already ported by `18cd2bd` from `43e8ab8`; retain integrated active-lite-video selection and marker from the later lite-player work, plus startup readiness and cleanup from `dd9a41f`. Merge C2 sanitizer/event ring/fallback tests, updating only the fixture DOM and navigation call-site assertion to reflect the newer APIs. |
| `81099f2` | Already supplied by `7f8887b`: retain JSON-GLib flags in real WPE host syntax gate. |
| `9311e4b` | Port typed dimension correction and exact producer ABI gate. Renumber its patch to 0009 to avoid conflicting with 0008 feedback. Always select typed caps correction, retain optional diagnostics, update matrix to require both when applicable. Source-profile identity necessarily changes; old producer artifacts do not qualify this new profile. |
| `406e4c5` | Merge direct kernel same-UID check; retain fail-closed invalid credentials/mismatched UID behavior. Move the actual production check into existing private test seam and verify real local socketpair, wrong expected UID and invalid descriptor. No change to socket permissions or ownership policy. No actual cross-PID-namespace runtime test was performed. |

Additional integration repairs:

- `36ccdb6878d75e9343e4021bba6ca4bb1c6822d2`: archived Docker fixture extracts preimages from actual selected profile instead of its stale 000[14567] glob, includes both 0008 and 0009 when selected, runs typed caps test, forbids implicit image pulls.
- `083863d725edf4d39300f0481fe953984055255d`: cherry-pick `acc7ea0be6d32b3247a2cfcd43dc8e153396b78b`. The automatic integration contained `17a686a` which explicitly requires `EngineSession::poll_terminal`, but omitted its adapter. All initial Cargo build/test/clippy runs failed with E0599 at browser.rs:716. Restored the existing adapter and its terminal lifecycle regression tests rather than deleting the monitor or changing test expectations. Activation preimage matched exactly.

## Host qualification

Source candidate `083863d725edf4d39300f0481fe953984055255d`; x86-64, Rust 1.94.1, GCC 16.2.1, Meson 1.12.1, WPE/WebKit 2.54.2, JSON-GLib 1.10.8, GStreamer 1.28.9. No SL101 source or platform artifacts were required for the host application builds. Rust commands used `CARGO_NET_OFFLINE=true CARGO_BUILD_JOBS=2 CARGO_TARGET_DIR=$PWD/target/wtmerge-rust`.

| Exact command | Result |
| --- | --- |
| `cargo build --workspace` | exit 0 after adapter; first run exit 101 E0599 |
| `cargo test --workspace` | exit 0, 739 passed, 0 failed, 1 ignored (compact_fixture_png regenerates a fixture), 55 result groups; first run exit 101 E0599 |
| `cargo clippy --workspace --all-targets -- -D warnings` | exit 0 after adapter; first run exit 101 E0599 |
| `cargo fmt --all -- --check` | exit 0 |
| `meson setup target/wtmerge-native components/nura-browser-engine` | exit 0, actual host WPE 2.54.2 SDK and headless fixture registration |
| `meson compile -C target/wtmerge-native -j 2` | exit 0, native engine linked |
| `meson test -C target/wtmerge-native --no-rebuild --print-errorlogs` | exit 0, 9/9 including control IPC, navigation, cross-lane socket integration, and real headless lite-player fixtures with/without native HLS |
| `python3 scripts/test_wpe_musl_producer_ci.py` | 19/19 |
| `python3 components/nura-browser-engine/tests/test_migration_contract.py` | 7/7 |
| `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest scripts.test_wpe_musl_producer_ci scripts.test_wpe_arm_runner_ci scripts.test_verify_nurabrowser_runtime scripts.test_browser_engine_ci` | exit 0, 50/50 (includes the 19 above) |
| `git apply --numstat patches/wpewebkit-2.54.2/0009-webcodecs-gstreamer-typed-dimensions.patch` | exit 0, valid patch syntax, 24 insertions / 2 deletions |
| `bash -n scripts/ci-build-nurabrowser-wpe-musl.sh` | exit 0 |
| `sh -n scripts/wpe-source-profile.sh` | exit 0 |
| `sh -n scripts/test_nurabrowser_presentation_trace_docker.sh` | exit 0 |
| `python3 scripts/test_webcodecs_gstreamer_dimensions.py target/wtmerge-evidence/patch-snippet` | exit 0, WEBCODECS_TYPED_CAPS_PASS pointer_bits=64. Snippet reconstructed from added and context lines in 0009; actual helper compiled and exercised against host GStreamer. Not an upstream source-application or ARMv7 producer pass. |
| `sh scripts/test_nurabrowser_presentation_trace_docker.sh /home/user/code/nuraloumi/target/wpe-source/wpewebkit-2.54.2.tar.xz` | exit 1, realpath reports missing source archive. Local pinned Docker image exists; no downloads or full upstream rebuild attempted. |
| `git diff --check 577d2d7..HEAD` | exit 0 |

Native Meson ran against the same native source as final candidate (later changes confined to Rust activation and offline replay script). Project's ordinary host build/test/lint gates pass. Full upstream WebKit patch replay, ARMv7 producer `--require-armv7` caps check, live SL101 playback and deployment remain explicitly unqualified. Resume optional replay when the verified archive with SHA256 `f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56` is locally available. No release or performance claims.

Evidence logs retained in managed worktree under `target/wtmerge-evidence/` (including initial failures); native Meson detailed logs under `target/wtmerge-native/meson-logs/`. Patch-derived snippet is retained for reproduction. Initial ORH checkin `6d6ec945-680c-4c65-b978-2bcd83b7cb35`, event feed written (SHA256 `e5357dcc5d62d218d1e3bb16bda314b2f561c70fa80ca809196db7659107a015`).

## Landing

Main is an ancestor of the candidate, but its working tree is not clean. Leave the branch and managed worktree intact. Owner command after preserving/committing their changes and confirming clean main:

```sh
cd /home/user/code/nuraloumi
[ "$(git branch --show-current)" = main ] &&
[ -z "$(git status --porcelain)" ] &&
git merge --ff-only integration/combined-nuraloumi-20261216
```

If main has diverged, fast-forward will safely refuse; reconcile it deliberately and re-run qualification, do not overwrite owner edits.
