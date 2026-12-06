# Menu touch semantics and hardware feedback — host pass 2026-12-06

## Scope

Owner reported missing outside-touch dismissal, premature closing inside menus,
and missing Slider open/close and brightness/volume level notifications. This
pass is host-only, isolated from the ongoing SL101 video/GPU qualification.
No deployment, SSH operation, running-session change, CI dispatch or publication.

## Semantics and source findings

- Both panel-owned and standalone menus used the same `outside_press` policy
  for blank-space presses inside the surface. The shared policy now separates
  `inside_blank_press` (default false) from actual backdrop dismissal.
- Backdrop dismisses only on primary pointer press or touch-down. Blank,
  disabled and informational rows are not dismissal targets by default.
- A reused touch ID clears its previous pressed target before recording a new
  one. Matching down/up, scroll cancellation and synthesized-pointer suppression
  remain in place. Successful one-shot navigation still closes; provider
  adjustments, toggles, tabs and submenus remain open.
- On Grate/GLES2 the existing output-sized alpha backdrop was deliberately
  suppressed pending graphics qualification. A separate `grate_backdrop` opt-in
  now enables the existing outside-dismiss mechanism for a guarded trial;
  the default remains false to avoid silently removing the graphics safety gate.
  This is not a claim that outside dismissal on the current SL101 is fixed.

```toml
[menu_dismissal]
outside_press = true
inside_blank_press = false
after_one_shot_action = true
# Only in the separately admitted Grate backdrop trial:
grate_backdrop = true
```

## Hardware feedback

The existing opt-in, bounded `nuraloumi-hardware-observer` now reads the actual
EV_SW capability and current state on its explicitly selected read-only event
FD before debouncing. Unsupported switch, missing state and invalid polarity
fail closed. SYN_DROPPED resets the debouncer/key gate and resynchronizes after
SYN_REPORT. No automatic hardware mapping or device grabbing.

- Slider: report debounced open/closed transitions, not initial baseline.
- Volume and brightness: mapped up/down keys (including repeats) schedule a
  trailing 180 ms provider readback; use actual wpctl/backlight values, not
  requested increments. The numeric scale is 0–100; amplification is labeled,
  mute is explicit, unavailable readings never become 0%. Display power keys
  remain separate roles and are not assumed to be brightness keys.
- Notify via existing bounded local panel IPC, distinguishing accepted,
  intentionally suppressed, busy, and failed. A busy toast slot does not
  disable subsequent feedback. Queue maximum eight entries, expiry eight
  seconds, retry at most every 250 ms, bounded attempt/acceptance budgets.
  Latest pending volume/brightness replaces the previous pending value;
  discrete slider transitions retain order subject to the queue limits.
- The existing IPC is a one-shot visual banner path, not a notification-history
  guarantee. Center-open suppression is respected. Actual displayed pixels,
  hardware mapping/polarity, input permission, notification transport and
  long-running service activation remain physical acceptance tasks.

## Verification

Generic host/offline, no device artifacts or live desktop mutations:

- `cargo test --workspace --offline -j2` with incremental off and debug info 0:
  726 passed, 0 failed, 1 ignored.
- `cargo clippy --workspace --all-targets --offline -j2 -- -D warnings`: pass.
- `git diff --check`: pass.
- Regression cases: legacy config defaults, opt-in and disabled Grate backdrop,
  inside blank non-dismissal, one-shot vs adjustment distinction, reused touch
  ID and unmatched release, supported switch bits/polarity/non-evdev negative,
  numeric bounds, unavailable level, mute/amplification, repeat coalescing,
  busy-toast ordered delivery, stale expiry, permanent transport failure and
  actual IPC reply shapes. Existing debounce/scroll/input tests retained.

## Next physical acceptance (not performed)

1. With the device lane free, test the exact host-reviewed build under the
   existing guarded admission, using Grate opt-in only for that trial. Touch
   outside, blank padding, disabled rows, tabs, adjustments and scroll; verify
   no click-through or unwanted close and no browser/graphics regression.
2. Physically establish the extcon switch mapping and polarity (closed/open/
   closed/open), key mappings and read-only input permission. Do not infer the
   polarity from the single historical static SW_TABLET_MODE observation.
3. Run bounded `--notify` observer with verified mappings; observe actual toast
   pixels and correct 0–100 provider readbacks, both slider transitions, hold/
   repeat, busy-toasts, missing source and notification-center suppression.
4. Only then enable a persistent device service or promote the Grate backdrop
   profile; no autoactivation or release changes are included here.
