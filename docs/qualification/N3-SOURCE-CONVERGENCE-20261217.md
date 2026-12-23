# N3 — final NuraLoumi source convergence, 2026-12-17

Task `SL101-BASELINE-20261216-N3-APP-INTEGRATION`, attempt 1, relength 0. Local source acceptance only. Canonical clean main at intake and final source comparison: `e2f71726c194e0b39b8b6eec810a30098b01e353` (tree `98f9a4e8cdcc53e501f4eace760c0f26dd9e1619`). Tested source candidate `c1cdb291d41f5ce8f8a9416d3d3ca1059d8c4554` (tree `d397f56800f7120330a3eda8725baf13811618d0`), branch `integration/n3-w8-convergence-20261217`. The report is documentation only. Main remains untouched: owner coordination note 10488 confirms prior landing, not explicit approval to land this new W8 candidate.

## Inclusion / omission / equivalence matrix

| Input | Current disposition and verification |
|---|---|
| 4bbf1e0f | Ancestor of exact main; delegated media-on default retained. |
| bb506f5 / 92b076c | Both ancestors; unified WPE/Soie native chrome, independent backends, linked Wayland and JS0 reference preserved; no duplicate source import. Soie engine/Wayland and browser mod/transport/scene/backend files are byte-equivalent to 92b076c. |
| ead53e1 | Ancestor through Debian merge 37043ab; assembler and verify-ci-artifact byte-equivalent. Producer capabilities and exact observed receipt binding retained. Later main policy supersedes earlier browser-only default and implicit GBM-on media profile. |
| ad79857 | Historical R1 report retained on its source branch; not imported as a current profile or qualification report because its stated default is superseded. No product code in that commit. |
| 94694cf / dc20074 | R3 changed source paths and final report byte-equivalent on main; current lifecycle includes 1e9ba33 and leader-first shutdown 9b3c301, final F1/F2 reports and callback fixtures through 2f37c77/e2f7172. No speculative teardown or old crash replay. |
| f82ea8a | All seven changed paths byte-equivalent on main, including typed battery/AC/charging provider, panel/menu, fixture and qualification report. |
| 24dfbe78 | Equivalent cherry-pick 88b2643, stable patch ID f07df17ec145f71cc106ad31a5852f9328c24946; later activation includes independent Soie additions. Both resource regression tests pass. No resource path extends executable/library search. |
| ae928e6 | Ancestor; archived worktree dispositions preserved, including typed dimension patch and 406e4c5 same-UID check. No stale unqualified launcher revival or wholesale archive replay. |
| Debian deployment 1e9ba33b / integration/debian-r1-f1-20261217 37043ab | Both ancestors of main, merged via ab7e862; actual deployment app source retained; no physical deployment redo. |
| W8 313db4ae2539e48f58fe4c0fa5e08b9deef1c97f | Completed source correction reviewed against final W8/F1 checkpoints and platform matrix facbbb68. Integrate exact audit and three W8 fixtures via a single conflict resolution at c1cdb29. Current main receipt/producer inventory/static dependency closure unchanged. W8 physical evidence and runtime receipts not imported or promoted. |

Only `scripts/verify_nurabrowser_runtime.py` and `scripts/test_verify_nurabrowser_runtime.py` differ from main in tested source. All Rust, native C, Soie, packaging, workflows, patches and producer profiles byte-identical. No changes to the platform repository. The W8 diagnostic `audit_elf` retains mapped code/data/unknown evidence and bounded spooling. The strict production `inspect_elf` must return the actual dependency set (not the W8 report dictionary), rejects known incompatibility and raises CoverageUnknown for gaps; CoverageUnknown is a ValueError subtype to retain existing caller error handling while the standalone CLI reports UNKNOWN/exit 2. Current verify_needed_closure, receipt schema, required roles, inventory hashes and profile rules are unchanged. This also replaces the old over-escaped dependency extraction with W8's actual parsed needed list. No unknown audit is admitted as PASS. Two adapter tests failed before adaptation (dict vs set; incompatible exception contract), then both passed. Missing dependency, unknown, and proven incompatible tests run through current production adapter with private fixture data; no real runtime receipt manufactured.

## Matched Docker verification

Both source pins tested read-only, `--pull never --network none`, private N3 target/registry, Rust 1.94.1 and SDK `sha256:c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2`. Baseline native profiles compiled against actual WPE 2.54.2; candidate re-ran the exact native binaries because native sources were byte-identical. Same private Rust target reused sequentially, with actual cargo test/fmt/clippy executions for both.

