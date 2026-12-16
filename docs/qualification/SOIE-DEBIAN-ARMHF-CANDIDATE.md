# Optional NuraSoie Debian armhf candidate — offline contract

OCP NEXT-20261214-NURALOUMI-2. Base:
244974a7557a22fa5ae58ed6b61b8c3f0fb12cc5 (S2).
Status: **package HOLD; deployment NOT_AUTHORIZED**.

## Composition, not a second WPE producer

This is an explicitly selected sidecar package, nuraloumi-soie, for an
already qualified, exact-version nuraloumi base package containing the S2
chrome. It does not replace the base browser, the WPE runtime, desktop
entries, configuration, loader configuration, or services. The existing
unset/wpe selection remains WPE; Soie is selected only by the existing
NURABROWSER_BACKEND=soie interface. No wrapper or environment injection
is added. The current S2 engine has JavaScript and downloads disabled.
The independent S4 JS1/media runtime is not an application JS1 capability.

The contract is intentionally separate from build-ci-debian-deb.sh and
the four WPE producer workflows. No CI, build SDK, container, target
execution, package installation, or device operation is performed by it.
Host Python 3, GNU readelf and dpkg-deb are the only required tools.

## Evidence pins and boundaries

packaging/soie-armhf/contract.json is the checked-in composition manifest.
It fixes Soie 0.2.1 source, both reviewed S1 patch hashes, the exact S1
producer, S2 backend, selected S3 surface and S4 runtime receipt commits,
and the four content-addressed archive identities. The store is supplied
as a directory with SHA-256/filename entries; no hardcoded host path,
network access or artifact discovery is needed.

| Evidence | Actual scope |
|---|---|
| S1 c1811e0 | Debian ARMv7 glibc JS1 runtime, static source and patch provenance, non-NEON Cortex-A9/VFPv3-D16 |
| S2 244974a | Real host linked backend, RPC, owned relaunch and WPE default; not a linked target build |
| S3 445f99e | Linked x86 chrome/pixel/input and real touch wire tests; ARMv7 JSON-GLib/SDK review and linked target gate remain open |
| S4 f354a75 | Independent sealed Debian ARM runtime web/media positive and negative gates; test-only image derivation review and actual application launch/hook acceptance remain open |

The S1 follow-up checkpoint
SL101-LINUX-FU-S1-PORT-QUALIFY-REMAINING-NURASO-C6A687BB,
S2 checkpoint SL101-LINUX-CAMP-20261214-NURASOIE-S2, S3 follow-up
SL101-LINUX-FU-QUALIFY-S3-LINKED-ARMV7-ADAPTER-8E6DF279, and S4 follow-up
SL101-LINUX-FU-S4-WEBMEDIA-FINISH-DEBIAN-CROSS-BD52D307 are the
qualification handoff sources in the platform project's checkpoints.
They do not supply a qualified linked armhf engine or an S2-compatible
base .deb. S3 remains a separate lane.

### Required linked target inputs

Use a private input directory containing exactly the following named
inputs (other files are never consumed):

- target-receipt.json: reviewed linked qualification record (schema below).
- target-evidence.tar: exact log archive referenced by the record.
- nurasoie-core: exact linked executable, not S1 wsoie/soie-render,
  not a host S2/S3 fixture, not a replacement shell.
- nuraloumi-base.deb: exact S2-compatible armhf base; its browser bytes
  match the linked target evidence and its package version is an exact
  dependency of the sidecar. Retain the package and digest for rollback.

Supply the receipt SHA-256 separately from an independent review of
the original evidence. Never calculate a new trusted pin just because
a local candidate or fixture claims success. A content digest binds
bytes; it does not certify that the underlying test happened. The
reviewer must inspect the original logs and source/build identities,
including target JSON-GLib SDK review, exact linked engine and chrome
hashes, true no-NEON/D32 execution, ordinary launch with the real
env-clearing supervisor, complete resolved runtime closure, absence of
external extension loading, and unchanged WPE/generic x86 behavior.
The script verifies the reviewed assertions and hash binding but cannot
independently recreate those executions offline.

