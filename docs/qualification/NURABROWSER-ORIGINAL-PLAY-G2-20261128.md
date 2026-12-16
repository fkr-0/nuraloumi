# NuraBrowser G2 original Play — custody gap

OCP `NURALOUMI-NURABROWSER-G2-ORIGINAL-SOURCE-9AB2CE-20261128-03AB6B`; parent `NURALOUMI-NURALOUMI-20261128-ORIGINAL-PLAY-SOURCE-G1-A294B-20261128-9AB2CE`, parent artifact `692732c3e5e8f1586d552099d556563655784b65`.

## BLOCKED / UNKNOWN / DEVICE_NOT_RUN

No pre-authorized, independently attested original physical Play event source was found. The current UID cannot read original evdev, and logs provide no individual physical click tuple. No original Play was performed; no device 60s run, root escalation, input membership, Sway/WayVNC modification, injected event, reboot or release.

## Direct read-only receipts, 2026-11-28

`ssh -o BatchMode=yes -o ConnectTimeout=5 sl101` succeeded. `id`: uid/gid 10000; groups wheel/audio/video/netdev/plugdev/seat/sl101-browser/user, not input. `stat -c '%n %U:%G %a' /dev/input/event*` returned event0..event7 `root:input 660`. `command -v libinput` returned no program. `ps` showed Sway PID 1437 and WayVNC PID 1484 (ephemeral). Readable `/var/log/sl101-desktop.log` contained libinput lag for Atmel touchscreen event0 and keyd event6, plus compositor warnings, **not** signed physical event serials or Sway Play target binding. `/run/user/10000` listed only `openrc`; absence of a route there does not establish global absence.

Parent commit `692732c` contains the G1 offline verifier and eight structural tests, not a source observer. Its static PNG SHA `b431263467b2cbafe435e2227f56cb5a340c8cde99958ca60e6255c98ad39f05` does not prove video motion. Lane A same-candidate SHA, `HOST_MEDIA_PREFLIGHT=PASS`, exclusive lock, safety and fresh compositor pixels were not established in G2; fail closed independently of event custody.

## Smallest outstanding authorization

Owner must explicitly authorize a **read-only original evdev/libinput event observer** (or identify an already authorized observer), plus independent key custodian. Scope it to one physical touchscreen Play-release observation; require actual Sway target/window binding, source executable digest and PID/start ticks, compositor PID/start ticks, monotonic serial/window, unique nonce/session and lane A's independently pinned candidate SHA. Detached signature and public-key SHA must be independently authenticated; a self-issued key or WebKit playingEvent is insufficient. No new access right is inferred by this report.

## Executable checks and falsifiers

Read-only identity/permission preflight (safe to repeat):

    ssh -o BatchMode=yes -o ConnectTimeout=5 sl101 'id; stat -c "%n %U:%G %a" /dev/input/event*; command -v libinput || true; ps -eo pid,user,comm,args | grep -E "[s]way|[w]ayvnc|[l]ibinput"'

Expected negative: uid10000 lacks input and event0 is root:input 0660, so do not claim evdev source custody; libinput lag is not a click. In a checkout containing parent commit `692732c`, offline contract fixture:

    python3 -m unittest scripts/test_nurabrowser_original_play_gate_g1.py -v

Once externally attested real records **and separately gathered expected binding** exist:

    python3 scripts/nurabrowser_original_play_gate_g1.py --record RECORD.json --signature RECORD.sig --public-key OWNER_PINNED_SOURCE.pem --pinned-key-sha256 OWNER_SUPPLIED_SHA256 --expected INDEPENDENT_SESSION_BINDING.json

Positive requires `HOST_ORIGINAL_SOURCE_CONTRACT=PASS`, which alone **still means DEVICE_NOT_RUN**. Falsifiers: unpinned key, altered signature, synthetic/DOM-only event, replayed serial, wrong session/nonce/candidate or source/compositor identity must reject with code 2. Do not synthesize record or expected values. Only after independent candidate/media, compositor freshness, safety, owner and exclusive lock PASS may one private 60s run be considered; abort conditions remain those of the parent task.

`relength_remaining=0`: no descendant dispatch; stop at this gap.