| Gate | Main e2f71726 | Candidate c1cdb29 |
|---|---:|---:|
| Rust fmt | exit 0 | exit 0 |
| Rust workspace locked/offline | 766 pass, 0 fail, 2 ignored, 55 groups | same |
| Strict all-target workspace Clippy | exit 0 | exit 0 |
| Generic headless browser fixture | exit 0 | exit 0 |
| Native WPE browser-only | setup/compile/test exit 0; 7/7 | 7/7 rerun |
| Native WPE sl101-media | setup/compile/test exit 0; 7/7 | 7/7 rerun |
| Producer/consumer/packaging Python, matched retry SDK | 123 pass, 1 skip (124 collected) | 128 pass, 1 skip (129 collected) |
| Soie build-contract fixture | 1/1 | 1/1 |
| Soie/activation and battery Rust fixtures | pass within workspace | pass within workspace |
| W8 adapter new regressions | not present | red 2 failures then green 2/2 |
| Source whitespace | unchanged baseline | git diff --check exit 0 |

Initial producer run in native SDK failed only importing PyYAML (118 tests collected, 1 import error, 3 skips). Retried both pins in existing local `sha256:429c79fbe56964f8048465bcdd1d1c53668da9a760fc35a60bab20bcd4716618` with PyYAML 6.0.2 and zstd, no installs or downloads. One optional genuine sealed Soie input-store case skipped on both. Rust ignored real Soie owned relaunch requires actual installation and isolated Wayland; no genuine graphical session claimed. No full Soie/WPE physical lifecycle, new ARMv7 producer rebuild or W8 250-ELF payload re-audit attempted.

## Profile contract and N4 handoff

Observed candidate plans: default sl101-media / media ON / GBM OFF, exit 0; explicit GBM ON with media, exit 0; explicitly allowed browser-only / media OFF / GBM OFF, exit 0; browser-only without diagnostic consent, exit 2; browser-only plus GBM, exit 2. Musl no-video artifacts remain distinctly named, diagnostic-only and non-promotable; normal producer intake rejects them. Debian cross profile is a policy on the fixed WPE 2.54.0-2 SDK, whose linked GStreamer/GL/GBM/DRM dependencies remain present even for browser-only. No claim of media-free Debian libraries. Generic system engine retains upstream settings. Actual GBM pixel evidence absent; opt-in is not qualification.

N4 owns expensive dual-ABI builds. Candidate source pin c1cdb29 changes only verifier/tests, but producer source SHA is still an exact identity: do not relabel an already built e2f71726 artifact as c1cdb29. Coordinate approved pin with N4, preserve prior artifacts, and require matching source/ABI/profile/receipt before composition. Current WPE and Soie shared chrome remains independent; no decoder unification.

Final WPE F3 checkpoint: actual matched physical cycles 0/30, full compatible SDK runtime/handoff absent, no ordinary real pixel or process/resource acceptance; .106 route failure and remote postflight unknown. Final Debian F5: archived ARMHF root still UNQUALIFIED, no explicit exclusive handoff, ordinary sandbox/runtime/maps, moving pixels/audio/lifecycle/rollback unqualified. W8 parent/F1: prior 653-file seal, 39 loader checks and 58 no findings/192 unknown/0 reported incompatibilities are historical offline evidence, not proof of compatibility or physical acceptance. No hardware/device access, no crash/exploit reproduction, no safety bypass, no secrets, no deployment, publication or push. No new performance or media qualification claim. No successors.

## Retained evidence

Canonical ignored archive `.ws-bridge/evidence/n3-source-convergence-c1cdb29/n3-evidence.tar.gz`, SHA256 `a9ebb933c3e03fcf982d97308a74ff5dc1b485de82f81bd0c4017adda762ae5c`; fresh extraction verified all 31 internal manifest entries. Includes exact source patch/pins, commands, baseline initial producer failure, matched results, both profile plans/native and Rust logs, W8 adapter red/green. ORH start exit 0, checkin/event `20bb2089-0856-4bc9-9fb4-791894fe573f`, matching project/task/phase verified in local feed. External delivery unknown. Worktrees and peer evidence retained; N3 disposable private registry/target may be removed after seal verification. Report-only commit does not change tested source behavior.
