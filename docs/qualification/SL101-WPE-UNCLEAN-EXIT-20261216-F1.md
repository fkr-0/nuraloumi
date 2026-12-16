# SL101 WPE unclean exit F1 — physical diagnosis, 2026-12-17 CET

Task SL101-WPE-UNCLEAN-EXIT-20261216-F1, operator attempt 1. Outcome: blocked full product acceptance; physical signal identified and a stock-renderer discriminator established. Parent report SL101-WPE-UNCLEAN-EXIT-20261216.md and parent retained logs reviewed. Canonical project /home/user/code/nuraloumi; isolated worktree /home/user/.ws-bridge/worktrees/nuraloumi-fccd2998, branch fix/wpe-lifecycle-f1-20261217, base f1a37d3390e0dc3611ea7f53bf628b19ab2157cb. No publication or main mutation by this worker.

## Independent source correction

- 410b2e54f0dd74557184c8e5ad049dca0241af49 integrates the reviewed R3 callback order and cancellation change on the current main base, without unrelated divergent implementation changes.
- d21e6cb9ae68f76ce7557502f6dfd5eb37d8ad96 corrects the stale source-contract test to require the actual cancellable and shutdown order.
- Red: navigation regression alone on parent exited 134, closing navigation remained loading. Green: 11/11 native navigation tests.
- Native Docker Meson 7/7 suites after mounting the complete repository read-only and correcting the migration assertion. Initial native run 6/7 had an incomplete source mount and stale expectation of NULL cancellable; lite-player fixtures explicitly disabled. No physical qualification inferred from these tests.
- Docker native image sha256:c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2. ARMHF glibc image sha256:e49eeb1dc3471688085e74af2b612b83c588671a696285f7e8a1b3cdce7ec2d3, WPE SDK 2.54.0-2, VFPv3-D16/no NEON. Existing local images, no network/pull. Static ARMHF ELF audit passed, core sha256 d01df7d18486437cb1ee64030252dfca49090873b1927a06240501b6d9d05cf7. Later test-only commit does not change compiled source. No matching musl SDK build attempted. Parent 750 host tests and 30 synthetic cycles not repeated or counted as physical.
- Offline archived ELF audit exit 137 was parent-reproduced Docker OOM. It is not the physical renderer fault.

## Device access and evidence

Debian .100 deployment terminal report 9f2486aff954f468952c327495ea5f7d4f4cc75f released both device locks and claim. HLS lane coordinated not to compete (note 95593510-7d17-4142-931c-06fb9894de2a). Acquired path claim 67688ac3-4a76-4e34-a898-12a5556414e6. Strict known-host SSH. Boot ce2e6567-72d5-4ce1-a73b-e99cfd8626ca; kernel 7.0.1-postmarketos-grate-dmavde1. All device test shells held existing graphics and qualification lock FDs on /run/user/1000/sl101-graphics.lock (inode 79) and /run/lock/sl101-debian-input-20261109.lock (inode 6). No package, service, desktop, kernel or global environment modifications. Existing desktop and rollback retained.

Installed stock Cog 0.18.4-1, WPE2.48.3-1, libc 2.41-12+deb13u4, GStreamer 1.26.2-2, ICU76. Current 2.54.0-2 runtime needs libc >=2.43, GStreamer >=1.27.50, ICU78; preceding deployment's private stage failed loader closure (libicudata.so.78 absent). No incompatible candidate activated.

Physical stock headless benign image-free page repeatedly crashed untraced and traced. WPEWebProcess PID 2481 thread 2494 SIGILL ILL_ILLOPC addr 0xb1c7d944, bwrap wait SIGILL status 132. Outer probe deadline exit124 is not normal close. Mapping trace second WebProcess PID2596 thread2614: mmap2 anonymous 4096 bytes RW at 0xb1ddc000; mprotect RX; SIGILL ILL_ILLOPC at 0xb1ddc944, offset 0x944. This is generated executable memory, not proof of an ICU fault or a static library instruction. Different process mappings must not be conflated. Mesa EGL, libgallium 25.0.7 and libLLVM19.1 were loaded. No exact instruction bytes, stack trace or generator confirmed. strace available, no gdb/coredumpctl/readelf, core limit 0, journal visibility restricted. No privilege changes.

