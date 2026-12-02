# WPE 2.54.2 downstream reintegration — 2026-12-02

Implementation commit: 4839e9291af09285dbe4403804125c00aecc8ec8.
Branch: ocp/nuraloumi-wpe-fix-reintegration-20261202.
Producer base: 7640e0a9db633fc1f0aed4c6787cfe29550b7fc7.
Upstream candidate evidence: 9242c42197bdd275aa59122a9cf7ddf876145244.
Exact release archive SHA256:
f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56.
New bootstrap SHA256:
cc170363f1f7a75492844904d966cdb26201bd6e1d28e5b15ad95b35362485a9.

## Scope and compatibility

Use the real producer's guarded patch script, not upstream-main patches
applied blindly to an older release. Candidate 0001 tightens initial/returned
configuration bounds, 0002 was already implemented and retained (including
the existing null extension string guard), 0003 adds the data pointer check,
0004 adds the GPU process nullable display guard (the existing WebProcess
guard additionally checks the sharing context), 0005 replaces extension
aliasing with independent MESA/EXT and KHR/core entrypoint negotiation,
0006 checks both token boundaries, 0007 replaces GstGL wrapper validation
and uses the conditional EGL include. Existing platform-specific GBM
factory rejection/crash-to-null, DRM node fallback and GBM pbuffer policies
remain unchanged as intentional pending work, not endorsed as qualified.
The release GBM factory's existing return-null policy differs from the
generic upstream candidate's selected-path abort; preserve it here.

Published producer and local combined integration commit 18b12bd3dd99da4958ce909ad51c89e0e62207f5
have byte-identical old bootstrap SHA256
9db41696ea41b07f774a0b7dbe1f0cc2e38accb51e722ec57a2decfffe547fc6.
They are divergent histories, not a proven ancestor relation. Transfer this
small reviewed implementation commit into the eventual integration branch
with a normal checked cherry-pick or merge; do not overwrite the dirty shared
checkout or claim the combined integration commit already contains it.

## Verification executed

| Test | Result |
|---|---|
| Patcher unittest suite (incl. fail-closed source drift) | 21/21 |
| Real archive bootstrap apply and idempotence | APPLIED, ALREADY_APPLIED |
| All depth/live/JIT profile combinations (000–111) | 8/8; 28 upstream members checked |
| Generated release EGL config actual extracted body | 10/10 |
| Generated release EGL display actual extracted functions | 4/4 |
| Generated release Wayland direct callback | 9/9 |
| Generated release Wayland real v4 wire | 4/4 |
| Generated release extension matcher | 14/14 |
| Generated release GBM negotiation + token boundary | 15/15 |
| Generated release GstGL lifecycle injection | 16/16 |
| Generated release native software GstGL/EGL (--epoxy) | 3/3 |
| Git diff check | PASS |

The profile replay is source-only; checks plan/apply equality, exact changed
paths, JIT default unchanged, diagnostic repaint switches and reapplication
rejection. Receipt SHA256:
35e6f023566a988b62b271f38efa5ac753aee20eeae87cb6c8ff5d7d7b1a6671.
The actual archive was streamed, not a full tree checkout. The regression
harnesses come from the upstream preparation evidence commit. GBM negotiation
harness was adapted in scratch: use mock validated sharing context/display,
software=false and expectedTerminal=false for selected-path faults to reflect
the existing downstream factory policy; actual generated C++ body and matcher
unchanged. This is not a native GBM/fallback proof. The GPUProcess change
passes the patcher source-guard test but full combined process harness/native
WebKit build is not executed. Native GstGL control uses explicit Mesa ICD and
device-isolated bubblewrap, actual GObject ownership and two software EGL
contexts; no physical GPU or media pipeline. Preserve these distinctions.

Scratch receipts (local only):
/tmp/nuraloumi-wpe-reintegration.nRxoxE/profile-replay.json and test logs,
test-release-gbm-negotiation.py. Existing upstream evidence/replay harnesses
are retained on the upstream-preparation branch. Reproduce patch application
using the pinned release archive and the producer script; run existing
test_patch_wpe_egl_bootstrap.py and the candidate harnesses against the
generated source, with the downstream-specific GBM adapter noted above.

## Remaining gate

Independent review required by project workflow. Full native WPE/GTK build,
ARMv7 producer and runtime qualification, generic application gate, actual
renderer transport, and deployment remain outstanding. No remote push,
CI trigger, release, target hardware access or changes to shared main.
Remaining work is three independent downstream problem lanes: factory
failure/renderer fallback contract, DRM identity and permission policy, and
GBM pbuffer/context lifetime. Each works on separate proposal paths and
isolated branches, not concurrently on the shared producer patcher.
