#!/bin/sh
# Debian 13 (trixie) native ARMv7 hard-float (glibc) *candidate* builder. Not a qualified runtime producer.
# Twin of ci-build-nurabrowser-wpe-glibc.sh: same source pin, patches and Tegra2 flags, Debian userspace,
# so the engine and WPE match the tablet's own glibc/ICU (no private libc root needed).
# Called inside an isolated linux/arm/v7 container with /work read-only, /out writable.
set -eu

case "${CI_SOURCE_SHA:-}" in
  ????????????????????????????????????????)
    printf '%s' "$CI_SOURCE_SHA" | grep -Eq '^[0-9a-f]{40}$' ||
      { echo 'invalid source commit' >&2; exit 2; } ;;
  *) echo 'missing full source commit' >&2; exit 2 ;;
esac
test -f /work/target/wpe-source/wpewebkit-2.54.2.tar.xz
test -d /work/components/nura-browser-engine
test -d /out
test ! -e /out/stage
case "${CI_WPE_RESUME-0}" in 0|1) ;; *) echo 'invalid resume mode' >&2; exit 2 ;; esac

# Validate the producer selection before installing build dependencies.
producer_plan=$(sh /work/scripts/wpe-producer-profile.sh plan)
producer_profile=$(printf '%s\n' "$producer_plan" | sed -n 's/^producer_profile=//p')
media=$(printf '%s\n' "$producer_plan" | sed -n 's/^cmake_media=//p')
gbm=$(printf '%s\n' "$producer_plan" | sed -n 's/^cmake_gbm=//p')
# Retain the owner's fresh media/GBM rule. Same-profile resume remains
# supported only for browser-only and still binds all patch/package hashes.
if [ "$producer_profile" = sl101-media ] && [ "${CI_WPE_RESUME-0}" = 1 ]; then
  echo 'sl101-media requires a fresh isolated /out' >&2; exit 2
fi
if [ "$media" = ON ] && { [ -e /out/build/webkit ] || [ -e /out/src/wpewebkit-2.54.2 ] || [ -e /out/BUILD-PROVENANCE.txt ]; }; then
  echo 'media builds require a fresh isolated /out (existing build state)' >&2; exit 2
fi
if [ "$producer_profile" = browser-only ]; then
  export CI_WPE_DEPTH_PATCH=${CI_WPE_DEPTH_PATCH-0}
  if [ "${CI_WPE_LIVE_PATCH-0}" != 0 ] || [ "${CI_WPE_PRESENTATION_TRACE-0}" != 0 ] ||
     [ "${CI_WPE_MEDIA_FOLLOWUP_TRACE-0}" != 0 ] || [ "$CI_WPE_DEPTH_PATCH" != 0 ]; then
    echo 'SL101 media/graphics patches require sl101-media' >&2; exit 2
  fi
fi
source_profile=$(sh /work/scripts/wpe-source-profile.sh plan /work)
profile_sha256=$({ printf '%s\n%s\n' "$producer_plan" "$source_profile"; sha256sum /work/scripts/wpe-producer-profile.sh /work/scripts/wpe-source-profile.sh; } | sha256sum | cut -d ' ' -f1)
source_profile_sha256=$(printf '%s\n' "$source_profile" | sha256sum | cut -d ' ' -f1)
target_jit=$(printf '%s\n' "$source_profile" | sed -n 's/^cmake_jit=//p')
printf '%s\n' "$source_profile" > /out/SOURCE-PROFILE.txt
printf '%s\n' "$producer_plan" > /out/PRODUCER-PROFILE.txt

