#!/bin/sh
# Execute only inside an isolated Docker container, never the active desktop.
set -eu
: "${OUT:?isolated output required}"
runtime=$(mktemp -d)
chmod 755 "$runtime"
mkdir "$runtime/home" "$runtime/xdg"
chown nobody:nogroup "$runtime/home" "$runtime/xdg"
chmod 700 "$runtime/xdg"
cp "$OUT/nurasoie-wayland-smoke" "$runtime/smoke"
cp "$OUT/smoke-pointer" "$runtime/pointer"
cat > "$runtime/sway.conf" <<'CONFIG'
xwayland disable
output HEADLESS-1 resolution 800x600
default_border none
default_floating_border none
seat seat0 fallback true
CONFIG
sway_pid=
smoke_pid=
clip_pid=
pointer_pid=
cleanup() {
    if [ -n "$pointer_pid" ]; then kill "$pointer_pid" 2>/dev/null || true; wait "$pointer_pid" 2>/dev/null || true; fi
    if [ -n "$clip_pid" ]; then kill "$clip_pid" 2>/dev/null || true; wait "$clip_pid" 2>/dev/null || true; fi
    if [ -n "$smoke_pid" ]; then kill "$smoke_pid" 2>/dev/null || true; wait "$smoke_pid" 2>/dev/null || true; fi
    if [ -n "$sway_pid" ]; then kill "$sway_pid" 2>/dev/null || true; wait "$sway_pid" 2>/dev/null || true; fi
    rm -rf "$runtime"
}
trap cleanup EXIT
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 WLR_HEADLESS_OUTPUTS=1
as_user() { runuser -u nobody -- env HOME="$runtime/home" XDG_RUNTIME_DIR="$runtime/xdg" "$@"; }
as_user sway -c "$runtime/sway.conf" > "$OUT/sway.log" 2>&1 &
sway_pid=$!
i=0
while ! ls "$runtime/xdg"/wayland-* 2>/dev/null | grep -qv '\.lock$'; do
    i=$((i+1)); [ "$i" -lt 100 ] || { cat "$OUT/sway.log"; exit 1; }; sleep .1
done
display=$(find "$runtime/xdg" -maxdepth 1 -type s -name 'wayland-*' -printf '%f\n' | head -1)
socket=$(find "$runtime/xdg" -maxdepth 1 -type s -name 'sway-ipc.*' -print | head -1)
[ -n "$display" ] && [ -n "$socket" ]
export WAYLAND_DISPLAY="$display" SWAYSOCK="$socket"
as_user "$runtime/smoke" > "$OUT/smoke.log" 2>&1 &
smoke_pid=$!
i=0
while ! grep -q first_commit_ms "$OUT/smoke.log"; do
    i=$((i+1)); [ "$i" -lt 80 ] || { cat "$OUT/smoke.log"; exit 1; }; sleep .1
done
sleep .3
as_user grim -t ppm - > "$OUT/first.ppm"
# Actual compositor pixels, not the client's source buffer. Require a large
# contiguous-colour area characteristic of the parsed HTML body.
python3 - "$OUT/first.ppm" <<'PY'
import sys
with open(sys.argv[1], 'rb') as f:
    assert f.readline().strip() == b'P6'
    w, h = map(int, f.readline().split())
    assert f.readline().strip() == b'255'
    pixels = f.read()
assert len(pixels) == w*h*3
count = sum(pixels[i:i+3] == bytes((225,29,72)) for i in range(0,len(pixels),3))
print(f'compositor_pixels={w}x{h} html_background_pixels={count}')
assert count > 10000, 'expected HTML colour absent from compositor'
PY
as_user swaymsg '[app_id="nuraloumi-browser"] floating enable'
as_user swaymsg '[app_id="nuraloumi-browser"] resize set 700 500'
sleep .3
as_user grim -t ppm - > "$OUT/resized.ppm"
as_user "$runtime/pointer" cursor &
pointer_pid=$!
sleep 1.2
as_user grim -t ppm - > "$OUT/cursor-hidden.ppm"
as_user grim -c -t ppm - > "$OUT/cursor-visible.ppm"
wait "$pointer_pid"
pointer_pid=
python3 - "$OUT" <<'PY'
import pathlib,sys
out=pathlib.Path(sys.argv[1])
def read(name):
    with (out/name).open("rb") as f:
        assert f.readline().strip()==b"P6"
        w,h=map(int,f.readline().split())
        assert f.readline().strip()==b"255"
        return w,h,f.read()
