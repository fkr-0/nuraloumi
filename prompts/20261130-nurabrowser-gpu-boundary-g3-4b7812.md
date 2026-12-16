# G3 — instrument actual WPE source-to-Sway DMA-BUF boundary

Parent OCP: `NURALOUMI-20261130-SL101-GPU-BOUNDARY-G2-F8B029-20261130-4B7812`.
Generation G3; `relength_remaining: 1`; parallel 1; priority 96.
Repo nuraloumi. Read AGENTS.md and
`docs/qualification/NURABROWSER-GPU-BOUNDARY-G2-4B7812-20261130.md`.
Durable OCP identity must be assigned by native chatgpt-ops; do not create
legacy next.md.

The physical source-FBO oracle now proves genuine 24 Hz changing Grate/Tegra
pixel readback on `.106` (72 frames, 4096 nonblack pixels/frame) with a
black control and llvmpipe control. It is a *separate pbuffer*, not evidence
that WPE/GstGL exports pixels into Sway.

Implement the smallest bounded actual WPE/Wayland source ownership
instrumentation in the private CI-46192624297 candidate: source FBO
`glReadPixels` with monotonic timestamps, real GL identity, DMA-BUF
format/modifier/stride/fence/commit/release, and independently captured
Sway-owned window ROI with the same monotonic clock. Establish exact process,
window and test-frame correlation; run an explicit black or software
falsification. Feed only real independently traceable JSON into
`scripts/nurabrowser_gpu_boundary_discriminator.py`. Fix the first proven
loss boundary and retest private candidate. Synthetic positive never equals
physical PASS. If visibly animated Grate pixels actually survive compositor,
open original Tagesschau livestream webpage and activate Play. Require 60
consecutive seconds of compositor-presented receipts satisfying
`scripts/nurabrowser_gpu_presentation_gate.py` (average >=20 fps; rolling
5s >=15 fps; no still gap >1s). Only after 60s PASS attempt a 1800s soak
with thermal/resource aborts.

Owner permits read/write on the known physical `.106` for isolated testing
with existing trusted SSH identity and exclusive playback. Preserve private
versioned candidate, rollback hashes, no-NEON ABI, live release, Sway,
WayVNC and resources. No reboot, firmware/kernel changes, cache prune,
full rebuild or production promotion. Preserve working artifacts and other
agents' changes. Use ws-bridge and project coordination.

Deliver new reproducible source, physical run IDs, independent provenance,
positive and falsifying negatives, hashes, exact rollback and unique gap or
PASS report, tests and canonical checkpoint. If unmet, dispatch exactly one
narrower G4 using native ABC/OCP, `relength_remaining: 0`, and a new durable
prompt; if unavailable preserve its prompt with an UNSENT receipt.

Mandatory artifact-or-follow-up contract (relength_remaining: 1,
generation: G3). Deliver a NEW durable, independently reproducible
satisfaction-level artifact appropriate to the task, with exact owner paths,
positive verification, a falsifying negative where applicable, and test or
source receipts. A prose-only recap, fabricated proof, synthetic evidence
misrepresented as production, or an unverified worker claim does not satisfy
the task. If no such artifact can be produced, record the smallest exact
unresolved fact, attempted evidence and a runnable acceptance test in a
unique gap report. If N is greater than zero, create and actually dispatch
exactly one narrowly scoped canonical OCP child with N-1, G+1, preserving
all boundaries and evidence. Never dispatch siblings or self-retry. When
delivery is blocked, preserve unique prompt and exact UNSENT/uncertain
receipt, without duplicate sends. On satisfaction checkpoint COMPLETE.
