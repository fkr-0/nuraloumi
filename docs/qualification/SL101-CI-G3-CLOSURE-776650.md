# G3 verified remote evidence and executable handoff

OCP: `NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G3-776650`; last generation, no child.

2026-11-29 UTC, read-only `gh run list --limit 12 --json databaseId,workflowName,headSha,status,conclusion,createdAt`: newest common SHA `d16a48677d8353a438bf1aaa7e5ceb3b19490fec`; Rust CI `46192621230` **failure** (Clippy step 10 failed, Format/Check/Test passed); WPE `46192624297` success but only `Upload unqualified build evidence only`. Original WPE artifact `15287407665`: `nurabrowser-wpe-musl-unqualified-d16a48677d8353a438bf1aaa7e5ceb3b19490fec`, 53,071,372 bytes, archive digest `sha256:675992f8c0e25073de5dbeecc51e66a458e8aa4c5442c27c4d80cc147c722947`. Log artifact `15287457316` digest `sha256:3d4f882326ce7de07cb5ed0ba91c15ee70454e2c43b405bf52615e4e48223d96`. Earlier green pair `46091410889` / `46091415540` at `a273856c918513beeb33a19816a7fef1892fc5d6` also supplied an unqualified archive. No actual downloaded payload qualified.

Local HEAD `f25a10bcbac17428431546dd901bdc93fb24016e` is 46 ahead of `origin/main`, not remote proof. Active dirty WPE owner diff in `.github/workflows/nurabrowser-wpe-musl-producer.yml`, `scripts/ci-build-nurabrowser-wpe-musl.sh`, `scripts/test_wpe_musl_producer_ci.py` adds media opt-in, GStreamer/video/audio CMake options and fresh no-resume selection; builder still writes `runtime_qualification=UNQUALIFIED` and `device_deployment=FORBIDDEN`. Preserve owner files; no reviewed Rust fix or one common upstream SHA observed.

## Exact remote falsification

    python3 -m scripts.verify_sl101_github_artifacts \
      --sha d16a48677d8353a438bf1aaa7e5ceb3b19490fec \
      --rust-run 46192621230 --wpe-run 46192624297 \
      --artifact-name nurabrowser-wpe-musl-unqualified-d16a48677d8353a438bf1aaa7e5ceb3b19490fec

Observed exit 2: `{"verdict":"REJECT","reason":"rust-not-green"}`. `python3 -m unittest scripts.test_verify_sl101_github_artifacts scripts.test_verify_sl101_payload_binding scripts.test_verify_sl101_ci_video_integration -v` => 11 pass including archive-tampering and wrong-run/SHA negatives. Unit fixtures are synthetic, not device evidence.

## Acceptance commands, once owners authorize upstream

1. Review exact Rust Clippy/WPE media patches, outgoing diff, clean source and one common reviewed SHA. Obtain remote green Rust and WPE at **that SHA** by separately authorized CI, not this G3.
2. Capture original GitHub `rust.json`, `wpe.json` and WPE-run `artifacts.json`. Invoke `python3 -m scripts.verify_sl101_github_artifacts --sha SHA40 --rust-run RUST_ID --wpe-run WPE_ID --artifact-name QUALIFIED_SHA_SUFFIXED_NAME`.
3. Download original archive, invoke `python3 -m scripts.verify_sl101_payload_binding --metadata-dir ORIGINAL_API_JSON_DIR --sha SHA40 --artifact-name QUALIFIED_SHA_SUFFIXED_NAME --archive DOWNLOADED.zip`. Independently audit real extracted ARMv7-musl VFPv3-D16/no-NEON interpreter, recursive DT_NEEDED/dlopen, GStreamer plugin/decoder logs. Byte binding is **not** media/ELF qualification.
4. Only if SL101 online and separately authorized, apply `SL101-CI-VIDEO-INTEGRATION-170D9B.md`: trusted identity/exclusive session, immutable release/Sway/WayVNC, bounded 60s candidate page Play with original compositor frames and hashes, page media/process receipts, resource/thermal abort, cleanup/rollback. Run `scripts.verify_sl101_ci_video_integration.py` on original-reviewed receipts. No flash, promotion, reboot, deep suspend or 30m soak.

Stop observation: no clean reviewed common upstream SHA, latest Rust Clippy red and WPE unqualified, no downloaded independently qualified payload. No device test attempted.