### Receipt format (schema v1)

All fields below are required. No example marked qualified is shipped.
The receipt producer copies source and sealed objects **exactly** from
contract.json; a changed selected commit, source or sealed runtime needs
a reviewed contract update, not an override. In addition:

| Field | Type/meaning |
|---|---|
| schema | nuraloumi-soie-linked-target-v1 |
| status | qualified only after actual linked armhf verification; host/blocked/unqualified rejected |
| profile | armhf-glibc-vfpv3-d16 |
| source, sealed | exact contract objects |
| target_evidence_sha256 | SHA-256 of target-evidence.tar |
| proofs | object mapping every required_proofs filename to SHA-256 of its exact regular tar member |
| engine_sha256, chrome_sha256, base_deb_sha256 | SHA-256 of the actual engine, base browser payload and base .deb |
| version, base_version | valid Debian versions (base version must match package metadata) |
| private | object mapping required allowlisted private SONAMEs to SHA-256 of corresponding sealed S1 regular file |
| system | object mapping every reachable system SONAME to the record below |
| system_data | object mapping observed non-ELF system runtime paths to the resource record below |
| observations | exact boolean object below |

The observation object must match the following; this is a **schema
description**, not a qualification assertion:

    linked_armhf: true
    no_neon_d32: true
    ordinary_env_clear_launch: true
    loader_closure: true
    chrome_rpc_wayland: true
    generic_x86_independence: true
    wpe_default_unchanged: true
    s1_s4_image_review: true
    javascript: false
    downloads: false
    external_modules: false

The eleven proof filenames are fixed in the manifest. Each is a nonempty
regular tar member and must match its separate digest. Store genuine
commands, exit codes, exact artifacts and observations in those logs;
the tool does not interpret prose as proof. extension-policy.log must
show no dynamically loaded external Soie extension in this profile.
If the actual linked engine needs external modules, the contract must
be revised and independently requalified rather than omitting them.

Each system SONAME record contains:

    architecture: armhf
    package: <Debian binary package name, no architecture suffix>
    version: <exact Debian package version>
    sha256: <actual target resolved ELF SHA-256>
    resolved_path: <target /lib or /usr/lib arm-linux-gnueabihf SONAME>
    needed: <array of actual DT_NEEDED SONAMEs>

Include the glibc interpreter ld-linux-armhf.so.3 from libc6
(/lib/ld-linux-armhf.so.3 is also allowed). Do not use the host ldd or
the S1 standalone runtime dependency list as the linked S2/S3 closure.
Every reachable SONAME must resolve exactly once; unnecessary entries,
inconsistent versions and out-of-scope paths are rejected. The engine
and packaged private ELF edges are independently read by host readelf;
system ELF edges, package ownership and exact versions come from
the independently reviewed target evidence. All package dependencies,
including the base, use exact versions to preserve the qualified closure.
This is a candidate dependency contract, not proof of apt satisfiability
or of the currently installed device's files.

The runtime-data.log records actual non-ELF system resources (fonts,
keymaps, certificate trust, locale, etc.) and their provenance. The
system_data map records each resource by canonical absolute path under
/usr/share, /etc/ssl/certs, /etc/fonts or /usr/lib/locale, with architecture
(armhf or all), package/provider name, exact version and SHA-256. For a
generated trust bundle record its providing package and actual file hash.
No user profile, secret, or other target configuration is included.
The resource providers are added to the exact package dependencies.
An empty map requires evidence that no such additional resource is needed.

### D16 private library caveat

S1's sealed glibc runtime was qualified with its private D16 WebP
libraries and process-specific LD_LIBRARY_PATH. S2 clears that variable
before starting the trusted engine. Do not copy the S1 tree wholesale,
set a global loader variable, invoke ldconfig, or fall back to stock
D32/NEON WebP. This sidecar only permits the exact named S1 scalar
objects in its own usr/libexec/nuraloumi/soie/lib directory; the engine
must find them using $ORIGIN/lib, and private transitive dependencies
must use $ORIGIN. Ordinary-launch evidence must establish actual
resolution, including any system-DSO edges to these objects.

