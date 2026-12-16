# N2 — optional deterministic NuraBrowser media evidence report and QA negatives

## Goal
Build a reproducible, read-only host QA summary that turns M2/C4/C5/C6 artifacts into a machine-readable gate matrix, preserving UNKNOWN vs NOT_RUN vs PASS. This is NON-BLOCKING operator clarity work; do not alter gate truth, operator scheduling, physical test, or media runtime.

## Start and exclusive files
- Read AGENTS.md, ROADMAP.md, DESIGN.md, docs/ARCHITECTURE.md, docs/CONTRACTS.md, docs/AGENT-LANES.md; inspect integrated I2 a532711a46a69abe3bb4b930e312185a1cdfa9b4 and qualification contracts.
- New governed isolated worktree local-state/worktrees/nurabrowser-evidence-report-n2-20261127, branch nurabrowser-evidence-report-n2-20261127 from exact I2 a532711a46a69abe3bb4b930e312185a1cdfa9b4. Claim paths.
- Own only NEW scripts/nurabrowser_evidence_report_n2.py, scripts/test_nurabrowser_evidence_report_n2.py, their offline fixtures in a NEW dedicated directory if needed, and docs/qualification/NURABROWSER-EVIDENCE-REPORT-N2-20261127.md. No edits to M2 verifier/builder, C3/C4/C5/C6 collector, engine, browser UI, old prompts or operator/fleet services.
- Accept explicit paths to existing trusted receipts/manifest and optional source commit; do not scan or read actual device, credentials, private browser profiles, or broad project roots. Validate schema/source/candidate SHA binding, missing evidence, mismatches, outdated/pre-C2 artifacts, untrusted producer-authored runtime probe, synthetic protocol receipts, and identical replayed smoke/soak receipts. Fail closed: absent physical receipt MUST NOT become PASS; expose 60s and 1800s as NOT_RUN or UNKNOWN separately.
- Produce sanitized JSON plus concise Markdown output, deterministic ordering and stable exit codes, no timestamps unless passed in explicitly, bounds on input sizes and symlinks. Add positive synthetic protocol tests and falsifying negative fixtures.
- Run full focused unit suite + git diff --check and record exact counts. Do not claim actual SL101 evidence.
- Commit scoped code/tests/report, exact SHA, usage and a representative mock summary; no merge. Checkpoint canonical OCP task.
- No SSH/SL101 or video test, deploy, production write, CI/push, no old prompt redelivery. relength_remaining=0, generation=G0, no children/retries. Never delay the 60s path on optional QA formatting.