#!/bin/sh
# Run only against the pinned source archive and existing Docker toolchain.
# No full build, no network, no device access, no changes to source checkout.
set -eu
archive=$(realpath "$1")
# Optional, explicitly requested HOST GPU only; never use the SL101 here.
node=${NURA_HOST_RENDER_NODE-}
# Optional exact W7/W8 profile, keeping ordinary presentation replay unchanged.
followup=${CI_WPE_MEDIA_FOLLOWUP_TRACE-0}
case "$followup" in 0|1) ;; *) echo 'invalid media followup' >&2; exit 2;; esac
set --
if [ -n "$node" ]; then
    case "$node" in /dev/dri/renderD[0-9]*) ;; *) echo 'expected host render node' >&2; exit 2;; esac
    test -c "$node"
    set -- --device "$node"
fi
root=$(CDPATH= cd -- "$(dirname "$0")/.." && pwd)
image=sha256:e18040c4cd1ac5eaef09f3cc274d9e5047366e3bd3abd79ad7b053303d9cdb2c
printf '%s  %s\n' f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56 "$archive" | sha256sum -c --status -
printf "%s\n" "verified WPE 2.54.2 pinned archive f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56"
docker run --rm --network none "$@" -e NURA_HOST_RENDER_NODE="$node" -e CI_WPE_MEDIA_FOLLOWUP_TRACE="$followup" --user "$(id -u):$(id -g)" -e HOME=/tmp \
    -v "$root:/work:ro" -v "$archive:/source.tar.xz:ro" -w /work --entrypoint sh "$image" -eu -c '
scratch=$(mktemp -d)
export CI_WPE_DEPTH_PATCH=1 CI_WPE_LIVE_PATCH=0 CI_WPE_BASELINE_JIT=0 CI_WPE_PRESENTATION_TRACE=1
python3 - "$scratch" <<'"'"'PY'"'"'
import pathlib, sys, tarfile
root=pathlib.Path(sys.argv[1])
paths=set()
for patch in pathlib.Path("/work/patches/wpewebkit-2.54.2").glob("000[145678]-*.patch"):
    for line in patch.read_text().splitlines():
        if line.startswith("--- a/"):
            paths.add("wpewebkit-2.54.2/"+line[6:])
        elif line.startswith("+++ b/"):
            (root / "wpewebkit-2.54.2" / line[6:]).parent.mkdir(parents=True, exist_ok=True)
with tarfile.open("/source.tar.xz") as archive:
    for member in archive:
        if member.name in paths and member.isfile():
            archive.extract(member, root, filter="data")
            paths.remove(member.name)
assert not paths, paths
PY
source="$scratch/wpewebkit-2.54.2"
sh scripts/wpe-source-profile.sh plan /work > "$scratch/plan"
sh scripts/wpe-source-profile.sh apply /work "$source" > "$scratch/applied"
cmp "$scratch/plan" "$scratch/applied"
cat "$scratch/applied"
if [ "$CI_WPE_MEDIA_FOLLOWUP_TRACE" = 1 ]; then
    # Compile the actual W8 GStreamer header without any private WTF include path.
    printf "%s\n" "#include \"NuraW8GstTrace.h\"" |
        g++ -std=c++20 -Wall -Wextra -Werror -fsyntax-only -x c++ \
            -I "$source/Source/WebCore/platform/graphics/gstreamer" \
            $(pkg-config --cflags gstreamer-gl-1.0) -
    # Same boundary for the W7 wait header, which WebCore includes directly.
    printf "%s\n" "#include \"NuraMediaSyncWait.h\"" |
        g++ -std=c++20 -Wall -Wextra -Werror -fsyntax-only -x c++ \
            -I "$source/Source/WebCore/platform/graphics/gstreamer" \
            $(pkg-config --cflags gstreamer-gl-1.0 epoxy) -
fi
CI_WPE_PRESENTATION_TRACE=0 CI_WPE_MEDIA_FOLLOWUP_TRACE=0 sh scripts/wpe-source-profile.sh plan /work > "$scratch/off"
! grep -q 0005-presentation "$scratch/off"
if CI_WPE_PRESENTATION_TRACE=invalid sh scripts/wpe-source-profile.sh plan /work; then exit 1; fi
g++ -std=c++20 -Wall -Wextra -Werror -I "$source/Source/WebCore/platform/graphics/gstreamer" \
    scripts/fixtures/nurabrowser_presentation_trace_control.cpp \
    $(pkg-config --cflags --libs gstreamer-gl-1.0 gstreamer-video-1.0 epoxy) -o "$scratch/control"
export EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 MESA_GLES_VERSION_OVERRIDE=2.0
NURA_PRESENTATION_TRACE=0 NURA_PRESENTATION_READBACK=1 "$scratch/control" > "$scratch/off.log" 2>&1
! grep -q NURA_PRESENTATION "$scratch/off.log"
cat "$scratch/off.log"
NURA_PRESENTATION_TRACE=1 NURA_PRESENTATION_READBACK=0 "$scratch/control" > "$scratch/trace.log" 2>&1
grep -q "event=gst_sample " "$scratch/trace.log"
! grep -q "event=gst_texture_pixels " "$scratch/trace.log"
cat "$scratch/trace.log"
NURA_PRESENTATION_TRACE=1 NURA_PRESENTATION_READBACK=1 "$scratch/control" > "$scratch/readback.log" 2>&1
grep -q "status=ok pixels=64 nonzero_rgb=0 " "$scratch/readback.log"
grep -q "status=ok pixels=64 nonzero_rgb=64 " "$scratch/readback.log"
grep -q "renderer=\"llvmpipe" "$scratch/readback.log"
cat "$scratch/readback.log"
if [ -n "$NURA_HOST_RENDER_NODE" ]; then
    g++ -std=c++20 -Wall -Wextra -Werror -I "$source/Source/WebCore/platform/graphics/gstreamer" \
        scripts/fixtures/nurabrowser_i420_dmabuf_control.cpp \
        $(pkg-config --cflags --libs gstreamer-gl-1.0 gstreamer-video-1.0 epoxy gbm libdrm) -o "$scratch/host-gpu"
    unset LIBGL_ALWAYS_SOFTWARE EGL_PLATFORM
    NURA_PRESENTATION_TRACE=1 NURA_PRESENTATION_READBACK=1 timeout 20s "$scratch/host-gpu" "$NURA_HOST_RENDER_NODE" > "$scratch/host-gpu.log" 2>&1 || { cat "$scratch/host-gpu.log"; exit 1; }
    cat "$scratch/host-gpu.log"
    test "$(grep -c "method=sampled_luminance status=ok" "$scratch/host-gpu.log")" = 12
    test "$(grep -c "stage=plane_oracle_and_state .*result=pass" "$scratch/host-gpu.log")" = 4
fi
unset CI_WPE_PRESENTATION_TRACE CI_WPE_MEDIA_FOLLOWUP_TRACE
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s scripts -p test_wpe_musl_producer_ci.py -v
'