# Build on the target libc/ISA (Debian 13 armhf) rather than mixing sysroots. The container runs
# real ARMv7 userspace; dependencies are explicit.
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq --no-install-recommends \
  build-essential binutils cmake ninja-build pkg-config python3 perl ruby bison flex gperf \
  git curl ca-certificates tar xz-utils meson linux-libc-dev patch unifdef \
  libglib2.0-dev libharfbuzz-dev libicu-dev libjpeg-dev libepoxy-dev \
  libgcrypt20-dev libsoup-3.0-dev libtasn1-6-dev libxkbcommon-dev libxml2-dev libxslt1-dev libhyphen-dev \
  libpng-dev libsqlite3-dev libwebp-dev zlib1g-dev libfreetype-dev libfontconfig-dev \
  libjson-glib-dev libwayland-dev wayland-protocols libegl-dev libgles-dev libgl-dev libgbm-dev libdrm-dev \
  gettext libseccomp-dev bubblewrap xdg-dbus-proxy

if [ "$media" = ON ]; then
  apt-get install -y -qq --no-install-recommends \
    libgstreamer1.0-dev libgstreamer-plugins-base1.0-dev libgstreamer-plugins-bad1.0-dev \
    gstreamer1.0-tools gstreamer1.0-gl gstreamer1.0-plugins-base gstreamer1.0-plugins-good gstreamer1.0-plugins-bad gstreamer1.0-libav
  # Registration, not mere presence of a plugin file.
  for factory in glupload glcolorconvert appsrc decodebin h264parse avdec_h264; do
    gst-inspect-1.0 "$factory" >/dev/null 2>&1 || {
      echo "missing GStreamer factory: $factory" >&2; exit 2;
    }
  done
fi

mkdir -p /out/src /out/build /out/stage
printf '%s  %s\n' \
  f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56 \
  /work/target/wpe-source/wpewebkit-2.54.2.tar.xz | sha256sum -c -

builder_sha256=$(sha256sum /work/scripts/ci-build-nurabrowser-wpe-glibc.sh | cut -d ' ' -f 1)
packages_sha256=$(dpkg-query -W | LC_ALL=C sort | sha256sum | cut -d ' ' -f 1)
if [ "${CI_WPE_RESUME-0}" = 1 ]; then
  # A restored Ninja tree must have precisely the same source, script and
  # Debian package set. Otherwise rebuilding from scratch is mandatory.
  test -s /out/BUILD-PROVENANCE.txt
  grep -Fx "source_sha=$CI_SOURCE_SHA" /out/BUILD-PROVENANCE.txt
  grep -Fx "builder_sha256=$builder_sha256" /out/BUILD-PROVENANCE.txt
  grep -Fx "packages_sha256=$packages_sha256" /out/BUILD-PROVENANCE.txt
  grep -Fx "profile_sha256=$profile_sha256" /out/BUILD-PROVENANCE.txt
  test -s /out/build/webkit/build.ninja
  test -f /out/src/wpewebkit-2.54.2/CMakeLists.txt
  echo 'WPE_RESTORED_NINJA=VERIFIED'
else
  test ! -e /out/BUILD-PROVENANCE.txt
  test ! -e /out/src/wpewebkit-2.54.2
  tar -xJf /work/target/wpe-source/wpewebkit-2.54.2.tar.xz -C /out/src

# WPE 2.54.2 uses DRM_FORMAT_XRGB8888 in the WPEPlatform Wayland DMA-BUF
# backing-store path even when USE_LIBDRM=OFF, but this translation unit does
# not include the UAPI fourcc definitions in that configuration. Keep libdrm
# disabled for the target runtime and make the compile-time dependency explicit.
CI_WPE_SELECTED_GBM="$gbm" python3 - <<'PY'
import os
from pathlib import Path

source = Path("/out/src/wpewebkit-2.54.2/Source/WebKit/UIProcess/wpe/AcceleratedBackingStore.cpp")
text = source.read_text()
needle = '#elif USE(LIBDRM)\n#include <drm_fourcc.h>\n'
replacement = '#else\n#include <libdrm/drm_fourcc.h>\n'
if os.environ['CI_WPE_SELECTED_GBM'] == 'OFF' and replacement not in text:
    if needle not in text:
        raise SystemExit(f"unexpected WPE 2.54.2 source layout: {source}")
    source.write_text(text.replace(needle, replacement, 1))

