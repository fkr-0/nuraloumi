#!/bin/sh
# Physical Grate EGL -> Wayland -> Sway control, private and bounded.
set -eu
out=${1:?private run directory required}
case "$out" in */.local/state/nura-grate-wayland-control-20261130/run-*|.local/state/nura-grate-wayland-control-20261130/run-*) ;; *) exit 65 ;; esac
test "$(id -u)" -eq 10000
test "$(uname -m)" = armv7l
test "$(hostname)" = sl101-nura
test -S /run/sl101-desktop-user/wayland-1
test "$(pgrep -x sl101-sway | wc -l)" -eq 1
test "$(pgrep -x wayvnc | wc -l)" -eq 1
test -r "$out/nurabrowser_egl_swap_roi_probe.c"
command -v timeout >/dev/null
base=/home/user/.local/state/nura-sandbox-qualification-20261127
if test -r /run/lock/sl101-nura-qualification.lock; then
    exec 9</run/lock/sl101-nura-qualification.lock
else
    exec 9>"$base/qualification.lock"
fi
flock -n -x 9 || { echo QUAL_FAIL_LOCK_BUSY; exit 75; }
if pgrep -x WPEWebProcess >/dev/null; then echo QUAL_FAIL_OTHER_WEBPROCESS; exit 75; fi
before_release=$(readlink -f /opt/nuraloumi/current)
before_sway=$(pgrep -x sl101-sway)
before_vnc=$(pgrep -x wayvnc)
child=
finish() {
    trap - EXIT HUP INT TERM
    if test -n "$child"; then kill -TERM "$child" 2>/dev/null || true; wait "$child" 2>/dev/null || true; fi
    echo "PRODUCTION_UNCHANGED=$([ "$(readlink -f /opt/nuraloumi/current)" = "$before_release" ] && echo yes || echo no)"
    echo "SWAY_UNCHANGED=$([ "$(pgrep -x sl101-sway)" = "$before_sway" ] && echo yes || echo no)"
    echo "WAYVNC_UNCHANGED=$([ "$(pgrep -x wayvnc)" = "$before_vnc" ] && echo yes || echo no)"
    echo "CONTROL_EVIDENCE=$out"
}
trap finish EXIT HUP INT TERM
gcc -shared -fPIC -O2 -Wall -Wextra -Werror -o "$out/egl-roi.so" \
    "$out/nurabrowser_egl_swap_roi_probe.c" -ldl
printf 'KERNEL=%s\n' "$(uname -r)"
printf 'SOURCE_SHA256=%s\n' "$(sha256sum "$out/nurabrowser_egl_swap_roi_probe.c" | cut -d ' ' -f1)"
printf 'PROBE_SHA256=%s\n' "$(sha256sum "$out/egl-roi.so" | cut -d ' ' -f1)"
export XDG_RUNTIME_DIR=/run/sl101-desktop-user
export WAYLAND_DISPLAY=wayland-1
export WAYLAND_DEBUG=client
export LD_LIBRARY_PATH=/usr/local/lib/sl101-libdrm-import-lists-5b06215a2876fec6:/opt/grate-mesa25-musl-prod70-20261109/lib
export LIBGL_DRIVERS_PATH=/opt/grate-mesa25-musl-prod70-20261109/lib
export MESA_LOADER_DRIVER_OVERRIDE=grate
export LIBGL_ALWAYS_SOFTWARE=0
export NURA_SWAP_ROI_LOG="$out/source.jsonl"
export LD_PRELOAD="$out/egl-roi.so"
timeout -s TERM -k 2s 12s weston-simple-egl > "$out/client.log" 2>&1 &
child=$!
sleep 3
kill -0 "$child" || { echo QUAL_FAIL_CLIENT_EXIT; exit 1; }
for sample in 1 2 3 4; do
    grim -o LVDS-1 "$out/sway-$sample.png" 2>>"$out/grim.log" || true
    sleep 2
done
echo "SOURCE_ROWS=$(wc -l < "$out/source.jsonl")"
echo "SCREENSHOTS=$(find "$out" -maxdepth 1 -name 'sway-*.png' | wc -l)"
echo "CPU_TEMP=$(cat /sys/class/thermal/thermal_zone1/temp)"
echo "MEM_AVAILABLE=$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
