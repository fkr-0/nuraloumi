#!/bin/sh
# Build and execute only in a disposable Docker container.
set -eu
test -f /.dockerenv && test "$(id -u)" = 0
: "${OUT:?isolated output required}"
: "${SOIE_SRC:?writable pinned patched source required}"
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$OUT"
proto=$(pkg-config --variable=pkgdatadir wayland-protocols)/stable/xdg-shell/xdg-shell.xml
wayland-scanner client-header "$proto" "$OUT/xdg-shell-client.h"
wayland-scanner private-code "$proto" "$OUT/xdg-shell-protocol.c"
make -C "$SOIE_SRC" -j2 HARFBUZZ=0 lib/libsoie.a shell/shell.o shell/net.o shell/fetch.o shell/debug.o shell/settings.o shell/auth.o shell/cache.o
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$OUT" -I"$SOIE_SRC/lib" -I"$SOIE_SRC/shell" \
    $(pkg-config --cflags wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    "$here/smoke-touch.c" "$OUT/xdg-shell-protocol.c" \
    "$SOIE_SRC"/shell/*.o "$SOIE_SRC/lib/libsoie.a" \
    $(pkg-config --libs wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    $(pkg-config --exists libbrotlidec && pkg-config --libs libbrotlidec || true) \
    -ljpeg -lm -ldl -lpthread -o "$OUT/smoke-touch"
cc -std=c11 -O2 -Wall -Wextra -Werror -DWLR_USE_UNSTABLE \
    $(pkg-config --cflags wlroots-0.20 wayland-server) "$here/touch-compositor.c" \
    $(pkg-config --libs wlroots-0.20 wayland-server) -o "$OUT/touch-compositor"
runtime=$(mktemp -d)
chmod 755 "$runtime"
mkdir "$runtime/home" "$runtime/xdg"
chown nobody:nogroup "$runtime/home" "$runtime/xdg"
chmod 700 "$runtime/xdg"
cp "$OUT/smoke-touch" "$runtime/client"
cp "$OUT/touch-compositor" "$runtime/compositor"
pid=
cleanup() {
    if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
    rm -rf "$runtime"
}
trap cleanup EXIT
as_user() { runuser -u nobody -- env HOME="$runtime/home" XDG_RUNTIME_DIR="$runtime/xdg" WAYLAND_DISPLAY=wayland-touch-smoke "$@"; }
as_user timeout 15 "$runtime/compositor" > "$OUT/touch-compositor.log" 2>&1 &
pid=$!
i=0
while [ ! -S "$runtime/xdg/wayland-touch-smoke" ]; do
    i=$((i+1)); [ "$i" -lt 100 ] || { cat "$OUT/touch-compositor.log"; exit 1; }; sleep .1
done
as_user env WAYLAND_DEBUG=client timeout 12 "$runtime/client" > "$OUT/touch-client.log" 2>&1
wait "$pid"
pid=
grep 'wire_touch_.*=PASS' "$OUT/touch-client.log"
grep -q 'wire_touch_cancel_no_focus=PASS' "$OUT/touch-client.log"
grep -q 'wire_touch_tap_focus=PASS' "$OUT/touch-client.log"
grep -q 'wire_touch_drag_scroll=PASS' "$OUT/touch-client.log"
grep -q 'wire_touch_drag_cancel=PASS' "$OUT/touch-client.log"
# Require actual wire events, not just the client-side state markers.
[ "$(grep -c 'wl_touch.*cancel()' "$OUT/touch-client.log")" -eq 2 ]
[ "$(grep -c 'wl_touch.*down(' "$OUT/touch-client.log")" -eq 4 ]
[ "$(grep -c 'wl_touch.*motion(' "$OUT/touch-client.log")" -eq 4 ]
[ "$(grep -c 'wl_touch.*up(' "$OUT/touch-client.log")" -eq 2 ]
cat "$OUT/touch-compositor.log"