# Link the Bubblewrap seccomp dependency on the final shared target (glibc has libintl built in).
cmake = source.parents[2] / "CMakeLists.txt"
text = cmake.read_text()
needle = "WEBKIT_FRAMEWORK(WebKit)\n"
link = (
    "if (ENABLE_BUBBLEWRAP_SANDBOX)\n"
    "    target_link_libraries(WebKit PRIVATE Libseccomp::Libseccomp)\n"
    "endif ()\n"
)
if link not in text:
    if text.count(needle) != 1:
        raise SystemExit(f"unexpected WPE 2.54.2 target layout: {cmake}")
    cmake.write_text(text.replace(needle, needle + link, 1))
PY
  # The WPE WebProcess GBM/EGL path is patched by the separately owned lane A.
  if [ "$gbm" = ON ]; then
    test -f /work/scripts/patch_wpe_egl_bootstrap.py || {
    echo 'missing source-backed WPE GBM/EGL bootstrap patch' >&2
    exit 2
  }
    python3 /work/scripts/patch_wpe_egl_bootstrap.py /out/src/wpewebkit-2.54.2
  fi
  # Explicitly selected source patches, after EGL bootstrap.
  sh /work/scripts/wpe-source-profile.sh apply /work /out/src/wpewebkit-2.54.2 > /out/SOURCE-PROFILE.applied
  cmp /out/SOURCE-PROFILE.txt /out/SOURCE-PROFILE.applied
fi

# Tegra2: ARMv7 hardfloat, VFPv3-D16, no NEON or hardware division.
cpu_flags='-O2 -mcpu=cortex-a9 -mfpu=vfpv3-d16 -mfloat-abi=hard -mno-unaligned-access'
export CFLAGS="$cpu_flags"
export CXXFLAGS="$cpu_flags"

# Exercise the exact patched helper on the producer ABI before the expensive build.
if [ "$media" = ON ]; then
  python3 /work/scripts/test_webcodecs_gstreamer_dimensions.py /out/src/wpewebkit-2.54.2 --require-armv7
fi

# An Arm64 kernel exposes aarch64 via uname even to genuine ARMv7 containers.
# WebKitCommon has a supported FORCE_32BIT path for this case: without it,
# WebKit incorrectly selects ARM64 allocator/JSC features for 32-bit objects.
# Explicitly choose the upstream ARM Thumb-2 mimalloc backend as well.
# Production WebKit embeds an absolute process path. It MUST match the
# regular APK install layout; WEBKIT_EXEC_PATH is developer-build-only.
cmake -S /out/src/wpewebkit-2.54.2 -B /out/build/webkit -G Ninja \
  -DPORT=WPE -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX=/usr \
  -DFORCE_32BIT=ON -DUSE_MIMALLOC=ON -DUSE_SYSTEM_MALLOC=OFF \
  -DCMAKE_INSTALL_LIBDIR=lib \
  -DLIBEXEC_INSTALL_DIR=/usr/libexec/nuraloumi/browser/libexec \
  -DENABLE_WPE_PLATFORM=ON -DENABLE_WPE_PLATFORM_WAYLAND=ON \
  -DENABLE_WPE_PLATFORM_HEADLESS=ON -DENABLE_WPE_PLATFORM_DRM=OFF \
  -DENABLE_WPE_LEGACY_API=OFF -DENABLE_BUBBLEWRAP_SANDBOX=ON \
  -DENABLE_GPU_PROCESS=OFF -DUSE_GBM="$gbm" -DUSE_LIBDRM="$gbm" \
  -DENABLE_VIDEO="$media" -DENABLE_WEB_AUDIO="$media" -DENABLE_WEBGL=OFF -DUSE_GSTREAMER="$media" \
  -DUSE_GSTREAMER_GL="$media" \
  -DENABLE_MEDIA_STREAM=OFF -DENABLE_MEDIA_RECORDER=OFF \
  -DENABLE_INTROSPECTION=OFF -DENABLE_DOCUMENTATION=OFF \
  -DENABLE_SPELLCHECK=OFF -DENABLE_SPEECH_SYNTHESIS=OFF \
  -DENABLE_JOURNALD_LOG=OFF -DENABLE_JIT="$target_jit" -DENABLE_DFG_JIT=OFF \
  -DUSE_ATK=OFF -DUSE_FLITE=OFF -DUSE_JPEGXL=OFF \
  -DUSE_AVIF=OFF -DUSE_LCMS=OFF -DUSE_WOFF2=OFF \
  -DUSE_LIBBACKTRACE=OFF -DUSE_SYSTEM_SYSPROF_CAPTURE=OFF -DUSE_SYSTEM_UNIFDEF=OFF
