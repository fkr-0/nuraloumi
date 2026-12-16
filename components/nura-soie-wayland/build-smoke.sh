#!/bin/sh
# Runs inside a disposable Docker build environment. SOIE_SRC must be a
# writable, verified upstream checkout/extraction, not a shared repository.
set -eu
: "${SOIE_SRC:?pinned Soie source required}"
: "${OUT:?isolated output required}"
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$OUT"
proto=$(pkg-config --variable=pkgdatadir wayland-protocols)/stable/xdg-shell/xdg-shell.xml
wayland-scanner client-header "$proto" "$OUT/xdg-shell-client.h"
wayland-scanner private-code "$proto" "$OUT/xdg-shell-protocol.c"
make -C "$SOIE_SRC" -j2 HARFBUZZ=0 lib/libsoie.a shell/shell.o shell/net.o shell/fetch.o shell/debug.o shell/settings.o shell/auth.o shell/cache.o
# No EGL, X11, GTK or WPE dependencies on this target.
cc -std=c11 -O2 -Wall -Wextra -Werror ${SMOKE_CFLAGS:-} -I"$OUT" -I"$SOIE_SRC/lib" -I"$SOIE_SRC/shell" \
    $(pkg-config --cflags wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    "$here/surface.c" "$here/smoke.c" "$OUT/xdg-shell-protocol.c" \
    "$SOIE_SRC"/shell/*.o "$SOIE_SRC/lib/libsoie.a" \
    $(pkg-config --libs wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    $(pkg-config --exists libbrotlidec && pkg-config --libs libbrotlidec || true) \
    -ljpeg -lm -ldl -lpthread -o "$OUT/nurasoie-wayland-smoke"
# State-level test links the same Soie objects and includes private callbacks.
cc -std=c11 -O2 -Wall -Wextra -Werror ${SMOKE_CFLAGS:-} -I"$OUT" -I"$SOIE_SRC/lib" -I"$SOIE_SRC/shell" \
    $(pkg-config --cflags wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    "$here/smoke-state.c" "$OUT/xdg-shell-protocol.c" \
    "$SOIE_SRC"/shell/*.o "$SOIE_SRC/lib/libsoie.a" \
    $(pkg-config --libs wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    $(pkg-config --exists libbrotlidec && pkg-config --libs libbrotlidec || true) \
    -ljpeg -lm -ldl -lpthread -o "$OUT/nurasoie-wayland-state-smoke"
# Test-only virtual pointer, generated from separately pinned upstream XML.
: "${WLR_POINTER_XML:?pinned wlr virtual pointer protocol required}"
wayland-scanner client-header "$WLR_POINTER_XML" "$OUT/wlr-pointer-client.h"
wayland-scanner private-code "$WLR_POINTER_XML" "$OUT/wlr-pointer-protocol.c"
cc -std=c11 -O2 -Wall -Wextra -Werror -I"$OUT" \
    $(pkg-config --cflags wayland-client) "$here/smoke-pointer.c" \
    "$OUT/wlr-pointer-protocol.c" $(pkg-config --libs wayland-client) -o "$OUT/smoke-pointer"
