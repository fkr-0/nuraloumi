#!/bin/bash
# Run only the standalone hardware EGL/Wayland control; not a browser pass.
set -euo pipefail
cd "$(dirname "$0")/.."
target=${NURA_SL101_SSH_TARGET:?set the approved SL101 SSH target}
remote_state=${NURA_SL101_PRIVATE_STATE_ROOT:-.local/state}
case "$remote_state" in
    .local/state) ;;
    *) echo 'Unsupported private state root' >&2; exit 65 ;;
esac
root="$remote_state/nura-grate-wayland-control-20261130"
ssh -o BatchMode=yes -o ConnectTimeout=5 "$target" "mkdir -p '$root'"
out=$(ssh -o BatchMode=yes "$target" "mktemp -d '$root/run-XXXXXX'")
case "$out" in "$root"/run-*) ;; *) exit 65 ;; esac
scp -q scripts/nurabrowser_egl_swap_roi_probe.c \
    scripts/nurabrowser_grate_wayland_control_device.sh "$target:$out/"
ssh -o BatchMode=yes "$target" "sh '$out/nurabrowser_grate_wayland_control_device.sh' '$out'"
local_out="local-state/operator-live-video-20261130/$(basename "$out")"
mkdir -p "$local_out"
scp -q "$target:$out/source.jsonl" "$target:$out/client.log" \
    "$target:$out/sway-1.png" "$target:$out/sway-2.png" \
    "$target:$out/sway-3.png" "$target:$out/sway-4.png" "$local_out/"
echo "LOCAL_EVIDENCE=$local_out"