# Fail before the expensive Ninja graph if the kernel's AArch64 identity won
# over our actual ARMv7 userspace ABI, or no bmalloc implementation was chosen.
grep -Fx 'CMAKE_SYSTEM_PROCESSOR:INTERNAL=armv7l' /out/build/webkit/CMakeCache.txt >/dev/null || {
  echo 'WPE CMake did not select the ARMv7 target processor' >&2
  exit 2
}
sh /work/scripts/wpe-producer-profile.sh verify-cache /out/build/webkit/CMakeCache.txt > /out/CMAKE-CAPABILITIES.txt
# Baseline is compile-time opt-in; upstream 32-bit runtime default stays OFF.
# Enable explicitly with JSC_useJIT=true during controlled comparison.
grep -Fx "ENABLE_JIT:BOOL=$target_jit" /out/build/webkit/CMakeCache.txt >/dev/null || {
  echo 'WPE CMake did not select the requested JSC JIT profile' >&2
  exit 2
}
grep -Fx 'ENABLE_DFG_JIT:BOOL=OFF' /out/build/webkit/CMakeCache.txt >/dev/null || {
  echo 'WPE CMake unexpectedly enabled the DFG JIT (Baseline only on Tegra2)' >&2
  exit 2
}
grep -Fx 'USE_MIMALLOC:BOOL=ON' /out/build/webkit/CMakeCache.txt >/dev/null || {
  echo 'WPE CMake did not select the ARMv7 mimalloc backend' >&2
  exit 2
}
grep -Fx 'USE_SYSTEM_MALLOC:BOOL=OFF' /out/build/webkit/CMakeCache.txt >/dev/null || {
  echo 'WPE CMake unexpectedly enabled conflicting system malloc' >&2
  exit 2
}
if [ "${CI_WPE_RESUME-0}" = 0 ]; then
  printf 'source_sha=%s\nbuilder_sha256=%s\npackages_sha256=%s\nprofile_sha256=%s\nqualification=UNQUALIFIED\n' \
    "$CI_SOURCE_SHA" "$builder_sha256" "$packages_sha256" "$profile_sha256" > /out/BUILD-PROVENANCE.txt
fi
if [ "${CI_WPE_CONFIGURE_ONLY-0}" = 1 ]; then
  echo 'WPE_GLIBC_CONFIGURE_ONLY=PASS (no compile; diagnostic)'; exit 0
fi
# Compile the formerly failing object-library target first. This checks
# allocator macros on real WPEPlatform sources before the larger link graph.
cmake --build /out/build/webkit --target WPEPlatformHeadless --parallel 2
cmake --build /out/build/webkit --parallel 2
cmake --install /out/build/webkit
DESTDIR=/out/stage cmake --install /out/build/webkit

# Compile the project engine against the newly built WPEPlatform/WebKit.
meson setup /out/build/engine /work/components/nura-browser-engine \
  --prefix=/usr --libexecdir=libexec --buildtype=release -Dproducer_profile="$producer_profile"
meson compile -C /out/build/engine -j 2
DESTDIR=/out/stage meson install -C /out/build/engine --no-rebuild

