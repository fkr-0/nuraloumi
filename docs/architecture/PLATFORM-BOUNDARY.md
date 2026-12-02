# Platform boundary — owner-approved two-project target

Status: normative target; current SL101-specific workflows are transitional, not evidence that the target has already been reached.

NuraLoumi owns the independent Wayland shell, browser engine/chrome and player. Its ordinary build consumes standard development interfaces (Wayland, Cairo, WPE/WebKit, EGL/GBM and GStreamer as appropriate). It must not depend on a checkout of sl101_linux, a private platform producer, or sl101-integration. The SL101 remains an important low-resource reference platform, including ARMv7 without NEON. CPU ISA, libc/ABI and available graphics/media features are separate dimensions.

## Ownership and migration

- NuraLoumi: application functionality, generic dependency discovery, capability selection and software fallback, generic build/test/package contracts. Generic source corrections belong in their owning library upstream where applicable.
- sl101_linux: board/boot/kernel/Mesa/GStreamer platform integration, platform-specific patches and runtime assembly, SL101 release composition (Debian and Nura), Ansible, rollback and physical acceptance.
- sl101-integration: time-limited coordination/evidence only; archive after verified migration. No third maintained implementation or required dependency.
- The historical SL101 browser implementation is not a second application authority. Preserve its history and legacy deployment compatibility until the canonical NuraLoumi release is independently verified. Do not remove a working rollback path early.

## Required verification

1. Build and test the generic application on x86-64 using ordinary development dependencies and no SL101 checkout, GPU producer input or integration repository. Run a software-rendering path as part of the generic acceptance. Record actual commands and results; this is a target gate, not a claim that CI already implements it.
2. Keep ARMv7 non-NEON and glibc/musl builds independently verifiable. Do not infer CPU capabilities from a board name. Optional acceleration is discovered and negotiated at runtime using the standard interfaces; failure falls back safely, not silently to a wrong ABI or an incompatible decoder.
3. For each platform workaround classify its ownership (generic upstream correctness, architecture profile, or SL101-only integration). Explicit profiles may temporarily select independently verified patches; they may not silently change generic defaults. Review current Tegra20 depth fallback as a platform-specific default, not an ordinary browser default.
4. Compose pinned application and compatible platform runtime releases outside the generic build. Preserve version/ABI/loader/ISA and plugin closure checks. Migrate SL101-specific CI orchestration only after equivalent producer/consumer validation; keep historical workflows operable until cutover.

A new public push, device mutation or release still needs the applicable owner authorization. This boundary does not authorize those actions.
