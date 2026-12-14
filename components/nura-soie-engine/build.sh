#!/bin/sh
# Inside the selected local Docker SDK only. S1 provides the verified source;
# S3 provides the independent page-only surface. No clone/build on the host.
set -eu
: "${SOIE_SRC:?pinned patched Soie source required}"
: "${SOIE_SURFACE:?S3 surface source directory required}"
: "${OUT:?isolated output required}"
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$OUT"
proto=$(pkg-config --variable=pkgdatadir wayland-protocols)/stable/xdg-shell/xdg-shell.xml
wayland-scanner client-header "$proto" "$OUT/xdg-shell-client.h"
wayland-scanner private-code "$proto" "$OUT/xdg-shell-protocol.c"
# Upstream shell is not in the installed public libsoie ABI. Use its exact
# source objects from the same pin and ABI, no independent copy of the engine.
make -C "$SOIE_SRC" -j2 HARFBUZZ=0 INTL_LIBS="${INTL_LIBS:-}" lib/libsoie.a shell/shell.o shell/net.o shell/fetch.o shell/debug.o shell/settings.o shell/auth.o shell/cache.o
cc -std=c11 -O2 -Wall -Wextra -Werror ${CFLAGS:-} \
    -I"$OUT" -I"$SOIE_SURFACE" -I"$SOIE_SRC/lib" -I"$SOIE_SRC/shell" \
    $(pkg-config --cflags json-glib-1.0 wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    "$here/engine.c" "$SOIE_SURFACE/surface.c" "$OUT/xdg-shell-protocol.c" \
    "$SOIE_SRC"/shell/shell.o "$SOIE_SRC"/shell/net.o "$SOIE_SRC"/shell/fetch.o \
    "$SOIE_SRC"/shell/debug.o "$SOIE_SRC"/shell/settings.o "$SOIE_SRC"/shell/auth.o "$SOIE_SRC"/shell/cache.o \
    "$SOIE_SRC/lib/libsoie.a" \
    $(pkg-config --libs json-glib-1.0 wayland-client xkbcommon freetype2 libpng gnutls zlib) \
    $(pkg-config --exists libbrotlidec && pkg-config --libs libbrotlidec || true) \
    -ljpeg -lm -ldl -lpthread ${INTL_LIBS:-} ${LDFLAGS:-} -o "$OUT/nurasoie-core"
