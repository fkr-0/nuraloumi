#!/bin/sh
# S3/S2 integration smoke: isolated Docker only; never install on the host.
set -eu
test -f /.dockerenv && test "$(id -u)" = 0
: "${OUT:?isolated output required}"
: "${ENGINE:?linked real S2/S3 engine required}"
: "${BROWSER:?unchanged S2 Rust browser required}"
: "${KEYBOARD:?test keyboard built with a standard evdev XKB keymap required}"
bundle=/usr/libexec/nuraloumi/soie/nurasoie-core
test ! -e "$bundle"
install -D -m 0755 "$ENGINE" "$bundle"
runtime=$(mktemp -d)
chmod 755 "$runtime"
mkdir "$runtime/home" "$runtime/xdg" "$runtime/www"
chown nobody:nogroup "$runtime/home" "$runtime/xdg"
chmod 700 "$runtime/xdg"
cp "$BROWSER" "$runtime/browser"
cp "$KEYBOARD" "$runtime/keyboard"
cat > "$runtime/www/index.html" <<'HTML'
<html><head><title>S3 linked page</title></head><body style="background:#16a34a"><h1>S3 REAL PAGE</h1></body></html>
HTML
cat > "$runtime/sway.conf" <<'CONFIG'
xwayland disable
output HEADLESS-1 resolution 1024x768
default_border none
default_floating_border none
seat seat0 fallback true
CONFIG
sway_pid=
browser_pid=
http_pid=
cleanup() {
    for pid in "$browser_pid" "$http_pid" "$sway_pid"; do
        if [ -n "$pid" ]; then kill "$pid" 2>/dev/null || true; wait "$pid" 2>/dev/null || true; fi
    done
    rm -rf "$runtime"
    rm -f "$bundle"
}
trap cleanup EXIT
export WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 WLR_HEADLESS_OUTPUTS=1
as_user() { runuser -u nobody -- env HOME="$runtime/home" XDG_RUNTIME_DIR="$runtime/xdg" NURABROWSER_BACKEND=soie "$@"; }
as_user sway -c "$runtime/sway.conf" > "$OUT/chrome-sway.log" 2>&1 &
sway_pid=$!
i=0
while ! ls "$runtime/xdg"/wayland-* 2>/dev/null | grep -qv '\.lock$'; do
    i=$((i+1)); [ "$i" -lt 100 ] || { cat "$OUT/chrome-sway.log"; exit 1; }; sleep .1
done
display=$(find "$runtime/xdg" -maxdepth 1 -type s -name 'wayland-*' -printf '%f\n' | head -1)
socket=$(find "$runtime/xdg" -maxdepth 1 -type s -name 'sway-ipc.*' -print | head -1)
[ -n "$display" ] && [ -n "$socket" ]
export WAYLAND_DISPLAY="$display" SWAYSOCK="$socket"
as_user python3 -m http.server 18765 --bind 127.0.0.1 --directory "$runtime/www" > "$OUT/chrome-http.log" 2>&1 &
http_pid=$!
as_user env WAYLAND_DEBUG=client "$runtime/browser" > "$OUT/chrome.log" 2>&1 &
browser_pid=$!
remote() { as_user "$runtime/browser" --remote "$@"; }
i=0
until remote capabilities > "$OUT/chrome-capabilities.json" 2>/dev/null; do
    i=$((i+1)); [ "$i" -lt 100 ] || { cat "$OUT/chrome.log"; exit 1; }; sleep .1
done
remote open http://127.0.0.1:18765/index.html > "$OUT/chrome-open.json"
i=0
while :; do
    remote uri > "$OUT/chrome-uri.json"
    if python3 - "$OUT/chrome-uri.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))["result"]
assert r["title"]=="S3 linked page" and not r["is_loading"]
PY
    then break; fi
    i=$((i+1)); [ "$i" -lt 100 ] || { cat "$OUT/chrome.log"; exit 1; }; sleep .1