Actual sealed-library inspection on 2026-12-14 found:

| SONAME | ARM EABI5 hardfloat / v7 / VFPv3-D16 tags | RUNPATH |
|---|---|---|
| libsharpyuv.so.0 | pass | none |
| libwebp.so.7 | pass | /opt/nurasoie-d16/lib |
| libwebpmux.so.3 | pass | /opt/nurasoie-d16/lib |
| libwebpdemux.so.2 | pass | /opt/nurasoie-d16/lib |

The last three exact files are **rejected** by the sidecar path audit.
This is a conditional additional HOLD: if the linked target needs any
of them, a reviewed, sealed relocatable runtime and matching linked
ordinary-launch evidence are required (update the pin after review).
If the actual linked closure does not use them, do not package them.
No ELF is patched in this lane. ELF attributes alone are not decoded
ISA or execution proof; the linked receipt supplies that separate gate.

## Plan, build and rollback design

    python3 scripts/package_soie_armhf.py plan \
      --store /path/to/sha256-store --inputs /path/to/linked-inputs

Without the independently reviewed digest this returns HOLD (exit 2)
and lists missing inputs; it writes nothing to the output location.
With all inputs, pass --receipt-sha256 REVIEWED_DIGEST. READY_LOCAL_BUILD
(exit 0) means the input hashes, linked receipt, ELF closure and exact
base package payload were verified. It is not a deployment decision.

    python3 scripts/package_soie_armhf.py build \
      --store /path/to/sha256-store --inputs /path/to/linked-inputs \
      --receipt-sha256 REVIEWED_DIGEST --out /path/to/private-output

The build rechecks inputs, stages only allowlisted regular files in an
owned temporary directory, calls dpkg-deb with root-owner-group and
SOURCE_DATE_EPOCH=0, inspects metadata and both archive member lists,
checks ownership/modes, exact control fields and payload bytes, and publishes only the
audited file without overwriting an existing candidate. No maintainer
hooks, symlinks, alternatives, global runtime paths, service activation,
or install. The embedded candidate.json records exact source and
receipt pins, dependencies and payload hashes; upstream license and
authors notices and the NuraLoumi license are preserved.

Allowed regular-file roots: usr/libexec/nuraloumi/soie and
usr/share/doc/nuraloumi-soie. Engine mode 0755, other files 0644,
directories 0755, uid/gid 0 in the package. The base package must not
already own either sidecar root or expose an unsafe shared parent.
The base Chrome hash and armhf interpreter/attributes are checked.
BUILT_INSPECTED_NOT_DEPLOYED means only local package construction
and inspection. Archive sizes, individual payload size and host
subprocess durations are bounded; host tests never run target code.

The rollback plan is informational and never executes commands:
select the existing WPE backend (unset NURABROWSER_BACKEND), remove
only the optional nuraloumi-soie package under separate operator
authorization, retain the exact base and both backend profiles.
A future platform deployment must independently verify package
ownership and installed dependency bytes on its actual target,
preserve recovery and establish the physical acceptance gates.
No deployment or rollback has been executed.

## Reproduce the local checks

    PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover \
      -s scripts -p test_package_soie_armhf.py -v

To inspect the genuine sealed ARM objects additionally, set
SOIE_TEST_STORE to the existing SHA-256 store for that command.
The synthetic fixtures exercise acceptance and falsifying negatives
only; they must never be treated as target qualification or retained
as release artifacts. When dpkg-deb is available, a temporary
fixture-only package round trip checks reproducible bytes, ownership,
metadata, and refusal to overwrite. No real candidate is produced
unless the genuine reviewed linked receipt and base exist.

Actual current HOLD: all four sealed archive SHA-256 pins verified,
no qualified linked target receipt, evidence archive, exact ARM engine
or base package provided, and dpkg-deb is absent on this host.
The separate S3 approval/SDK and S4 review remain external inputs.
No new target or CI run was attempted. The packaging round trip is
unexecuted here because its required tool is absent.
