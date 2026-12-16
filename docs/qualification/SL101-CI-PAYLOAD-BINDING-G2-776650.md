# G2: independent archive-byte/CI metadata handoff

OCP: `NURALOUMI-20261129-SL101-CI-ARTIFACT-INTEGRATION-G2-C914FE-20261129-776650`.

This adds an independently executable **byte-binding** stage absent from G1's
metadata-only verification. It makes a streaming SHA-256 of the actual downloaded
GitHub archive, checks the exact GitHub digest and size, and uses G1's original
run/repository/workflow/SHA/artifact invariants. No archive tag or JSON fields
can turn this into an ELF, media decode or physical SL101 qualification.

Run with original GitHub REST API responses saved unmodified as `rust.json`,
`wpe.json`, `artifacts.json` (the artifact listing must be from the WPE run):

    python3 -m scripts.verify_sl101_payload_binding \
      --metadata-dir /path/to/original-api-json \
      --sha EXACT_40_CHARACTER_SOURCE_SHA \
      --artifact-name EXACT_SHA_SUFFIXED_QUALIFIED_NAME \
      --archive /path/to/downloaded-actions-archive.zip

Acceptance: `ARCHIVE_BYTES_BOUND_MEDIA_AND_DEVICE_UNQUALIFIED` means ONLY
byte identity, followed separately by recursive ELF/loader/dlopen/GStreamer
plugin/decoder checks and genuine 60s device page Play/compositor evidence.
Reject wrong SHA, run, repository, workflow, expiry, unqualified name, size,
digest and altered bytes. Test with:

    python3 -m unittest scripts.test_verify_sl101_payload_binding -v

## Actual read-only remote observation, 2026-11-29 UTC

- Current local HEAD: `f25a10bcbac17428431546dd901bdc93fb24016e`,
  with concurrent dirty producer changes. This is not a reviewed remote run.
- Newest observed Rust CI `46192621230`: failure at
  `d16a48677d8353a438bf1aaa7e5ceb3b19490fec`.
- WPE `46192624297`: success at that same older SHA, but its payload artifact
  `15287407665` is explicitly named `nurabrowser-wpe-musl-unqualified-...`,
  53,071,372 bytes; GitHub archive digest
  `sha256:675992f8c0e25073de5dbeecc51e66a458e8aa4c5442c27c4d80cc147c722947`.
- Earlier both-green pair `46091410889` / `46091415540` at
  `a273856c918513beeb33a19816a7fef1892fc5d6` still supplied an
  **unqualified** 205,067,541-byte producer artifact, not a release candidate.

No download, new upstream run, Git push, on-device Play or promotion was
performed by G2. Smallest remaining gap: agree a single clean reviewed SHA
with Rust and WPE owners, run both official producers for it, download an
artifact with actual qualified media/ELF evidence, and execute this byte gate.
The candidate-only 60s safety procedure remains in
`docs/qualification/SL101-CI-VIDEO-INTEGRATION-170D9B.md`.
