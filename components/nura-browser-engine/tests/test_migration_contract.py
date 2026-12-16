"""Contract tests for the local NuraLoumi-owned WPE backend migration.

Historical SL101 qualification scripts remain for reference, but are not
accepted as ARMHF or device evidence for this new repository ownership.
"""
from pathlib import Path
import unittest
import json
import re
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SHELL = ROOT.parent.parent / "crates" / "nuraloumi-shell"


class BrowserMigrationContract(unittest.TestCase):
    def test_wpe_engine_is_internal_and_has_no_gtk(self):
        meson = (ROOT / "meson.build").read_text()
        self.assertIn("wpe-webkit-2.0", meson)
        self.assertIn("wpe-platform-2.0", meson)
        self.assertIn("src/bookmarks/bookmarks.c", meson)
        self.assertIn("libexecdir') / 'nuraloumi' / 'browser'", meson)
        self.assertNotIn("install_data('scripts/launch.sh'", meson)
        self.assertNotIn("dependency('gtk", meson)
        self.assertNotIn("gtk-layer-shell", meson)

    def test_app_uses_rust_nuraloumi_cairo_wayland(self):
        cargo = (SHELL / "Cargo.toml").read_text()
        app = (SHELL / "src/bin/browser.rs").read_text()
        self.assertIn('name = "nuraloumi-browser"', cargo)
        self.assertIn("WaylandBackend", app)
        self.assertIn("CairoRenderer", app)
        self.assertIn("BrowserUi", app)
        self.assertNotIn("gtk::", app)

    def test_media_probe_is_opt_in_bounded_and_isolated(self):
        engine = (ROOT / 'src/engine/engine.c').read_text()
        self.assertIn('g_strcmp0(g_getenv("NURABROWSER_HLS_PROBE_C2"), "1") == 0', engine)
        self.assertIn('g_timeout_add_seconds(1, poll_media_probe, &engine)', engine)
        self.assertIn('g_source_remove(engine->media_probe_source)', engine)
        self.assertIn('media_probe_script, -1, "nura-media-c2", NULL, engine->media_probe_cancel', engine)
        self.assertIn('engine.media_probe_cancel = g_cancellable_new()', engine)
        cleanup = engine.split('cleanup_engine(NuraBrowserEngine *engine)', 1)[1].split('\nint\nnurabrowser_engine_run', 1)[0]
        self.assertLess(cleanup.index('g_source_remove(engine->media_probe_source)'),
                        cleanup.index('g_cancellable_cancel(engine->media_probe_cancel)'))
        self.assertLess(cleanup.index('g_cancellable_cancel(engine->media_probe_cancel)'),
                        cleanup.index('nurabrowser_nav_shutdown(&engine->context)'))
        self.assertLess(cleanup.index('g_signal_handlers_disconnect_by_data(engine->wpe_view, engine)'),
                        cleanup.index('nurabrowser_nav_shutdown(&engine->context)'))
        self.assertLess(cleanup.index('g_signal_handlers_disconnect_by_data(engine->display, engine)'),
                        cleanup.index('nurabrowser_nav_shutdown(&engine->context)'))
        self.assertIn('g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CANCELLED)', engine)
        self.assertIn('g_clear_object(&engine->media_probe_cancel)', engine)
        self.assertIn('sanitize_media_probe_json(json)', engine)
        self.assertIn('json_object_get_size(object)', engine)
        self.assertIn('return json_to_string(root, FALSE)', engine)
        self.assertIn('nura-media-c2-pending', engine)
        for key in ('currentTime', 'seekableRanges', 'seekableStart', 'seekableEnd',
                    'droppedVideoFrames', 'audioDecodedBytes', 'bufferedAhead'):
            self.assertIn(key, engine)

    def test_media_probe_rejects_non_metadata(self):
        if not shutil.which("cc") or not shutil.which("pkg-config"):
            self.skipTest("C SDK unavailable")
        flags = subprocess.run(["pkg-config", "--cflags", "--libs", "json-glib-1.0"],
                               capture_output=True, text=True)
        if flags.returncode:
            self.skipTest("JSON-GLib SDK unavailable")
        engine = (ROOT / "src/engine/engine.c").read_text()
        helper = engine.split("static char *\nsanitize_media_probe_json", 1)[1]
        helper = "static char *\nsanitize_media_probe_json" + helper.split(
            "\nstatic void\non_media_probe_result", 1)[0]
        booleans = re.findall(r'"([A-Za-z0-9]+)"', helper.split("booleans[] = {", 1)[1].split("};", 1)[0])
        numbers = re.findall(r'"([A-Za-z0-9]+)"', helper.split("numbers[] = {", 1)[1].split("};", 1)[0])
        good = dict.fromkeys(booleans, True) | dict.fromkeys(numbers, 1)
        good["currentTime"] = 1.25
        good["duration"] = None
        good["stateEventsDropped"] = 0
        good["stateEvents"] = [[1, 1, 10, 0, False, 4, False],
                               [2, 2, 11, 0.1, True, 4, False],
                               [3, 12, 12, 0.1, True, 4, True]]
        with tempfile.TemporaryDirectory() as td:
            src = Path(td) / "probe.c"
            exe = Path(td) / "probe"
            src.write_text("#include <json-glib/json-glib.h>\n#include <math.h>\n#include <string.h>\n"
                           + helper + "\nint main(int argc, char **argv) { "
                           "if (argc != 2) return 2; char *s = sanitize_media_probe_json(argv[1]); "
                           'if (!s) return 1; g_print("%s\\n", s); g_free(s); return 0; }\n')
            subprocess.run(["cc", "-Wall", "-Wextra", "-Werror", str(src), "-o", str(exe)]
                           + shlex.split(flags.stdout), check=True, timeout=60)
            def run(record):
                return subprocess.run([str(exe), json.dumps(record)], capture_output=True,
                                      text=True, timeout=5)
            result = run(good)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(json.loads(result.stdout), good)
            for bad in (dict(good, stateEvents=[[1, 99, 10, 0, False, 4, False]]),
                        dict(good, stateEvents=[[1, 1, 10, "private", False, 4, False]]),
                        dict(good, stateEvents=[[2, 1, 10, 0, False, 4, False]]),
                        dict(good, stateEvents=[[1, 1, 10, 0, 0, 4, False]]),
                        dict(good, stateEvents=[[i+1, 1, i, 0, False, 4, False] for i in range(13)]),
                        dict(good, stateEventsDropped=-1),
                        dict(good, stateEvents=[[1, 1, 10, 0, False, 5, False]]),
                        dict(good, currentTime="private-url"), dict(good, url="private-url"),
                        dict(good, mse=1), dict(good, currentTime={"private": "text"}),
                        {k: v for k, v in good.items() if k != "currentTime"}):
                result = run(bad)
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")

    def test_media_event_ring_executes_actual_script(self):
        if not shutil.which("node"):
            self.skipTest("Node unavailable")
        engine = (ROOT / "src/engine/engine.c").read_text()
        body = engine.split("static const char media_probe_script[] =", 1)[1].split(
            '\n    "})()";', 1)[0] + '\n    "})()"'
        script = "".join(json.loads(x) for x in re.findall(r'"(?:\\.|[^"\\])*"', body))
        harness = r"""
const assert=require('node:assert/strict');
let video=null, now=0;
const listeners={}, direct={};
global.window={};
global.addEventListener=()=>{};
global.performance={now:()=>now};
global.document={querySelector:()=>video,querySelectorAll:()=>video?[video]:[],
  addEventListener:(name,fn,capture)=>{assert.equal(capture,true);listeners[name]=fn}};
const poll=()=>JSON.parse(eval(process.argv[1]));
assert.deepEqual(poll().stateEvents,[]);
video={classList:{contains:()=>false},addEventListener:(name,fn)=>(direct[name]??=[]).push(fn),canPlayType:()=> 'maybe',
  getVideoPlaybackQuality:()=>({totalVideoFrames:5,droppedVideoFrames:2}),
  buffered:{length:0},seekable:{length:0},currentTime:0,paused:true,readyState:4,
  networkState:1,seeking:false,volume:1};
// First discovery is a sample, not a fictional DOM event.
assert.deepEqual(poll().stateEvents.map(x=>x[1]),[12]);
const fire=(name,doc=true)=>{now++;const e={target:video};
  if(doc)listeners[name](e);
  for(const fn of direct[name]??[])fn(e);
};
for(const name of ['play','seeking','seeked','pause','playing','waiting'])fire(name);
const first=poll();
assert.deepEqual(first.stateEvents.map(x=>x[1]),[12,1,3,4,2,5,6]);
assert.equal(first.totalVideoFrames,5);
assert.equal(first.presentedFrames,5); // legacy alias retained
assert.deepEqual(poll().stateEvents,first.stateEvents);
// A direct-only event must survive even without document capture.
fire('pause',false);
assert.equal(poll().stateEvents.at(-1)[1],2);
// A state change with NO DOM event must be distinguishable from a real event.
video.seeking=true; now++;
assert.deepEqual(poll().stateEvents.at(-1),[9,12,now,0,true,4,true]);
assert.equal(poll().stateEvents.at(-1)[0],9);
for(let i=0;i<15;i++)fire('play');
const last=poll();
assert.equal(last.stateEvents.length,12);
assert.equal(last.stateEventsDropped,12);
assert.equal(last.stateEvents[0][0],13);
assert.equal(last.stateEvents[11][0],24);
"""
        subprocess.run(["node", "-e", harness, script], check=True, timeout=15)

    def test_webcodecs_fallback_is_opt_in_and_applied_before_navigation(self):
        engine = (ROOT / 'src/engine/engine.c').read_text()
        self.assertIn('g_getenv("NURA_DISABLE_WEB_CODECS_VIDEO")', engine)
        self.assertIn('g_strcmp0(disable_video, "0") == 0', engine)
        self.assertIn('g_strcmp0(disable_video, "1") != 0', engine)
        self.assertIn('webkit_feature_list_find(features, "WebCodecsVideo")', engine)
        self.assertIn('webkit_settings_set_feature_enabled(settings, video, FALSE)', engine)
        self.assertLess(engine.index('configure_webcodecs_compatibility(engine.context.view, &error)'),
                        engine.index('nurabrowser_nav_attach_initial(&engine.context,'))
        self.assertIn('if (!configure_webcodecs_compatibility(next, error))', engine)

    def test_native_tab_state_and_persistent_bookmarks(self):
        navigation = (ROOT / "src/navigation/navigation.c").read_text()
        state = (ROOT / "src/bookmarks/bookmarks.c").read_text()
        self.assertIn("g_object_new(WEBKIT_TYPE_WEB_VIEW", navigation)
        for name in ("tab-new", "tab-select", "tab-close", "tabs", "bookmark-toggle", "bookmarks"):
            self.assertIn(f'"{name}"', navigation)
        self.assertIn("O_NOFOLLOW", state)
        self.assertIn("renameat", state)
        self.assertIn("fsync", state)


if __name__ == "__main__":
    unittest.main()
