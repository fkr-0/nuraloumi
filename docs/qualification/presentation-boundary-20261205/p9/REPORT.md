# P9 — Export and compositor boundary, 2026-12-05

Canonical task NURALOUMI-SL101-PIXEL-P9-EXPORT-BOUNDARY-20261205-20261205-D76D1D; dispatch b41796c64a2d4597a0295508ad4e5228. Host-only isolated base 0670ea0e34c3a39a94fb5de8e9ceb59aa4679e2c. No device, CI or production modifications. Diagnostic only.

## Reproduced observations

Independent SHA256 of both retained payload archives e0a933b0a3fb35c4c18e82aca80208ba9f8e80551c590faf565135b75b31510c, both fixtures a697085fd5d17514a63b303e99cd3052c5e39b52a5431e2c39b0300cfcabbb0a. Guard diff sole change WEBKIT_USE_SKIA_FOR_COMPOSITION=0; both NURA_PRESENTATION_READBACK=0. Recorded runtime pins WebKit source fc8a5242284fc6b3c571c76af9f4ee1d0a037223, WebKit ELF 7ed26d26ade55765df8f037e3fda95a728b5595e4db4fa2675def8375e4229ea and Gallium f5f539495f61383971ac03def9b623d278874e4f1e9b3b773da62f6be3e19fe5 (input records, not newly measured loaded binaries). Full evidence hashes in audit.json.

| Observation | Skia | TextureMapper |
|---|---:|---:|
| Mid-run ROI black (indices 300..1099) | 800/800 | 0/800 |
| Distinct RGB hashes | 1 | 616 |
| Trace commit with matching real wire attach/commit | 256/256 | 256/256 |
| Unambiguous receive-to-commit | 254/256 | 255/256 |
| Matched repeated buffer release before next send | 250 | 252 |
| Wire commits incl. initial empty commit | 716 | 712 |
| Export client_wait events | 256 | 256 |

Matching records: DRM XRGB8888 (34325258), linear modifier 0, one plane; 1024x768 stride 4096 then 1276x748 stride 5120, offset 0. No matched layout, extent, stride, or fence-presence mismatch; no observed release-after-next-send among the joined repeated buffers. UI/compositor native fence absent in the sampled path; client_wait is logged BEFORE call, not proof of GPU completion. No FD identity proof or fence signaling measurement. 2 vs 1 ambiguous joins and 2 vs 1 missing release records retained as unknown, not silently counted as success. Exact per-event trace cap 256 independently confirmed from patch macro; raw wire counts not video presentedFrames. Buffer pointer and ipc_seq may repeat; per-buffer send/receive identity needs surface + buffer + sequence, and UI pointer generation. Metadata equality is not pixel equality.

## Source and limitation

Read P4 report from Git object aa1d3ed01790b55d3dbcd51b02763e13c9f249ed (retained worktree path gone). Its actual GLES2 negative established viewport-only false acceptance, so P9 classifier uses independently known extent and rejects wrong size, stale identity and missing readback. P4 was not rerun here; no duplicate Docker build. Source pin fc8a524 patch patches/wpewebkit-2.54.2/0005-presentation-boundary-trace.patch:
- Source/WebKit/WebProcess/WebPage/CoordinatedGraphics/AcceleratedSurface.cpp: sendFrame increments per-buffer sequence; sync reads m_fbo with m_size only when !useSkia; logs client_wait before wait. No Skia export oracle.
- Source/WebKit/UIProcess/wpe/AcceleratedBackingStore.cpp: dma-buf construction and receive/release metadata.
- Source/WebKit/WPEPlatform/wpe/wayland/WPEViewWayland.cpp: nonce recorded before wl_surface_commit; callback/release uses buffer commit metadata, not content proof. P4 upstream size mismatch can render-notify without commit.
- P7 perf-integration note 9747: GL_LUMINANCE vs GL_R8 is candidate upstream source/paint discrepancy; no causal proof. P6 note 9741: BO cache concerns remain independent. P9 does not modify either.

## Reproduction / tested artifact

Run from isolated checkout:
    python3 scripts/diagnose_p9_export_boundary.py --self-test
    python3 scripts/diagnose_p9_export_boundary.py <evidence-root>/physical-nonloop-trace <evidence-root>/physical-nonloop-texmap

Two tests pass (seven pixel control assertions and per-buffer identity assertion). Synthetic red->red positive; red->black, stale frame, oversize extent, truncated buffer, missing readback and black source negatives. They qualify the offline classifier, not hardware. The real replay reproduces the above numbers. Script SHA256 2a6c95c84da66ed23c54ad741653decb7dfac0e913701cf99b1062c21d0ec202; audit.json c2e73bdd9a92cecdc3a96c23128e3720ec7f9a86dca8622fccb14a595a8251b2; self-test.log c074d9f59c33f1481c15f511423c8680bda09d5c4fda431099926e9c1a65eaea.

## Smallest missing physical observation

For a known nonblack, frame-coded video pattern, obtain valid final composed ROI in Skia and TextureMapper, then read the SAME exported dma-buf via a separately validated import path, after the existing synchronization contract, before UI attaches. Capture actual extent, format/modifier/offset/stride, allocation generation, surface/buffer/per-buffer sequence, composition, commit nonce, and independently captured Sway ROI with matching visual frame marker. Normalize crop/origin/channel order before comparison; reject any stale/size mismatch; record a metadata-only A/B first and a separate bounded readback A/B to expose readback perturbation. Do not equate serverWait return with completion or remove waits. A positive final composition but black imported export localizes export/storage/sync; positive imported export but matching Sway black localizes downstream import/attach/presentation; black final composition directs P7. Missing marker/extent/readback leaves UNKNOWN. Do not claim source-color, audio, or 60s acceptance. The 2-second loop was a fixture, not evidence of general stall. No production source correction justified by metadata alone. Host diagnostic delivered; physical first-loss localization blocked on operator observation.