# Tegra2 (Cortex-A9, VFPv3-D16, no NEON): Debian's libwebp executes VFPv3-D32 code and dies with
# SIGILL. Ship a SIMD-free libwebp for the private runtime root's library path.
mkdir -p /out/src/libwebp
curl -fsSL -o /out/src/libwebp-1.5.0.tar.gz https://storage.googleapis.com/downloads.webmproject.org/releases/webp/libwebp-1.5.0.tar.gz
printf '%s  %s\n' 7d6fab70cf844bf6769077bd5d7a74893f8ffd4dfb42861745750c63c2a5c92c /out/src/libwebp-1.5.0.tar.gz | sha256sum -c -
tar -xzf /out/src/libwebp-1.5.0.tar.gz -C /out/src/libwebp --strip-components=1
cmake -S /out/src/libwebp -B /out/build/libwebp -G Ninja -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_C_FLAGS="-mcpu=cortex-a9 -mfpu=vfpv3-d16 -mfloat-abi=hard -mno-unaligned-access" \
  -DBUILD_SHARED_LIBS=ON -DWEBP_ENABLE_SIMD=OFF -DWEBP_BUILD_ANIM_UTILS=OFF -DWEBP_BUILD_CWEBP=OFF \
  -DWEBP_BUILD_DWEBP=OFF -DWEBP_BUILD_GIF2WEBP=OFF -DWEBP_BUILD_IMG2WEBP=OFF -DWEBP_BUILD_VWEBP=OFF \
  -DWEBP_BUILD_WEBPINFO=OFF -DWEBP_BUILD_WEBPMUX=OFF -DWEBP_BUILD_EXTRAS=OFF -DCMAKE_INSTALL_PREFIX=/usr
cmake --build /out/build/libwebp --parallel 2
mkdir -p /out/stage/usr/lib/nura-tegra2
cp -a /out/build/libwebp/libwebp.so* /out/build/libwebp/libsharpyuv.so* /out/stage/usr/lib/nura-tegra2/
test -e /out/stage/usr/lib/nura-tegra2/libwebp.so.7
cat > /out/stage/usr/lib/nura-tegra2/RUNTIME-ENV.txt <<'EOT'
Put this directory first in LD_LIBRARY_PATH (libwebp.so.7 without VFPv3-D32 or NEON code).
Without a GPU also set: GALLIUM_DRIVER=softpipe LIBGL_ALWAYS_SOFTWARE=1 WEBKIT_SKIA_ENABLE_CPU_RENDERING=1
(llvmpipe emits illegal instructions on Cortex-A9).
EOT
test -x /out/stage/usr/libexec/nuraloumi/browser/nurabrowser-core
test -x /out/stage/usr/libexec/nuraloumi/browser/libexec/WPEWebProcess
test -x /out/stage/usr/libexec/nuraloumi/browser/libexec/WPENetworkProcess

# GStreamer plugins are dlopen dependencies installed by Debian, not linked
# dependencies of the engine ELF. Preserve inventory for downstream packaging;
# this does NOT qualify the staged tree as self-contained or device-ready.
if [ "$media" = ON ]; then
  gst-inspect-1.0 --version > /out/GSTREAMER-VERSION.txt
  : > /out/GSTREAMER-FACTORIES.txt
  for factory in glupload glcolorconvert appsrc decodebin h264parse avdec_h264; do
    printf 'factory=%s\n' "$factory" >> /out/GSTREAMER-FACTORIES.txt
    gst-inspect-1.0 "$factory" | sed -n '/^[[:space:]]*Filename[[:space:]]/p' >> /out/GSTREAMER-FACTORIES.txt
  done
else
  printf 'not included in browser-only build\n' > /out/GSTREAMER-VERSION.txt
  printf 'not applicable\n' > /out/GSTREAMER-FACTORIES.txt
fi

