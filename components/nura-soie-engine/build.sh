#!/bin/sh
# Inside the selected local Docker SDK only. S1 provides the verified source;
# S3 provides the independent page-only surface. No clone/build on the host.
set -eu
: "${SOIE_SRC:?pinned patched Soie source required}"
: "${SOIE_SURFACE:?S3 surface source directory required}"
: "${OUT:?isolated output required}"
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
CC=${CC:-cc}
# Upstream Makefile also invokes pkg-config by name: select target metadata
# through PKG_CONFIG_LIBDIR/PKG_CONFIG_SYSROOT_DIR or the SDK PATH, not only
# a separate final-link command. Resolve required dependencies before make.
command -v "$CC" >/dev/null
packages="json-glib-1.0 wayland-client xkbcommon freetype2 libpng gnutls zlib"
pkg_cflags=$(pkg-config --cflags $packages)
pkg_libs=$(pkg-config --libs $packages)
brotli_libs=
if pkg-config --exists libbrotlidec; then
    brotli_libs=$(pkg-config --libs libbrotlidec)
fi
# wayland-scanner and the XML are build-host tools/data, not target code.
if [ -n "${XDG_SHELL_XML:-}" ]; then
    proto=$XDG_SHELL_XML
else
    proto=$(pkg-config --variable=pkgdatadir wayland-protocols)/stable/xdg-shell/xdg-shell.xml
fi
test -r "$proto"
mkdir -p "$OUT"
wayland-scanner client-header "$proto" "$OUT/xdg-shell-client.h"
wayland-scanner private-code "$proto" "$OUT/xdg-shell-protocol.c"
# Upstream shell is not in the installed public libsoie ABI. Use its exact
# source objects from the same pin and ABI, no independent copy of the engine.
lib="$SOIE_SRC/lib/libsoie.a"
target=lib/libsoie.a
output=nurasoie-core
qualification=
if [ -n "${SOIE_JS1_LIB_DIR:-}" ]; then
    # The producer's verified shared library and extension must use a single
    # extension registry. Never link the extension into a separate static copy.
    lib="$SOIE_JS1_LIB_DIR/libsoie.so.0"
    test -r "$lib"
    test -r "$SOIE_JS1_LIB_DIR/soie/ext/script.so"
    target=
    qualification=-DNURASOIE_JS1_QUALIFICATION=1
    output=nurasoie-core-js1-test
fi
make -C "$SOIE_SRC" -j2 CC="$CC" HARFBUZZ=0 INTL_LIBS="${INTL_LIBS:-}" $target shell/shell.o shell/net.o shell/fetch.o shell/debug.o shell/settings.o shell/auth.o shell/cache.o
"$CC" -std=c11 -O2 -Wall -Wextra -Werror ${CFLAGS:-} \
    $qualification \
    -I"$OUT" -I"$SOIE_SURFACE" -I"$SOIE_SRC/lib" -I"$SOIE_SRC/shell" \
    $pkg_cflags \
    "$here/engine.c" "$SOIE_SURFACE/surface.c" "$OUT/xdg-shell-protocol.c" \
    "$SOIE_SRC"/shell/shell.o "$SOIE_SRC"/shell/net.o "$SOIE_SRC"/shell/fetch.o \
    "$SOIE_SRC"/shell/debug.o "$SOIE_SRC"/shell/settings.o "$SOIE_SRC"/shell/auth.o "$SOIE_SRC"/shell/cache.o \
    "$lib" \
    $pkg_libs $brotli_libs \
    -ljpeg -lm -ldl -lpthread ${INTL_LIBS:-} ${LDFLAGS:-} -o "$OUT/$output"