done
sleep .5
as_user grim -t ppm - > "$OUT/chrome.ppm"
as_user swaymsg -t get_tree > "$OUT/chrome-tree.json"
python3 - "$OUT" <<'PY'
import json,sys,pathlib,collections
out=pathlib.Path(sys.argv[1])
with (out/"chrome.ppm").open("rb") as f:
    assert f.readline().strip()==b"P6"
    w,h=map(int,f.readline().split())
    assert f.readline().strip()==b"255"
    rgb=f.read()
assert len(rgb)==w*h*3
colors=collections.Counter(rgb[i:i+3] for i in range(0,len(rgb),3))
green=colors[bytes.fromhex("16a34a")]
# Existing dark Cairo chrome palette. Page itself contains no dark fills.
chrome=sum(colors[bytes.fromhex(c)] for c in ("151b24","202938","263244","283648","354b64"))
assert green>10000 and chrome>10000,(green,chrome)
def nodes(n):
    yield n
    for c in n.get("nodes",[])+n.get("floating_nodes",[]): yield from nodes(c)
tree=json.load((out/"chrome-tree.json").open())
pages=[n for n in nodes(tree) if n.get("app_id")=="nuraloumi-browser"]
assert len(pages)==1,len(pages)
print(f"linked_chrome_and_page_pixels=PASS green={green} chrome={chrome} page_toplevels={len(pages)}")
PY
remote tabs > "$OUT/chrome-tabs-before.json"
# Negative: ordinary T must not open a tab.
as_user "$runtime/keyboard" plain-t
remote tabs > "$OUT/chrome-tabs-plain.json"
python3 - "$OUT/chrome-tabs-before.json" "$OUT/chrome-tabs-plain.json" <<'PY'
import json,sys
assert json.load(open(sys.argv[1])) == json.load(open(sys.argv[2]))
print("linked_chrome_plain_t_no_tab=PASS")
PY
# Standard evdev keycodes, rather than wtype's compact synthetic keymap.
as_user "$runtime/keyboard" ctrl-t
i=0
while :; do
    remote tabs > "$OUT/chrome-tabs-after.json"
    if python3 - "$OUT/chrome-tabs-after.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1]))["result"]
assert len(r["tabs"])==2 and r["active"]==1
PY
    then break; fi
    i=$((i+1)); [ "$i" -lt 60 ] || { cat "$OUT/chrome.log"; exit 1; }; sleep .1
done
echo linked_chrome_keyboard_tab=PASS
# Restore the existing page using unchanged chrome keyboard input as well.
as_user "$runtime/keyboard" ctrl-w
i=0
while :; do
    remote tabs > "$OUT/chrome-tabs-restored.json"
    remote uri > "$OUT/chrome-restored.json"
    if python3 - "$OUT/chrome-tabs-restored.json" "$OUT/chrome-restored.json" <<'PY'
import json,sys
tabs=json.load(open(sys.argv[1]))["result"]
uri=json.load(open(sys.argv[2]))["result"]
assert len(tabs["tabs"])==1 and tabs["active"]==0
assert uri["title"]=="S3 linked page" and not uri["is_loading"]
PY
    then break; fi
    i=$((i+1)); [ "$i" -lt 60 ] || { cat "$OUT/chrome.log"; exit 1; }; sleep .1
done
echo linked_adapter_tab_restore=PASS
sleep .3
as_user grim -t ppm - > "$OUT/chrome-restored.ppm"
python3 - "$OUT/chrome-restored.ppm" <<'PY'
import sys
with open(sys.argv[1], "rb") as f:
    assert f.readline().strip()==b"P6"
    w,h=map(int,f.readline().split())
    assert f.readline().strip()==b"255"
    rgb=f.read()
assert len(rgb)==w*h*3
green=sum(rgb[i:i+3]==bytes.fromhex("16a34a") for i in range(0,len(rgb),3))
assert green>10000,green
print(f"linked_adapter_restored_page_pixels=PASS green={green}")
PY
