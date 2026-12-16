# Optimize NuraLoumi redraw scheduling, Cairo scene lifetime and idle memory
project: nuraloumi
lane: NURALOUMI-UI-PERFORMANCE
parallel: 1
relength: 1
generation: G0
priority: 89

## Goal
Improve NuraLoumi panel/menu responsiveness and idle resource use on dual-core Tegra20 without requiring EGL: suppress redundant scene/layout/Cairo work and unneeded wl_shm commits while preserving touch, slider keyboard, visible state and pixman fallback.

## Baseline
- Read ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md, docs/qualification/02-PACKAGE-PERFORMANCE.md, docs/qualification/NURABROWSER-NOOP-KEY-REDRAW-20261125.md and docs/qualification/NURABROWSER-IDLE-CHROME-REFRESH-20261125.md.
- Existing browser no-op key and idle 1.5s RPC-refresh suppression are already implemented: **do not re-implement those**. Find a different measured redraw/alloc hotspot in primary shell panel/menu model, scene reuse or event coalescing.
- Budgets: total NuraLoumi idle RSS <=35 MiB; menu-open delta <=12 MiB; first interactive frame <=250 ms; <=16 ms CPU render desired, <=33 ms acceptable; no continuous animation while idle. On-host results are diagnostics, not physical SL101 budget PASS.

## Scope and execution
1. Instrument panel/menu event -> model diff -> scene/Cairo draw -> Wayland damage/commit with monotonic timing and bounded counters; capture baseline for 120 idle ticks, 64 repeated no-ops, real model change, scale/transform and open/close cycles.
2. Implement one measured, behavior-preserving improvement such as damage coalescing, memoized unchanged scene geometry, retained Cairo allocations or scoped buffer reuse. Prefer one crate ownership lane (shell or render-cairo); avoid sweeping cross-crate API changes. Respect active path claims and coordinate before touching another lane.
3. Prove changed model/input still repaints, focused touch/keyboard parity, hit-regions and accessibility are preserved; negative test ensures stale menu state cannot be skipped, buffers aren't reused ahead of wl_buffer.release.
4. Own no physical tablet session in this concurrent round. Run deterministic host tests and optionally ARMv7 non-NEON cross audit if feasible with existing tools/cache. Do not rebuild all media/WPE, deploy, replace running panel or restart WayVNC.

## Acceptance
- New local commit with counters + actual optimization and test fixtures; before/after CPU time, allocated bytes/repaint/commit counts or RSS observations with clearly stated environment.
- Narrow crate tests, cargo test --workspace and cargo clippy --workspace --all-targets -- -D warnings where practical; report pre-existing failures separately.
- Record exact measured improvement, regressions/negative controls, what still needs actual SL101 measurement, and checkpoint.

## Safety, ownership and delivery
- Open the authenticated project through projmgrauth; read root AGENTS.md and relevant project docs. Main checkout is heavily dirty. Inspect Git status, active workers, path claims and prior work; use a unique isolated governed worktree/branch and exact path claims. Do not reset, clean, overwrite or merge other workers' changes.
- No publication, push, default renderer promotion, production session replacement, reboot, suspend, firmware/boot changes or broad cleanup. Preserve current Sway/WayVNC and pixman rollback. Device telemetry must be bounded and safe, with exact target/artifact identity. Label host-only results accurately.
- One genuine implementation and reproducible evidence per lane. Commit only owned paths locally; provide SHA, before/after measurements, failures, exact test commands and independent negative controls. Checkpoint at milestones and final state under the exact canonical OCP task. 
- parallel: 1; relength: 1; generation: G0; relength_remaining: 1. Priority 89.
- **Mandatory artifact-or-follow-up contract (relength_remaining: 1, generation: G0).** Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact owner paths, positive verification, a falsifying negative where applicable, and test/source receipts. A prose-only recap, fabricated proof, synthetic evidence misrepresented as production, or unverified claims are not satisfaction. If not possible, record the smallest exact unresolved fact, attempted evidence and runnable acceptance in a unique gap report, then create and ACTUALLY DISPATCH exactly ONE narrowly scoped canonical OCP child G1 with relength_remaining=0, copying safety, permission and ownership boundaries. Record prompt path, task ID and native delivery receipt in checkpoint. Never dispatch siblings, a duplicate or self-retry. With a capacity/permission/ambiguous-delivery failure, retain UNSENT prompt and stop; never pretend delivery. On satisfaction checkpoint COMPLETE without child.