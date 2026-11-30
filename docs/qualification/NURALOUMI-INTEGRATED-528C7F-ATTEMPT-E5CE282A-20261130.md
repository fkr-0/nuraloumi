# SL101 dispatch e5ce282a — 2026-11-30

OCP: `NURALOUMI-20261130-SL101-INTEGRATED-UI-GPU-HARDWARE-CLOSUR-20261130-528C7F`.

Verified: ARMv7, kernel `7.0.1-postmarketos-grate-dmavde1`; Sway PID 1430, WayVNC PID 1469 and old panel PID 1769 remain alive. Live release and software fallback unchanged. Root available 84.0 GiB; RAM available 851 MiB.

Host: 152 shell tests PASS; cargo fmt PASS; clippy -D warnings PASS; eight G4 validator tests PASS (synthetic fixtures only). Raw cross-build first failed due to x86 linker, then static CRT. Correct ARM linker plus `-crt-static` yielded successful ARMv7-musl release panel build. SHA256 `ba8bf34626c8bfcec884fbc37654431ca8282b9d17d5e1051921b1f442553f9d`; staged only at `/tmp/nuraloumi-panel-528c7f-e5ce282a`. Physical SHA matches, ldd resolves all dependencies. No panel replacement, no compositor restart.

OSK package exists in /usr/sbin but typing untested. Slider source/polarity and two physical cycles untested. Active GPU worker owns media probes, so no duplicate test was started.

| Acceptance | Status |
| --- | --- |
| Features & Services on-device UX | UNKNOWN (staged) |
| OSK actual typing/process | UNKNOWN (package installed) |
| Slider cycles/persistence | UNKNOWN |
| Original homepage GPU 60s | NOT RUN |
| Original homepage GPU 1800s | NOT RUN |

Next: exact-SHA source review and versioned release with rollback; on-device UX/OSK typing; owner-attended slider cycles; exclusive media lease and real FBO→DMA-BUF→Sway correlation before GPU video acceptance.
