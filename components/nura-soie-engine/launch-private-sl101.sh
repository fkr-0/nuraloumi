#!/bin/sh
# Use only on the owner's SL101. No installed files or services are changed.
set -eu
umask 077
die() { printf '%s\n' "$*" >&2; exit 1; }
root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)
[ "$(id -u)" = 10000 ] || die "Expected SL101 desktop user"
[ "$(hostname)" = sl101-nura ] || die "Unexpected host"
[ "$(uname -m)" = armv7l ] || die "Unexpected architecture"
[ "$(tr -d '\000' </proc/device-tree/model)" = 'ASUS Eee Pad Slider SL101' ] || die "Unexpected board"
[ "$(stat -c '%u:%a' "$root")" = 10000:700 ] || die "Bundle must be owned by user, mode 0700"
cd "$root"
sha256sum -c SHA256SUMS
lock=/run/user/10000/sl101-graphics.lock
[ -f "$lock" ] || die "Missing shared graphics lock"
exec 9<"$lock"
flock -n 9 || die "Graphics lane busy"
browser_processes() {
    ps -eo pid,comm | awk '$2 ~ /^(nurabrowser|WPEWebProcess|nurasoie-core|nuraloumi-brows)/ {print}'
}
[ -z "$(browser_processes)" ] || die "Another browser process exists"
display=/run/sl101-desktop-user/wayland-1
[ -S "$display" ] || die "Expected desktop Wayland socket missing"
[ "$(stat -c %u "$display")" = 10000 ] || die "Unexpected display owner"
# Loader preflight on the installed ABI, without changing libraries.
unset LD_LIBRARY_PATH LD_PRELOAD
for binary in nuraloumi-browser nurasoie-core; do
    /lib/ld-musl-armhf.so.1 --list "$root/$binary" || die "Loader closure failed: $binary"
done
run=$(mktemp -d "$root/run.XXXXXX")
mkdir "$run/home"
snapshot() {
    readlink /opt/nuraloumi/current
    ps -eo pid,comm | awk '$2 == "sl101-sway" || $2 == "sway" || $2 == "wayvnc" {print}'
}
kernel_count() {
    if dmesg >"$run/kernel.tmp" 2>/dev/null; then :
    elif sudo -n dmesg >"$run/kernel.tmp" 2>/dev/null; then :
    else return 1
    fi
    grep -Ec 'BUG:|Bad page|Oops' "$run/kernel.tmp" || :
    rm -f "$run/kernel.tmp"
}
snapshot >"$run/before.txt"
kernel_count >"$run/kernel-before.txt" || die "Kernel log unavailable"
finish() {
    rc=$?
    trap - EXIT
    snapshot >"$run/after.txt"
    kernel_count >"$run/kernel-after.txt" || rc=1
    cmp -s "$run/before.txt" "$run/after.txt" || { echo "Desktop invariant changed" >&2; rc=1; }
    cmp -s "$run/kernel-before.txt" "$run/kernel-after.txt" || { echo "Kernel incident count changed" >&2; rc=1; }
    [ -z "$(browser_processes)" ] || { echo "Browser process remains; retain runtime for diagnosis" >&2; rc=1; }
    printf 'Private evidence: %s\n' "$run"
    exit "$rc"
}
trap finish EXIT
# Foreground ordinary application, explicit private backend; close normally.
# No production sandbox qualification: use controlled fixture pages only.
env -i PATH=/usr/bin:/bin:/usr/sbin:/sbin LANG=C.UTF-8 HOME="$run/home" \
    XDG_RUNTIME_DIR="$run" WAYLAND_DISPLAY="$display" \
    NURABROWSER_BACKEND=soie NURABROWSER_SOIE_PRIVATE_ROOT="$root" \
    "$root/nuraloumi-browser"
