# R3 — ordinary WPE lifecycle correction

Task `SL101-DUALHOST-20261216-R3-LIFECYCLE`, attempt 1, relength 0. **Application source and ordinary fixture tests delivered; genuine Wayland lifecycle acceptance BLOCKED.** Candidate `94694cf90328bb69e41c98c8859c1becc1619a68`, branch `fix/nuraloumi-r3-lifecycle-20261216`. Exact base R1 report `ad79857de7c103aec20b3c737ed3e5e2397b18f7`, differing from R1 built `ead53e15c20c1474c3ca8050ad0b4d54286f34cc` only by the R1 report. A3 and I0-APP evidence read; R1 is a settled dependency, not a successful runtime admission. Main `dfa8ec60b62d927c1c090b2c41e6e3f994043697` remains untouched. No device, physical lock, remote action or publication.

## Evidence and scope of correction

Retained platform commit `4e4b0fb0a4c800f43ac011f1df0861185fe6374a` reports successful ordinary headless stop (exit 0) versus older Wayland stop (exit 139); failure occurred with and without control IPC. Observed child identities disappeared in historical samples; exhaustive drain and root cause were not established. Rehashed retained archive `4759ce1f23218218e4f0a673d4d75411659eac4144fce9cb0c3d9d7840a20b1e`. The old stage contained the ARMHF musl loader and 668 files, not a new Debian candidate. Historical result does not establish a causal application or WPE source line. No reenactment or speculative upstream/platform patch performed.

Current application correction is limited to normal APIs. SDK headers for 2.54.2 expose `webkit_web_view_is_loading`, `webkit_web_view_stop_loading`, `webkit_web_view_evaluate_javascript` with `GCancellable`, and its finish function. The application previously removed the probe timer but did not cancel its outstanding evaluation, and relied solely on final reference release to stop unfinished tab navigations. Tab teardown now disconnects navigation callbacks then requests cancellation only for an unfinished load. Engine shutdown cancels outstanding opt-in diagnostic evaluations, treats a cancelled result as normal, disconnects borrowed WPE platform signals before navigation releases its references, and clears borrowed pointers. It leaves WebKit ownership of media, compositor objects and subprocesses intact. There is no new direct termination of WebProcesses, forced window destruction, change to sandbox, fallback, or success criteria. `stop_loading` is not a media-drain API; cancellation request is not proof of completion. The optional probe callback has no engine pointer; actual completion/drain remains unobserved. Explicit per-tab probe cancellation is not claimed. Existing owned-child supervisor and attached-session boundaries unchanged; its fallback forced cleanup is not an ordinary-close acceptance oracle.

The ordinary fixture opens a page, closes a loading tab, closes the remaining browser, restores committed state in a fresh view and completes its load. It checks pending navigation stops and successful restoration; it uses only the existing deterministic fake WebKit type, not a real WebProcess or a site. No hardware and no network.

## Exact tested candidate

All compilation/tests Docker-only, network none, pull never; private outputs, read-only source. Pinned native SDK `sha256:c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2`, WPE/WebKit 2.54.2; pinned Debian ARMHF SDK `sha256:e49eeb1dc3471688085e74af2b612b83c588671a696285f7e8a1b3cdce7ec2d3`, WPE 2.54.0-2. Both SDK package integrity checks exit 0. R1 evidence archive rehashed, exact source and profile contract preserved.

| Gate | Actual result |
|---|---|
| Candidate diff whitespace | PASS |
| Native browser-only setup/compile/test | 0/0/0, 7/7 Meson groups |
| Native sl101-media setup/compile/test | 0/0/0, 7/7 Meson groups |
| Navigation fixture | 11/11 per profile, including new close/relaunch |
| Debian ARMHF browser-only cross build/ELF audit | exit 0, runtime UNQUALIFIED |
| Debian ARMHF sl101-media cross build/ELF audit | exit 0, runtime UNQUALIFIED |
| Rust owned supervisor ordinary ready/stop fixture | 1 pass; 9 filtered; exit 0 |
| Generic x86-64 browser controls headless fixture | exit 0, 2 tabs/2 bookmarks |
| Genuine WPE sandboxed runtime and native graphical close | NOT RUN; I0 normal sandbox environment denied, no new matching supported guest established |
| Actual media drain, native compositor surface release, process/FD/RSS stability, relaunch | NOT OBSERVED |
| New ARMv7 musl producer | NOT BUILT; R1 verified full offline SDK missing |

R1 full Rust workspace (758 pass, 2 ignored), both native profiles and cross-build evidence are historical exact-parent results, not repeated full Rust gates; Rust sources unchanged. The retained full-system guest evidence is for a musl composition, not the current glibc engine; no candidate-compatible full-system guest established. Do not mix ABI artifacts, disable sandbox, or alter host policy to obtain a nominal pass. No old failure replay.

## Handoff to already-designated physical lanes (not dispatch)

Debian-E2E: independently compose exact candidate with its correct existing glibc WPE SDK/runtime and matching profile. Browser-only archive SHA256 `5319d12ebec777162e4c63ffb1818ba37fccdeea2ea5f34a7273413fc4eeefad`, engine `6538be3dfaa3d768a667945c32a843a93e6b45865527e8d8bc943432aca2ddc1`; media archive `0e9f3602aa4f8624a50721ca68a22f5471d0c214b8bd971c019093f9f01287d7`, engine `3ebabb6769227b71f6a2219a945de9333e5eda67f676b6236708d96fb7e151bd`. Both carry their own exact producer-capabilities and unqualified provenance. Cross-build is not runtime admission or deployment authorization.

I1-R1: review same application pin and build a genuine matching musl engine for the existing verified runtime with full offline SDK and closure, not by using the Debian binaries. Retain the R1 producer/profile validation, platform source/ABI receipt checks and existing rollback.

For both independent lanes, use ordinary benign local page startup/load and close/relaunch in the supported native session; compare matched headless and graphical cases where supported, control on/off where applicable, and ordinary media use only in the media profile. Expected successful startup and load before normal close, exit 0 for the browser core (not signal exit or timeout), observed disappearance of owned core/WebProcess/NetworkProcess identities and browser-owned surfaces/socket, stable repeated-cycle resource counts and successful new load. Report ordinary window close, app-owned stop, and restart independently; preserve nonzero exit, timeout, residual process or compositor resource as failure, not a successful forced cleanup. Verify other session processes remain unchanged. Observe actual media/presentation teardown and audio/resource drain separately from navigation cancellation. Do not imply that this patch fixes the historical Wayland failure until those observations hold.

## Retained artifacts

Canonical ignored evidence store `.ws-bridge/evidence/r3-lifecycle-94694cf/r3-lifecycle-evidence.tar.gz`, SHA256 `cecec9000fa5fc8692ba2dba792b64a1cd54eccb13f289154778bd440eb811c4`; fresh extraction verified 36 internal manifest entries. Includes actual source patch, exact source commit, native binaries and test logs, SDK verification, both ARMHF archives and inventories, Rust focused/fixture logs and build recipes. No release receipt or trusted production manifest generated. Exact worktree retained; no successor dispatch or proposal.