Observed cgroup memory.events all zero including oom/oom_kill, global oom_kill remained zero; sample MemAvailable 898280 kB before and 864620 after initial tests. Shared session scope peak 263294976 bytes, not browser-only memory. RSS samples retained. Physical SIGILL is independent of prior Docker OOM.

## Matched stock renderer control

- Default 12s headless: repeated renderer crashes.
- JSC_useJIT=0 headless 16s: repeated crashes (child option effectiveness not independently verified).
- GALLIUM_DRIVER=softpipe headless 12s: one load, no crash.
- Repeated default 12s: crashes returned.
- Leading working explanation is incompatible graphics-generated instruction, likely Mesa/LLVM path; exact opcode and generator remain unverified. No global renderer change.

Wayland ordinary stock Cog with per-process GALLIUM_DRIVER=softpipe, existing wayland-1/Sway socket, --webprocess-failure=exit. Private loopback HTTP served existing 320x180 h264 15fps no-audio 17.266667s fixture SHA256 739166dff0e83875713c18e59f80120f12371a78883565db928f28f75bce8247. No external publication. First ~12s probe loaded page but marks remained t=0 ready=0 total=0; compositor closed exact owned con_id 8 and Cog exit0. Immediate bwrap zombie/exit transient disappeared in later sample. One pre-playback window screenshot retained, not used as playback proof. Second probe explicit play(): local media GET succeeded, readyState=4, paused=false, error=0, t advanced to 5.376578706, totalVideoFrames=81 but requestVideoFrameCallback count=1. Normal exact owned con_id 9 close exit0. WebProcess RSS sample 254868 kB; no stable repeated-cycle RSS established. WPE warnings missing FDK AAC, GL video sink dependencies, audio connection; fixture itself has no audio. Browser counters not equivalent to unique visible frames. No continuous presentation proven. No matched-product TERM/forced-kill recovery; zero of 30 qualifying product cycles. Two stock normal closures only.

Final postflight 23:20:35Z: original Sway 371, panel 398, Soie 497 (also swaybg389/swaybar395) unchanged, no Cog/WPE/bwrap or zombie lines, oom_kill=0, MemAvailable893796 kB. Own .100 path claim released; physical lock FDs closed; graphics coordination handoff 3d63ee64-789d-43e3-8029-31cb3b3106b2. Private scratch retained for evidence: ~/.local/state/wpe-f1-cog.cvWOoG, wpe-f1-isa.pWwuF0, wpe-f1-softpipe.azpGEG. No running probe server/renderer.

Nura .106: after parent path claim expired and no other owner, acquired own read-only path claim 584abcc2-cc4c-4cb9-bb7e-666cf4013b5f. Strict SSH connectivity/postflight returned 255 No route to host. No remote commands executed, parent scratch and physical lock state unresolved. Own claim released. Do not force stale claims or infer remote cleanup from connectivity failure.

## Retention and next action

Raw evidence and build artifacts in isolated worktree local-state/wpe-lifecycle-f1/: navigation-red.log, navigation-green.log, native-build-test.log, native-build-full.log, armhf-build.log, armhf-elf.txt, armhf-build/, debian-preflight.log, debian-cog-diagnosis.log, debian-cog-isa-ab.log, debian-map.trace, debian-cog-softpipe.log, debian-wayland-inventory.log, debian-media-stage.log, debian-softpipe-wayland-media.log, debian-softpipe-wayland-media-long.log, debian-media-8.png, debian-final-postflight*.log, nura-connectivity-postflight.log. ORH start checkin/event 4a8f0e87-e76d-4203-9a7c-7839d7d35448.

Resume with actual compatible complete WPE runtime and supported rollback, coordinate device locks, validate per-process softpipe vs default (no weakening security or globally changing renderer); isolate exact generated-instruction source with supported diagnostics, fix if justified, and test actual 30 load/play/normal close cycles with independent video presentation evidence, expected exit, stable RSS, zero remaining zombies/unexpected exits, TERM and forced-kill recovery. Do not count headless or stock probes as product. .106 requires route restoration and remote lock/scratch postflight first. No self-dispatch; operator owns admission.
