# Qualify the 53-MB WPE ARMv7-musl media candidate and repair concrete closure defects
## Goal
Decide whether the actual GitHub Actions artifact can safely become a source-matched media runtime, then fix the smallest real producer/packaging failure found.

## Source evidence
- GitHub Actions native WPE run 46192624297, head d16a48677d8353a438bf1aaa7e5ceb3b19490fec, completed success at 2026-11-29 00:16 UTC.
- Artifact nurabrowser-wpe-musl-unqualified-d16a48677d8353a438bf1aaa7e5ceb3b19490fec is about 53 MB; another artifact has build log. Explicit UNQUALIFIED != deployable.
- Files: .github/workflows/nurabrowser-wpe-musl-producer.yml, scripts/ci-build-nurabrowser-wpe-musl.sh, docs/qualification/NURABROWSER-WPE-MEDIA-CONTRACT-20261127.md, existing ARMv7/media validators.

## Scope
- Reuse and inspect the exact immutable CI artifact first. Check available disk before download; use bounded scratch space, preserve Docker caches/images and user files.
- Verify archive SHA/source commit, member hashes, ELF32 ARM hard-float VFPv3-D16, no NEON/IDIV, musl loader, DT_NEEDED/SONAME/transitive module closure, WPE WebProcess/NetworkProcess/helper paths, sandbox policy and actual GStreamer-GL factory/media flags. Static existence is not runtime PASS.
- Run current candidate verifiers and extend negative fixtures for missing plugin/incorrect architecture/broken symlink or mismatched digest; repair smallest independently supported pipeline/packager defect.
- Commit owned files on isolated worktree/branch; do not promote unqualified artifacts, activate tablet release, or do a destructive full rebuild on the nearly full host.

## Acceptance
- Immutable hash table of the inspected run and exact binary/ELF/media closure verdict with concrete missing elements, plus positive/negative verifier commands and output.
- Fix committed and tests green if actual code defect found; if not, precise gap with executable next test.

## Canonical worker contract
parallel: 1
relength: 1
generation: G0
relength_remaining: 1
Mandatory artifact-or-follow-up contract (relength_remaining: 1, generation: G0): Deliver a NEW durable, independently reproducible satisfaction-level artifact with exact owner paths, positive verification, a falsifying negative where applicable, and test/source receipts. Prose-only recaps and fabricated device/CI proof are not acceptance. If blocked, record the smallest unresolved fact, attempted evidence and runnable acceptance test in a unique gap report; then create and actually dispatch exactly one narrowly scoped canonical OCP G1 child with relength_remaining: 0, copying all safety/permission/ownership boundaries, and record the unique prompt, OCP task ID and verified native delivery receipt. On satisfaction checkpoint COMPLETE without a child. Do not dispatch siblings, duplicate work or self-retry. If hard transport/permission failure makes dispatch uncertain, report UNSENT/UNCERTAIN and stop.
Use the OCP task ID from the canonical header for agent_checkpoint; post milestone checkpoints and an exact final receipt. Preserve others' edits and active path claims. No legacy next.md.