# Inventory the actual producer outputs, not the requested options alone.
# Include the inventory in the independent receipt's exact resource closure.
browser_dir=/out/stage/usr/libexec/nuraloumi/browser
{
  printf 'schema=nuraloumi-wpe-producer-capabilities-v1\nsource_sha=%s\ntarget=armv7-unknown-linux-gnueabihf\nupstream=2.54.2\n' "$CI_SOURCE_SHA"
  cat /out/PRODUCER-PROFILE.txt /out/CMAKE-CAPABILITIES.txt
  printf 'engine_sha256=%s\n' "$(sha256sum < "$browser_dir/nurabrowser-core" | cut -d ' ' -f1)"
  printf 'webprocess_sha256=%s\n' "$(sha256sum < "$browser_dir/libexec/WPEWebProcess" | cut -d ' ' -f1)"
  printf 'networkprocess_sha256=%s\n' "$(sha256sum < "$browser_dir/libexec/WPENetworkProcess" | cut -d ' ' -f1)"
  printf 'webkit_sha256=%s\n' "$(sha256sum < /out/stage/usr/lib/libWPEWebKit-2.0.so.1 | cut -d ' ' -f1)"
  printf 'source_profile_sha256=%s\nproducer_profile_sha256=%s\n' "$source_profile_sha256" "$profile_sha256"
  printf 'factory_inventory_sha256=%s\n' "$(sha256sum < /out/GSTREAMER-FACTORIES.txt | cut -d ' ' -f1)"
} > "$browser_dir/producer-capabilities.txt"
cp "$browser_dir/producer-capabilities.txt" /out/PRODUCER-CAPABILITIES.txt

# Deliberately omit runtime.json and every PASS qualification: this install
# tree lacks complete shared-library/dlopen closure and device sandbox/pixel
# evidence, so package/xtask must reject it.
{
  echo 'schema=nurabrowser-wpe-glibc-candidate-v1'
  echo "source_sha=$CI_SOURCE_SHA"
  echo 'upstream_wpewebkit=2.54.2'
  echo "source_profile_sha256=$source_profile_sha256"
  echo "producer_profile_sha256=$profile_sha256"
  echo "producer_profile=$producer_profile"
  echo "media_build_requested=$([ "$media" = ON ] && echo 1 || echo 0)"
  echo "gpu_gbm_build_requested=$([ "$gbm" = ON ] && echo 1 || echo 0)"
  echo 'target=armv7-unknown-linux-gnueabihf'
  echo 'runtime_qualification=UNQUALIFIED'
  if [ "$media" = OFF ]; then
    echo 'diagnostic_only=1'
    echo 'promotion=FORBIDDEN'
  fi
  echo 'device_deployment=FORBIDDEN'
  echo 'missing=transitive_elf_dlopen_sandbox_real_pixels'
  if [ "$media" = ON ]; then echo 'media_missing=gstgl_context_frame_advance'; fi
} > /out/CANDIDATE-ONLY.txt
dpkg-query -W > /out/DEBIAN-PACKAGES.txt
(cd /out/stage && find . -type f -exec sha256sum '{}' + | sort > /out/STAGED-SHA256SUMS.txt)
# Never emit the standard producer archive name for a no-video diagnostic.
if [ "$media" = OFF ]; then
  archive=nurabrowser-wpe-glibc-no-video-diagnostic-only.tar
else
  archive=nurabrowser-wpe-glibc-candidate.tar
fi
tar -C /out -cf "/out/$archive" stage CANDIDATE-ONLY.txt DEBIAN-PACKAGES.txt STAGED-SHA256SUMS.txt GSTREAMER-VERSION.txt GSTREAMER-FACTORIES.txt SOURCE-PROFILE.txt PRODUCER-PROFILE.txt CMAKE-CAPABILITIES.txt PRODUCER-CAPABILITIES.txt
(cd /out && sha256sum "$archive" > SHA256SUMS.txt)
echo 'WPE_ARMV7_GLIBC_CANDIDATE=BUILT qualification=UNQUALIFIED'
