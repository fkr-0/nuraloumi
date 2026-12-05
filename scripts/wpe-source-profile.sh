#!/bin/sh
# Explicit source profile; invoked by the actual producer and offline replay.
set -eu
mode="$1"
root="$2"
case "$mode" in plan|apply) ;; *) echo 'invalid source profile operation' >&2; exit 2;; esac
depth=${CI_WPE_DEPTH_PATCH-1}
live=${CI_WPE_LIVE_PATCH-0}
jit=${CI_WPE_BASELINE_JIT-0}
presentation=${CI_WPE_PRESENTATION_TRACE-0}
for value in "$depth" "$live" "$jit" "$presentation"; do
  case "$value" in 0|1) ;; *) echo 'source profile options must be 0 or 1' >&2; exit 2;; esac
done
if [ "$jit" = 1 ]; then jit_cmake=ON; else jit_cmake=OFF; fi
printf 'depth=%s\nlive=%s\njit=%s\ncmake_jit=%s\nruntime_jit_default=OFF\n' "$depth" "$live" "$jit" "$jit_cmake"
select_patch() {
  [ "$1" = 1 ] || return 0
  name="$2"
  file="$root/patches/wpewebkit-2.54.2/$name"
  test -s "$file" || { echo "missing selected patch: $name" >&2; exit 2; }
  printf 'patch=%s %s\n' "$name" "$(sha256sum < "$file" | cut -d ' ' -f1)"
  if [ "$mode" = apply ]; then
    patch -d "$3" -p1 --forward --batch --fuzz=0 --dry-run < "$file" >&2
    patch -d "$3" -p1 --forward --batch --fuzz=0 < "$file" >&2
  fi
}
select_patch "$depth" 0001-acceleratedsurface-depth-only-fallback.patch "${3:-}"
select_patch "$live" 0002-gstreamer-live-seekable-range.patch "${3:-}"
select_patch "$jit" 0003-jsc-reenable-armv7-baseline-jit.patch "${3:-}"

# Diagnostic instrumentation is compiled independently; both runtime switches default off.
select_patch 1 0004-texturemapper-repaint-discriminator.patch "${3:-}"

# Diagnostic candidate only; preserve the normal source-profile hash.
select_patch "$presentation" 0005-presentation-boundary-trace.patch "${3:-}"
