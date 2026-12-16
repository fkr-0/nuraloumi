# G1 GitHub artifact metadata evidence

Task: NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G1-170D9B-20261129-C914FE

## New runnable gate

`python3 -m scripts.verify_sl101_github_artifacts --sha SHA40 --rust-run RUST_ID --wpe-run WPE_ID --artifact-name ARTIFACT_NAME`

Reads original GitHub API run and artifact responses, or `rust.json`, `wpe.json`, `artifacts.json` through `--fixture-dir DIR`. Requires green completed Rust/WPE at identical SHA, repository/workflow identity, SHA-suffixed unique unexpired positive-size artifact bound to WPE run and SHA, and genuine GitHub sha256 archive digest. Explicit UNQUALIFIED is rejected. The only positive verdict is `GITHUB_METADATA_CONSISTENT_QUALIFICATION_REQUIRED`: no ELF, media, or device PASS is implied.

## Actual remote negative, 2026-11-29 UTC

- CI run 46192621230: SHA d16a48677d8353a438bf1aaa7e5ceb3b19490fec, completed failure.
- WPE run 46192624297: artifact ID 15287407665, 53,071,372 bytes, name `nurabrowser-wpe-musl-unqualified-<SHA>`, digest `sha256:675992f8c0e25073de5dbeecc51e66a458e8aa4c5442c27c4d80cc147c722947`.
- Live GitHub API check returned exit 2 `REJECT: rust-not-green`.
- Local checkout HEAD f25a10bcbac17428431546dd901bdc93fb24016e with concurrent dirty WPE changes; local Rust Clippy fix is not remote CI green.

## Tests and next runnable action

`python3 -m unittest scripts/test_verify_sl101_github_artifacts.py scripts/test_verify_sl101_ci_video_integration.py scripts/test_sl101_live_play_g1.py -v` => 11 passed, synthetic positive and falsifying cases. Fixtures are not device receipts.

Once WPE/media owners finish, review their real ELF/DT_NEEDED/dlopen/GStreamer/loader/no-NEON closure and combine the exact reviewed Rust/WPE changes into one clean SHA. Obtain new remote CI and WPE run IDs on that SHA; rerun the read-only GitHub gate and independently verify downloaded payload qualification. Then follow `docs/qualification/SL101-CI-VIDEO-INTEGRATION-170D9B.md` for a candidate-only, source-pinned 60s real page Play with original compositor files, SHA manifests, session identity, release/Sway/WayVNC continuity, thermal abort and rollback. No physical action, promotion, flash, reboot, deep suspend or 30m soak was performed here.
