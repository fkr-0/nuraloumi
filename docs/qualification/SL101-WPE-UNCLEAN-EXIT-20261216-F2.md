# SL101 WPE F2 — merged lifecycle repair and generated-instruction evidence gap

Task SL101-WPE-UNCLEAN-EXIT-20261216-F1-F1, operator attempt 1 (F2 work
title). Canonical project /home/user/code/nuraloumi; isolated worktree
nuraloumi-e1d806c6, branch fix/wpe-lifecycle-f2-20261217, based on Debian R1
merge 37043abec441b3ad62f54f6b30d384005810b552. Status: source regression
repaired, ARMHF SDK loader closure measured; physical product gate blocked.
No deployment, publication, global configuration change or main mutation.

## Actual source regression and repair

The Debian R1 merge did not contain the parent leader-first shutdown change
f1a37d3390e0dc3611ea7f53bf628b19ab2157cb. Diff of the supervisor showed
group-first SIGTERM restored, and the helper-drain and escalation/restart
tests absent. The native R3 navigation cancellation source is retained in
the R1 merge; do not confuse that correction with the Rust supervisor.

Commit 9b3c301fc3827bbc2f85c4028132fc4ef18e2eeb restores the exact reviewed
parent drain algorithm and regression tests; merged child_pid and all
unrelated R1 integration changes remain. It does not patch Mesa, LLVM,
WebKit or CPU feature selection without causal evidence.

Docker amd64 image c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2,
Rust 1.94.1, network none, local registry read-only.
- Red: isolated exact-source test restored on original merge, helper
  terminated before drain, exit code 42, Cargo exit 101.
- Green: isolated 11/11 supervisor tests, excluding real browser CLI test.
  The initial standalone dependency resolution without workspace lock
  failed because serde 1.0.229 is yanked; reused original lock, then removed
  only the CLI test from the disposable copy because it needs the actual
  product binary. Both initial setup errors retained.
- Real merged Cargo test: fmt all PASS, locked/offline
  nuraloumi-shell browser_supervisor_lifecycle 12/12 incl CLI PASS.
- Targeted clippy locked/offline -D warnings PASS; git diff --check PASS.
  Full merged workspace test suite not rerun here. These are host tests,
  not physical WPE playback or process-lifecycle cycles.

## Generated instruction: what is and is not known

F1 report b74c2b4b0c794e6db3fa1cd0d60fce9551e89d44 and retained trace
debian-map.trace lines 7224–7229: thread 2614 allocated anonymous RW
4096 bytes at 0xb1ddc000, changed to RX, SIGILL ILL_ILLOPC at 0xb1ddc944
(offset 0x944). Other process observations are not interchangeable.
Stock Cog/WPE 2.48.3 default and repeated default crashed; per-process
softpipe headless loaded. JSC_useJIT=0 attempt still crashed, but actual
child setting was not proven. Prior physical OOM counters stayed zero.

Reviewed retained Mesa 25.0.7 source in sl101_linux
work/sl101-cog-wpe-20261003/glibc-build/mesa-25.0.7:
src/gallium/auxiliary/target-helpers/inline_sw_helper.h selects llvmpipe
before softpipe if both compiled and no explicit override;
src/gallium/auxiliary/gallivm/lp_bld_misc.cpp obtains LLVM host CPU features
on ARM, sets MAttrs and MCPU, then creates MCJIT. This is a plausible
graphics code-generation path consistent with F1's Mesa/LLVM mapping and
softpipe A/B/A, not proof the deployed process used that exact generator.
Neither instruction bytes, execution mode, backtrace nor runtime target
features are in the trace. No exact instruction or generator assertion.

On an available target, retain normal sandbox and use supported
debugger/crash diagnostics, ideally first on the minimal stock reproducer
or a standalone same-Mesa renderer control. Correlate fault PC, instruction
bytes/disassembly, ARM/Thumb mode, stack or emitted-code range and actual
CPU features to the same process/run. Test per-process default/softpipe
and verify any JSC option in the child. If supported by the exact build,
Gallivm assembly and MCPU/MAttrs diagnostics can complement the crash
evidence. Fix only an observed incompatibility, and rerun matched
product with independent visual evidence. Do not equate any static ELF
audit or the absence of a stock headless crash with product acceptance.

