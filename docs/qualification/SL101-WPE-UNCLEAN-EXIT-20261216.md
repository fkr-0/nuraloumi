# SL101 WPE unclean exit investigation — attempt 1

Task: SL101-WPE-UNCLEAN-EXIT-20261216. Base: 4bbf1e0f52815fa661d9ccab7df823a3555b0dee.
**Partial source fix; physical media/renderer acceptance remains blocked.**
All new builds/tests executed in local Docker, no publication.

## Separate failure domains

1. **Exit 137 is the offline verifier, not the tablet browser.** The final W8
   report at sl101_linux commit 0ff87a6eb9ab5b973578335b60335ed91ee48ccb
   records three byte-identical unresolved paths in a 2 GiB whole-tree ELF audit,
   not WPE processes on hardware. Replayed a single exact library (122 MiB;
   SHA256 0dfffcc37da6ad6a3d54485c59fef96cb36001b6bc123b497f69c59c5b8629b2)
   with the exact archived verifier
   a80d1408929b3c8d1a2cb8ed7b895878ad595dbcc27b67ba9c523bb2211dee50 in
   image sha256:8fac6ebb10fe76a3ce869f7a9413d523728dfcc3560fc9deb8df8a0c04bd0a8d,
   network none, 2 CPUs, 2147483648-byte memory limit. Container main invokes
   inspect_elf(path,"musl") unchanged. Docker start exited 137 and retained
   inspect state was exit=137 oom_killed=true status=exited
   memory_limit=2147483648. Thus OOM reproduced in the auditor; historical
   container OOM state was not retained. The verifier captures all
   llvm-objdump -d output as text; streaming strict predicates without changing
   their semantics is a separate verifier fix, not a WebProcess fix.
   Retained raw evidence below; removed only our stopped audit container.
2. **Debian renderer crash is real, causal mechanism unknown.** Read retained
   sl101_linux work/dualhost-20261216-debian-e2e/cog-normal-headless-1.log:
   Cog 0.18.4/WPE 2.48.3 selected headless, local page loaded at 21:36:43.019,
   Cog reported renderer crash at 21:36:46.400, COG_READY=0 COG_EXIT=1.
   This was stock Cog, not the NuraLoumi Rust supervisor. It predates the
   present attempt; no core/backtrace or contemporaneous OOM counters in that
   evidence. Do not equate it with supervisor teardown or the audit OOM.
3. **Independent supervisor defect proven in a local fixture.** On original
   source, group-wide SIGTERM simultaneously terminates the helper required
   by the engine's graceful-close handler. New regression
   normal_stop_allows_engine_to_drain_live_helper: Docker RED exit 101,
   assertion "helper terminated before drain: NuraBrowser engine exited
   (exit code 42)" (tool session 7198; no separate raw log persisted).
   R3 C callback-order/cancellation fix 94694cf90328bb69e41c98c8859c1becc1619a68
   exists on fix/nuraloumi-r3-lifecycle-20261216, not in this base;
   not cherry-picked or represented as a proven physical fix here.

## Implemented source fix

OwnedEngine sends initial SIGTERM only to its own waitable engine leader,
allowing live helpers to participate in engine shutdown. On leader exit or
bounded grace expiration, terminate residual owned process group; retain
WNOWAIT identity pin until final group signal, then reap direct child.
Keep deadline budget for final reap; report leader grace expiration and
SIGKILL escalation. Existing unrelated-child isolation and sticky terminal
status remain. No sandbox/permission changes. This does not guarantee
reaping escaped/orphaned descendants; no physical zero-zombie claim.
Tests add helper drain and TERM-resistant escalation/restart, and distinguish
explicit exit code 137 from signal 9.

## Docker evidence

Host generic amd64 image nuraloumi-merge-host:b4dfd41a,
sha256:c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2.
Rust 1.94.1 stable toolchain and local Cargo registry mounted read-only,
isolated target directory, --network none, source mounted read-only.
Final revision: cargo fmt --all -- --check PASS; cargo test --locked
--offline -p nuraloumi-shell --test browser_supervisor_lifecycle 12/12;
targeted cargo clippy --locked --offline -p nuraloumi-shell --test
browser_supervisor_lifecycle -- -D warnings PASS; 30/30 consecutive local
drain fixture repetitions PASS; cargo test --locked --offline --workspace
-j2 PASS, 750 passed, zero failed, one ignored across 55 summaries.
The 30 are simulated helper-drain cycles, not WPE media or device cycles.
No guest ARMHF build or deployment of the changed binary in this attempt.

