# WPE CI artifact handoff: independent provenance check

This lane owns only `scripts/verify_wpe_artifact_handoff.py` and its test.
The active WPE/ELF worker owns producer repair and recursive ELF/media verification.
This provenance check is deliberately not a media-capability qualification.

## Repeatable invocation

1. Download the unmodified artifact from CI run `46192624297`, artifact ID
   `15287407665`, and verify that GitHub's run head SHA matches the full
   source SHA expected by the integration worker. Do not infer it from `d16a486`.
2. Prepare a JSON receipt with `source_sha` (full 40-char lowercase hash),
   `target` (`armv7-linux-musleabihf`), `wpe_version` (`2.54.2`),
   integer `ci_run_id`, integer `artifact_id`, integer `artifact_size`,
   and lowercase `artifact_sha256` computed from the raw downloaded file.
   Values must come from independent CI/source/build inspection, not labels.
3. Run:

       python3 scripts/verify_wpe_artifact_handoff.py \
         --receipt /path/to/receipt.json \
         --artifact /path/to/downloaded.zip \
         --expected-source-sha FULL_CI_HEAD_SHA

4. Separately execute the active worker's recursive ELF interpreter, libc,
   ISA/no-NEON, DT_NEEDED, GStreamer plugin and codec checks. A receipt alone
   cannot prove that the claimed ABI/version matches the archive bytes.

The pinned numeric IDs refer to the *unqualified baseline*, not a future
rebuild. Any producer rerun requires an explicitly revised receipt verifier.

## Qualification status

No real artifact bytes were available to this isolated handoff test. SHA256
and size for the 53 MB baseline are therefore **unknown** here; do not copy a
synthetic test digest into a release manifest. Device playback is untested.
The independent source-of-truth remains the active worker checkpoint and its
eventual evidence bundle. Handoff is pending that worker's real SHA/digest and
media closure report.