w,h,a=read("cursor-hidden.ppm")
w2,h2,b=read("cursor-visible.ppm")
assert (w,h)==(w2,h2)==(800,600)
# Actual compositor cursor capture should change pixels near injected motion.
changed=sum(a[(y*w+x)*3:(y*w+x)*3+3]!=b[(y*w+x)*3:(y*w+x)*3+3]
            for y in range(145,190) for x in range(115,160))
assert changed>10,changed
print(f"cursor_pixels=PASS changed={changed}")
PY
# Soie 0.2.1 does not implement unfocused Tab traversal. Focus the actual
# HTML control via the compositor's synthetic pointer, then type via its
# virtual keyboard protocol. Coordinates match the 700x500 centered surface.
as_user "$runtime/pointer"
as_user wtype -s 400 nura-input
i=0
while ! grep -q 'input=PASS' "$OUT/smoke.log"; do
    i=$((i+1)); [ "$i" -lt 50 ] || { cat "$OUT/smoke.log"; exit 1; }; sleep .1
done
printf ' plus' | as_user wl-copy --foreground --type 'text/plain;charset=utf-8' &
clip_pid=$!
sleep .3
as_user wtype -s 400 -M ctrl -k v -m ctrl
await_marker() {
    i=0
    while ! grep -q "$1" "$OUT/smoke.log"; do
        i=$((i+1)); [ "$i" -lt 70 ] || { cat "$OUT/smoke.log"; exit 1; }; sleep .1
    done
}
await_marker clipboard_paste=PASS
# External owner offers one byte over the bounded clipboard limit. The
# following exact copy oracle must still see the original field value.
kill "$clip_pid" 2>/dev/null || true
wait "$clip_pid" 2>/dev/null || true
clip_pid=
python3 -c 'import sys; sys.stdout.write("q" * (256*1024+1))' | as_user wl-copy --foreground --type 'text/plain;charset=utf-8' &
clip_pid=$!
sleep .3
as_user wtype -s 400 -M ctrl -k v -m ctrl
sleep .5
as_user wtype -s 400 -M ctrl -k a -k c -m ctrl
sleep .3
copied=$(as_user timeout 3 wl-paste --no-newline)
[ "$copied" = 'nura-input plus' ]
printf 'clipboard_copy_and_oversize_rejection=PASS bytes=%s\n' "${#copied}"
# Hold a single virtual key through the compositor-advertised repeat delay.
as_user wtype -s 400 -P x -s 1200 -p x
await_marker repeat=PASS
as_user "$runtime/pointer" scroll
await_marker scroll=PASS
as_user grim -t ppm - > "$OUT/scrolled.ppm"
as_user swaymsg output HEADLESS-1 resolution 1600x1200
as_user swaymsg output HEADLESS-1 scale 2
await_marker scale2=PASS
sleep .2
as_user grim -t ppm - > "$OUT/scaled.ppm"
as_user swaymsg output HEADLESS-1 scale 1
await_marker scale1_restore=PASS
wait "$smoke_pid"
smoke_pid=
cat "$OUT/smoke.log"
grep -q 'input=PASS' "$OUT/smoke.log"
grep -q 'pointer_focus=PASS' "$OUT/smoke.log"
grep -q 'size=700x500' "$OUT/smoke.log"
grep -q 'clipboard_paste=PASS' "$OUT/smoke.log"
grep -q 'repeat=PASS' "$OUT/smoke.log"
grep -q 'scroll=PASS' "$OUT/smoke.log"
grep -q 'scale2=PASS' "$OUT/smoke.log"
grep -q 'scale1_restore=PASS' "$OUT/smoke.log"
python3 - "$OUT" <<'PY'
import pathlib,sys
out=pathlib.Path(sys.argv[1])
for name,expected in (("scrolled.ppm",(800,600)),("scaled.ppm",(1600,1200))):
    with (out/name).open("rb") as f:
        assert f.readline().strip()==b"P6"
        w,h=map(int,f.readline().split())
        assert f.readline().strip()==b"255"
        rgb=f.read()
    assert (w,h)==expected and len(rgb)==w*h*3
    blue=sum(rgb[i:i+3]==bytes.fromhex("1565c0") for i in range(0,len(rgb),3))
    assert blue>10000,(name,blue)
    print(f"{name}_pixels=PASS blue={blue}")
PY
