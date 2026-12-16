# Combined NuraLoumi local main landing (2026-12-16)

Task LAND-NURALOUMI-20261216-R2, attempt 1.

## Decision and scope

The operator made the media-default decision on the owner's delegation on 2026-12-16. Media is ON by default in the producer and workflow; GStreamer video, audio and GL are requested. GBM/EGLImage stays separately opt-in (default 0); I1-R1 was running and no completed qualifying SL101 GBM pixel receipt was established in A3/I1. No tablet access by this lane, no overlapping graphics ownership.

Owner WIP tip dfa8ec60b62d927c1c090b2c41e6e3f994043697 and combined candidate ae928e6d012978311fd5781ac4ad57ebbe370eb1 were merged with both histories intact. Pre-land tag b97f3cef2b9f5b96d10f4a1624bdcca5d2cc0918 remains unchanged.

- Strict binary flags, fresh isolated output for media/GBM, source-profile and WebCodecs caps checks, and GStreamer factory checks retained.
- No-video requires explicit media=0 AND allow-no-video diagnostic=1; diagnostic artifacts have a distinct name, nonpromotion marker, and normal local producer intake rejects them. All producer outputs remain unqualified.
- Native engine retains the existing opt-in WebCodecsVideo disable guard, candidate lite-player selection and bounded state-event diagnostics. No duplicate probe timer or compatibility call.

## Exact staged-source evidence

Tested index tree before this report: 5d5fe8aaaf4bf1c69b93ea8d53c759d89441c480.

- Docker SDK sha256:c413e5d3af7d51188ca2e782000a67b365b1abeee5231c7df5c1e05e162307b2; Rust 1.94.1, read-only source, offline/no-network, private external build outputs.
- Workspace: 748 passed, 0 failed, 1 ignored, 55 result groups. Formatting and strict all-target Clippy exit 0.
- Native WPE 2.54.2 Meson configure/compile/test exit 0; 7/7 registered tests. Not a real playback or pixel qualification.
- Python: 167 passed, 1 skipped (168 collected); standalone migration 7/7 (overlaps native registration); shell syntax 3/3. Producer regression 22/22 included in Python suite.
- Whitespace check clean except unchanged imported unified-diff patch context lines; patch hashes deliberately preserved.

Retained evidence: .ws-bridge/evidence/land-nuraloumi-20261216-r2, SHA256SUMS digest 4dfba7c72b0b061dbc99dff23406a276452780931e5c96f4268dbf5f7bae4aba.
ORH start checkin ID 8b4b26d0-b6e0-415b-a54a-c4cb75e5c0d9 (matching task/phase/root); external delivery not established.

Full ARMv7 producer build, physical GBM pixel test and actual playback/seek remain unqualified. No push, publication or device deployment. No repository-local target directory.
