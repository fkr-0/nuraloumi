# N1 — optional browser media status/UX with testable recovery hints

## Goal
Make NuraLoumi browser chrome report actionable and privacy-safe media playback status from trusted diagnostics (e.g. C2 typed metadata) while preserving narrow-screen touch/keyboard layout. This is a NON-BLOCKING quality enhancement; do not change media playback, admission, or physical test workflow.

## Start and exclusive files
- Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md, browser UX contract docs. Inspect current browser chrome menu/scene/state and tests.
- Create isolated governed worktree local-state/worktrees/nurabrowser-media-ux-n1-20261127 and branch nurabrowser-media-ux-n1-20261127 from exact I2 a532711a46a69abe3bb4b930e312185a1cdfa9b4. Claim paths.
- Own only crates/nuraloumi-shell/src/browser/mod.rs, scene.rs, NEW media_diagnostics.rs, relevant browser model/scene tests and N1 report. No engine/C2 probe, C6 capture, M2 staging, C5 adapter, producer, CI files. No changes to native Play input, WebView focus or compositor.
- Avoid treating untrusted page text as chrome commands, URLs or logs; classify only bounded typed diagnostics. Show neutral states for not-available, not-started, loading, playing-with-progress, stalled, unsupported codec, autoplay refusal, and crashed web process where typed evidence exists. Do not invent proof from a 'playing' flag alone. Safe, concise touch/keyboard statuses and recovery hints; never auto-reload or launch another browser.
- Maintain deterministic 48px hit targets and 480/720/820px layouts, keyboard selection and 6-tab bounds. Prefer pure model/classifier tests and deterministic scene assertions.
- Run cargo tests scoped to browser with exact results, cargo fmt check or equivalent, git diff --check. Do not claim device UX was observed.
- Commit code/tests and docs/qualification/NURABROWSER-MEDIA-UX-N1-20261127.md to isolated branch, do not merge. Checkpoint canonical OCP task.
- No SSH/SL101, device test, production write, CI/push, touching old prompts. relength_remaining=0, generation=G0, no follow-up or self-retry. This optional lane must never hold the 60s video smoke or I2 integration hostage.