## Actual tablet observations and attempted replay

Nura .106: strict existing known-host SSH connected. Project path claim
ac9c210d-5d37-44de-9259-60fa1578d9af and both existing locks used for inventory.
Linux 7.0.1-postmarketos-grate-dmavde1, user 10000, 992 MiB RAM,
815 MiB available at first probe; no browser processes then.
Regular /usr/libexec/nuraloumi/browser missing; old inactive private roots
exist, not a matching current product. Existing Wayland socket observed;
strace and gdb installed. Unprivileged dmesg permission denied; core_pattern
path absent; filtered logread had no matching output (not proof no crash).
No current WPE process memory-at-death, coredump or trace.
Previous W8 D16 report at 19f7a6e3aba6ff6bcd0ac7169564e3385b4c2106
documents a real sandboxed headless core-only PASS, not ordinary activation.

Attempted exact old W8 headless baseline replay via existing
performance/integration/browser-runtime/w8-startup-device-smoke.sh and
retained w8-d16-diagnostic.tar.gz (SHA256 19311ed8bea4498b8efd4ed5f5ded72d7c9c767b57c2c03520f1ba4fc277b845).
Copied only the existing named harness into own private remote scratch
/home/user/.local/state/wpe-lifecycle-replay.CFBBbN. Outer qualification
flock and harness graphics flock; script identity/desktop checks and
kernel preflight succeeded, KERNEL_FAULT_LINES_BEFORE=0, Sway 1444 and
WayVNC 1481, existing release unchanged at preflight. Then the transfer/run
session hit 180-second idle timeout (session 7376, SIGTERM from bridge),
before a CORE_EXIT or load receipt. Independent read-only postflight SSH
session 7472 timed out at 15 seconds and the bridge subsequently could not
terminate that local session even via its own termination interface.
Remote stage/process/lock state UNKNOWN; no assertion of cleanup or
postflight device health. No retry through alternate packaging of a
refused call. Retain private scratch and coordinate recovery; do not
force-unlink kernel lock files or infer lock availability from claim expiry.
No intentional production release, boot, service or firmware changes.

Debian .100: current active deployment/reboot claim
8f989381-d060-4992-bfe3-2160008118e2 owned by
SL101-DEBIAN-DEPLOY-REBOOT-20261216#1. No contact or mutation by this lane.
Coordination note edbf1cb2-beb9-40b0-8723-9d59f129601e requests handoff
after deployment. Claim still present at 23:01 UTC.

## Evidence and remaining acceptance

Private retained worktree /home/user/.ws-bridge/worktrees/nuraloumi-bcc0275f,
local-state/wpe-unclean-exit-20261216/:
- docker-final-r2.log SHA256 185518750b50fd58ac9cfb71b9260c2631d349d01906f1bedbb9b5a3f6763cee
- nura-headless-replay.log SHA256 f83ac225c6c9f25c15c077bf1e41e90fc620a3b34cb01041f54321b4d7c74470
- audit-repro/state.log SHA256 ebae26023a71f7813d1ea71afe8d44a87bc8d0068dfc5823b44f2b8068fa2fc0
- audit-repro/run.log, container-id, exact verifier and exact ELF.

Next physical steps: resolve the outstanding Nura transfer/remote state
without forcing existing locks; coordinate Debian handoff and use its
normal installed glibc runtime first. Reproduce stock Cog failure with
per-process exit/signal, kernel/journal/cgroup memory events, crash
backtrace where supported, Wayland/WPE/GStreamer logs and process-tree
RSS. Then build matched current NuraLoumi glibc ARMHF in Docker, include
R3 only after semantic review, run isolated product tests under both
locks with rollback available; require 30 actual start/load/play/normal
close cycles, no unexpected exits/zombies, stable RSS, TERM and forced
kill recovery, real media and trace evidence. Musl only with matching SDK.
Do not misrepresent the audit OOM or synthetic supervisor regression
as the remaining physical renderer diagnosis. ORH start checkin
cc8b1f74-5da4-43ca-b230-8ee376179cb4; final receipts in checkpoint.
