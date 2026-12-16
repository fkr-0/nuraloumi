# Guarded WPE downstream source composition

OCP: NURALOUMI-WPE-DOWNSTREAM-JOIN-20261202
Starting commit: 8ea2a31e363b9a1dc174a4cec609b734f9fc7be9 (review packet 8ec23c7f-91d0-452f-95fc-9db3cdc0bd05).
Independent proposal base: 66685ec2729f9363b886487206c4244530a1e902.

## Composition and scope

- Factory e3ca9f5fc4eb3a2a1a2b73ff477f86321e32fc7a, then DRM ddbda818402920275bdfb1d8ef636bb616b71801 (guarded producer form only), then pbuffer ceb7be48b4de469416ea9e513ccffb79490ab404 (ordered patch series). No sibling branch cherry-pick.
- Factory and DRM producer hunks compose without overlap; test conflicts retain the factory tests and the replacement DRM tests, dropping assertions of superseded DRM behavior.
- Pbuffer changes are guarded by exact generated preimage and final postimage SHA-256, staged alongside bootstrap replacements before any writes. A failed guard leaves the complete tree unchanged; repeated application returns unchanged.
- Replay independently reconstructs the proposals and checks all their source hashes. DRM release patch is a comparison-only alternative and produces identical bytes to its producer patch. All twelve modified files have distinct sibling ownership.
- One necessary semantic join delta: GLContext::current() now validates native EGL identity and can return null for stale TLS or a logical ANGLE binding. The startup factory guard instead checks GLContext::currentContext() (wrapper TLS identity) in addition to eglGetCurrentContext(), before assuming EGL ownership. Keep the original factory hash and separately audit this exact delta. No change to other source bytes or the independent proposals.
- The factory mock adapter adds only the new wrapper method to the synthetic interface. The cross-lane harness separately extracts the actual current() and startup guard bodies; its negative retains the three proposals and removes only the integration delta.
- Existing GPU/CPU fallback, permission-safe device affinity, rejection/cleanup, stencil, and transport policies remain those of the independent proposals. These source-level controls do not establish native EGL, actual DRM access, video presentation, or cross-thread runtime ownership.

## Replay

From this checkout, using the existing SHA-pinned Docker image:

    python3 docs/qualification/wpe-downstream-join/replay.py /home/user/code/nuraloumi/target/wpe-source/wpewebkit-2.54.2.tar.xz

Image: sha256:59ad1c5ce0d00512810a28a7c0811c29378603ef7ef897b028c13de7762f126d.
No full build, device mounts, network, host C++ compilation, image pull, or writes to the source cache. Temporary extraction is bounded to 64 members and 16 MiB. The actual run extracted 44 members (1,600,668 bytes). Proposal harnesses are extracted from local immutable Git objects.

See replay.log for source hashes and observed results. 24 producer unit tests, 8 profile combinations, 24 pristine/post-apply drift controls, 356/356 positive Docker mock cases. Negative counts: factory 82/216; DRM 49/93 (expected-negative mode exits zero); pbuffer 13/15; integration guard 3/5. Four transport profiles 7/7, 6/6, 7/7, 7/7. Static CI contract 17/17 and ARM runner contract 5/5. Source replay uses Python on host; all C++ harness compilation runs inside Docker.

## Independent review and remaining gate

This is a local source/mock candidate, NOT native WebKit or ARMv7 qualification. Review the exact candidate commit and this replay before accepting composition. Independently validate the join-only TLS guard and the atomic staging behavior. The separate verifier packet 4c330943-763b-48bd-a712-05cf0bf18848 has revised commit dfb3f6efa8d97bbdafd2e275acb92158693f9e4f awaiting independent review at time of writing. Do not join until exact approval; the verifier owner retains its files. Run its approved exact candidate tests with explicit expected patcher count 24 and Docker-only compilation; report failed or skipped gates honestly. Cached mock image lacks the native EGL/GLES/GStreamer/epoxy development dependencies; no native software claim is made. Do not use host compilation as a substitute.

## Native ARMv7 CI handoff (not dispatched)

Workflow .github/workflows/nurabrowser-wpe-musl-producer.yml, exact reviewed final candidate SHA (after verifier join), native ARM runner preflight, existing Docker producer. Proposed baseline inputs:

    probe_only: false
    media_enabled: true
    depth_patch: true
    live_patch: false
    baseline_jit: false
    resume_run_id: ""
    resume_archive_sha256: ""

Resume only with validated same-candidate checkpoint identity. No JIT restoration or diagnostic repaint promotion. No publication, remote CI trigger, production install, or hardware access authorized here.
