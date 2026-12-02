# WPE release regression gate (2026-12-02)

This is an offline source/behavior qualification tool for the downstream
join. It reads a selected immutable local Git candidate and the pinned
upstream harness commit 9242c42197bdd275aa59122a9cf7ddf876145244.
It does not require the preparation worktree, modify the producer,
build WebKit, or access physical GPU devices. It streams only required
source members from the exact WPE 2.54.2 archive, verifies its SHA256,
and uses disposable scratch directories. The local harness commit must
be available in the repository's object store; absence is a failure,
not permission to download or substitute tests.

Run the following inside a provisioned Docker test environment for compiled
controls (no physical GPU/device mounts). For source-only replay omit the
native option:

    python3 scripts/verify_wpe_reintegration.py \
      --candidate 4839e9291af09285dbe4403804125c00aecc8ec8 \
      --expected-patcher-tests 21 \
      --archive /path/to/wpewebkit-2.54.2.tar.xz \
      > /path/to/fixed-receipt.json

    python3 -m unittest discover -s scripts -p test_verify_wpe_reintegration.py

Run against 7640e0a9db633fc1f0aed4c6787cfe29550b7fc7 as the falsifying
negative (exit 1). Omit --native-software to run only injected/Wayland
wire/source controls. Exit 0 means the selected controls passed, 1
means failure, 2 means requested native controls were skipped. Do not
interpret a source-only success as native WebKit or deployment approval.
Missing compiler, library headers or other prerequisites can fail
the selected controls. Native controls use the existing pinned explicit
Mesa ICD and device-isolated bubblewrap harness, never a host GPU fallback.

## Revision: exact patcher unittest evidence

The independent review of 5cc3ba92990b84911f3b60e74a5a137b2c49e506
reproduced a false pass: exit zero with the actual unittest report
`Ran 1 test / OK (skipped=1)`. The verifier now accepts only one complete
default unittest report on stderr, no stdout, exit zero, one successful
progress dot per expected case, the exact count and grammatical count
marker, a timing line, and bare OK. It rejects skipped, expected-failure,
zero-case, short, over-count, truncated, malformed, duplicate or otherwise
ambiguous reports. The count is pinned to each known immutable candidate;
new candidate commits require an explicit reviewed
`--expected-patcher-tests N`. Known counts cannot be overridden.

| Candidate | Expected and observed | Source gate exit | Profiles |
|---|---:|---:|---:|
| Original `7640e0a9db633fc1f0aed4c6787cfe29550b7fc7` | 18/18 | 1 (six functional failures) | 8/8 |
| Corrected `4839e9291af09285dbe4403804125c00aecc8ec8` | 21/21 | 0 | 8/8 |
| Combined `8ea2a31e363b9a1dc174a4cec609b734f9fc7be9` | 21/21 | 0 | 8/8 |

Verifier tests: 12/12 on host (Python only) and inside Docker, including
actual stdlib unittest runner positive and negative reports. All nine
selected source suites passed for each corrected candidate. Native
software was not requested in this revision: the historical isolated
native evidence below is not a new native PASS. A requested native skip
remains distinct from success and returns exit 2 if nothing else fails.

All compiled revision controls ran inside Docker with networking disabled.
The dependency image was built locally from Debian trixie with Python, Git,
g++, patch, pkg-config, libegl-dev, libgles-dev, libdrm-dev, libwayland-dev,
wayland-protocols, libgstreamer-plugins-base1.0-dev and libepoxy-dev.
Image ID:
`sha256:fc54dd5b62f15433c1e5bfb5d48152e9d587c60627fb2423485ab407309053d9`.
Dependencies were acquired from Debian repositories; no project source
was downloaded or published. The initial local Docker image lacked
native linker dependencies, and an intermediate image lacked
wayland-protocols; neither incomplete run was accepted. Because the
daemon could not see the managed worktree bind mount, exact required Git
commit, tree and blob objects were transferred in a small Git pack,
unpacked into a private disposable repository, with the original archive
and revised verifier scripts. This preserved the immutable commit IDs.

Compared to all three independent review receipts, the candidate,
archive SHA256, harness revision, input and harness hashes, generated
source hashes, 28 selected archive members, all eight profile records,
atomic drift rejection and bootstrap idempotence were unchanged.

Revision receipt SHA256 (source-only, measured, not golden):
- Original: `beef3953f02c28be03c87475805519d29ef377b5ded0dca3e028bf4cb6a8175f`.
- Corrected: `c4f4e6284bf5026910573ab8667debde7dc96cca38bcb80e997a3a5bc5ff4c28`.
- Combined: `855594beea1ff8b88772c666de1cf131427cb86cef7a2d74e93c9014b35ea7e4`.
- Revised verifier: `7b3b3dd4c4f47620c3bcbc7dca887675b47d7cc8628e15f16c8dac6a78502a82`.

## Historical verification (before count-validation revision)

| Control | Original producer | Corrected producer |
|---|---:|---:|
| Patcher tests | 18/18 | 21/21 |
| Profile matrix | 8/8 | 8/8 |
| EGL config | 6/10 | 10/10 |
| EGL display | 4/4 | 4/4 |
| Wayland direct | 8/9 | 9/9 |
| Wayland wire | 4/4 | 4/4 |
| Extension tokens | 11/14 | 14/14 |
| GBM negotiation | 8/15 | 15/15 |
| GstGL wrapper | 12/16 | 16/16 |
| GPUProcess nullable display | 14/16 | 16/16 |
| Native GstGL direct EGL / epoxy | not requested | 3/3 + 3/3 |

Gate's own unit suite 8/8, including wrong archive, selective extraction,
invalid/duplicate/missing/nonregular paths, adapter drift, false pass count
and skipped native controls. Both candidate replays inspect 28 archive
members (GPUProcess explicitly required even if not originally patched).
Guard drift rejects without changing any source, bootstrap reapplication
is byte-idempotent, all profile reapplications reject without changing
source bytes. Old producer fails six functional suites despite passing
its own tests. Fixed producer passes all eleven selected suites.

JSON receipt hashes (local, regenerated by the command above):
fixed-v2.json 5b74eb3f9197aba5438a7578fbeb73887eff64807b4b5d8aae6c7b845f445364
original-v2.json 1cc11e8c3fe266af3caeeeb17b73585cc506a1b0c6b44eb95ca9f77a140545b7.
Verifier SHA256 497b6a9d1fe0720826316a25d690b91aec6c2f8f781c12ea0fb27e091b0c09bc.
Receipts include exact candidate, input/harness/generated source hashes,
per-profile paths, and actual test output. Receipt byte hashes are
observations, not deterministic golden hashes (timings vary).

The GPUProcess control preserves the independent review's mock factory
matrix (review task NURALOUMI-NURALOUMI-WPE-REINTEGRATION-INDEPENDENT-REVIEW-2-20261202-4D3AFF):
compile the actual extracted GPUProcess method with USE_GBM 0 and 1;
validate display publication, fallback, terminal no-display and call counts.
It is not a full native WebKit process test. The GBM adapter models the
current downstream return-null policy and valid native-sharing identity;
it does not certify unresolved factory/DRM/pbuffer policy. If these
policies change, revise the explicit adapter and expectations with
positive and falsifying controls rather than masking failures.

Required independent review for this new tool, native WPE/GTK/ARMv7 and
device qualification remain separate. No runtime, CI, or publication
changes in this branch.