## Matched engine build and concrete runtime dependency gap

Docker ARMHF SDK nuraloumi-browser-engine-ci:069749-2
sha256:e49eeb1dc3471688085e74af2b612b83c588671a696285f7e8a1b3cdce7ec2d3.
Built merged C core with CI_WPE_PROFILE=sl101-media using
sh /src/scripts/build-armhf.sh / /out/armhf-build. The script is tracked
100644; direct invocation initially exited 126, ordinary shell invocation
succeeded. No repository mode change. Header, compile and core ELF gates
PASS. Core SHA256:
0d95f00560c2e53c1d69957e86f9701923765140308f55f491b090bee40cc632.

Actual QEMU ARM cortex-a9, NEON and VFP-D32 off, SDK armhf glibc loader
--list returned 0 for core and all three WPE process helpers, with SDK
glibc 2.43-7, WPE2.54.0-2, GStreamer 1.28.8-1 and ICU78.3-2 resolved.
The loader and libc hashes and process ELF identities are retained.
This is loader listing inside Docker, not execution of pages or media,
not a complete deployable root. All WPE helpers have absolute
/lib/ld-linux-armhf.so.3 interpreter. The earlier Debian profile used
host glibc 2.41 and lacked libicudata.so.78; simply setting library path
does not close the independently launched helpers. SDK has amd64 bwrap
and xdg-dbus-proxy only, and ARMHF GST plugin directory contains just
libgstcoreelements.so and libgstcoretracers.so. ARMHF sandbox helpers,
media plugins/scanner and complete matching private runtime/graphics
closure must be supplied and tested by the platform owner. Do not upgrade
host ABI or weaken the sandbox. No speculative partial deployment.

## Physical coordination and acceptance

F1 released .100 in note 10473 (23:20:51Z). F2 explicitly ceded priority
to Debian R1 F1-F1, note 3e8688b6-e8fc-4a05-b62d-775d36a8a520.
Its canonical .100 claim 1c0f01c9-a04a-4f7e-8f58-f610fd4c9b32 was still
active at last observation. That worker's current checkpoint reports
direct Soie WebM visible paint on actual LVDS, not WPE or HLS, with
merged app ARMHF work in progress. Sent source repair and SDK closure
notes 7df08d4f-4581-4815-9210-62b50600f913 and
e6952d0e-f79b-4b93-a108-8c3b1d061521. No new handoff received.
Independent device-runner R1-F1 checkpoint confirmed .106 strict SSH
exit255 No route to host and released its claim; remote state remains
unknown. Do not force claims or repeat the failed access unnecessarily.

No physical operations by F2. Actual matched WPE start/load/play/normal
close cycles 0/30, independent visible media unmeasured, normal-close
exits/zombies/stable RSS/TERM/forced-kill recovery unmeasured. Stock
observations and Soie results cannot substitute. Existing desktop,
rollback and device owners undisturbed.

Resume on explicit .100 handoff with compatible complete media runtime
and current product build including 9b3c301 (or equivalent reviewed fix),
or .106 only after route and remote postflight recovery and suitable
matched musl runtime. Acquire exclusive canonical claim and both existing
graphics/qualification lock inodes; verify rollback and baseline.
Use the normal product activation, real visible playback captures with
changing video ROI separate from media counters, then 30 independent
start/load/play/normal-close cycles, zero unexpected exits/remaining
zombies, bounded stable RSS, and TERM/forced-kill recovery. Preserve logs,
artifact/engine identity and restore baseline if needed. No self-dispatch.

## Retention

Retained private worktree local-state/wpe-lifecycle-f2:
red.log, green.log, red-resolver.log, red-fixture-cli-compile.log,
merged-docker.log, merged-clippy.log, armhf-direct-not-executable.log,
armhf-merged-loader.log, armhf-helper-loader.log, armhf-build/ and
standalone fixture with exact source copies. Original parent worktrees
and evidence unchanged. ORH start checkin/local event
a0479fc9-177f-4bde-88ff-228fe818366f verified canonical task/root/phase;
finish receipt in terminal checkpoint. External event delivery unknown.
