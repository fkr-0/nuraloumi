#!/usr/bin/env python3
"""Matched exact embedded lite script in WPE's JavaScriptCore, with a tiny DOM double.

This counts setter calls, not actual DOM mutations, paint, CPU or playback FPS.
No WebView, external media, networking, or sandbox override is used.
Run with --baseline-header to compare the same fixture/event sequence.
"""
import argparse
import ctypes as C
from html.parser import HTMLParser
import json
from pathlib import Path
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
HEADER = HERE.parent / "src/engine/lite-player.h"


class Fixture(HTMLParser):
    config = None

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if values.get("data-v-type") == "MediaPlayer" and self.config is None:
            self.config = json.loads(values["data-v"])


def extract(header):
    source = header.read_text()
    def literal(name):
        body = source.split(f"static const char {name}[] =\n", 1)[1]
        return "".join(json.loads(line.strip()) for line in body.split("\n    ;", 1)[0].splitlines())
    return literal("nura_lite_script_prefix") + literal("nura_lite_script")


def evaluate(js):
    lib = C.CDLL("libWPEWebKit-2.0.so.1")
    glib = C.CDLL("libglib-2.0.so.0")
    gobject = C.CDLL("libgobject-2.0.so.0")
    def fn(dll, name, args, restype):
        f = getattr(dll, name)
        f.argtypes, f.restype = args, restype
        return f
    ptr = C.c_void_p
    new = fn(lib, "jsc_context_new", [], ptr)
    eval_js = fn(lib, "jsc_context_evaluate", [ptr, C.c_char_p, C.c_ssize_t], ptr)
    exception = fn(lib, "jsc_context_get_exception", [ptr], ptr)
    message = fn(lib, "jsc_exception_get_message", [ptr], C.c_char_p)
    to_string = fn(lib, "jsc_value_to_string", [ptr], ptr)
    unref = fn(gobject, "g_object_unref", [ptr], None)
    free = fn(glib, "g_free", [ptr], None)
    ctx = new()
    value = None
    try:
        value = eval_js(ctx, js.encode(), -1)
        error = exception(ctx)
        if error:
            raise RuntimeError(message(error).decode())
        if not value:
            raise RuntimeError("JSC returned no value")
        out = to_string(value)
        try:
            return json.loads(C.string_at(out).decode())
        finally:
            free(out)
    finally:
        if value:
            unref(value)
        unref(ctx)


PRE = r"""
const location={protocol:'https:',hostname:'www.tagesschau.de'};
// Standalone JSC lacks browser URL. Only model the exact fixture URLs.
class URL {constructor(value){if(!Object.hasOwn(URLS,value))throw new Error('unknown fixture URL');Object.assign(this,URLS[value]);}}
const counts={label:0,text:0};
class Element {
  constructor(tag) {
    this.tag=tag; this.nodeType=1; this.isConnected=true;
    this.attrs=new Map(); this.children=[]; this.events=new Map(); this.text='';
    const classes=new Set();
    this.classList={add:x=>classes.add(x),remove:x=>classes.delete(x)};
    this.paused=true; this.error=null;
  }
  getAttribute(k){return this.attrs.get(k)??null;}
  setAttribute(k,v){if(this.tag==='button'&&k==='aria-label')counts.label++;
    this.attrs.set(k,String(v));}
  removeAttribute(k){this.attrs.delete(k);}
  get textContent(){return this.text;}
  set textContent(v){if(this.tag==='button')counts.text++;this.text=String(v);}
  set src(v){this.setAttribute('src',v);}
  get src(){return this.getAttribute('src');}
  addEventListener(k,f){const a=this.events.get(k)||[];a.push(f);this.events.set(k,a);}
  emit(k){for(const f of this.events.get(k)||[])f();}
  click(){this.emit('click');}
  append(...items){this.children.push(...items);}
  canPlayType(){return 'maybe';}
  play(){this.paused=false;return new Promise(()=>{});}
  pause(){this.paused=true;}
  load(){this.error=null;}
}
const box=new Element('div');
box.setAttribute('data-v-type','MediaPlayer');
box.setAttribute('data-v',JSON.stringify(CONFIG));
const document={nodeType:9,readyState:'complete',
  querySelectorAll:()=>box.getAttribute('data-v-type')==='MediaPlayer'?[box]:[],
  createElement:tag=>new Element(tag)};
class MutationObserver {observe(){} disconnect(){}}
"""

POST = r"""
const [video,button]=box.children;
if(!video||!button)throw new Error('fixture not replaced');
const states=[],writes=[];
function check(name){
  states.push([name,button.getAttribute('aria-label'),button.textContent]);
  writes.push([name,counts.label,counts.text]);counts.label=counts.text=0;
}
function repeat(event){for(let i=0;i<64;i++)video.emit(event);}
check('initial');
repeat('pause');check('idle');
button.click();check('start');
repeat('play');check('pending');
button.click();check('stop');
repeat('pause');check('stopped');
button.setAttribute('aria-label','external');button.textContent='external';
counts.label=counts.text=0;
video.emit('pause');check('repair');
button.click();check('retry');
video.paused=true;video.error={code:2};video.emit('error');check('error');
repeat('error');check('failed');
JSON.stringify({states,writes,src:video.src});
"""


def run(header, config):
    values = [m["url"] for s in config["mc"]["streams"] for m in s.get("media", []) if "url" in m]
    poster = (config.get("posterImage") or {}).get("urlS")
    if poster:
        values.append(poster)
    urls = {}
    for value in values:
        parsed = urlsplit(value)
        urls[value] = dict(protocol=parsed.scheme + ":", username=parsed.username or "",
                           password=parsed.password or "", pathname=parsed.path, href=value)
    return evaluate("const CONFIG=" + json.dumps(config) + ";\nconst URLS=" + json.dumps(urls) + ";\n" + PRE + extract(header) + POST)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline-header", type=Path)
    args = parser.parse_args()
    fixture = Fixture()
    fixture.feed((HERE / "lite-player-fixtures/tagesschau.html").read_text())
    assert fixture.config is not None
    result = run(HEADER, fixture.config)
    print(json.dumps({"candidate": result}, ensure_ascii=False))
    expected = [
        ["initial", "Video abspielen", "Video abspielen"],
        ["idle", "Video abspielen", "Video abspielen"],
        ["start", "Video pausieren", "Video wird geladen"],
        ["pending", "Video pausieren", "Video wird geladen"],
        ["stop", "Video abspielen", "Video abspielen"],
        ["stopped", "Video abspielen", "Video abspielen"],
        ["repair", "Video abspielen", "Video abspielen"],
        ["retry", "Video pausieren", "Video wird geladen"],
        ["error", "Video nicht verfügbar – erneut versuchen", "Video nicht verfügbar – erneut versuchen"],
        ["failed", "Video nicht verfügbar – erneut versuchen", "Video nicht verfügbar – erneut versuchen"],
    ]
    assert result["states"] == expected, result
    assert result["src"].startswith("https://"), result
    if args.baseline_header:
        base = run(args.baseline_header, fixture.config)
        print(json.dumps({"baseline": base}, ensure_ascii=False))
        assert base["states"] == result["states"] and base["src"] == result["src"]
        for phase in ("idle", "pending", "stopped", "failed"):
            assert dict((n, [a,b]) for n,a,b in base["writes"])[phase] == [64,64]
    for phase in ("idle", "pending", "stopped", "failed"):
        assert dict((n, [a,b]) for n,a,b in result["writes"])[phase] == [0,0], result
    for phase in ("initial", "start", "stop", "repair", "retry", "error"):
        assert dict((n, [a,b]) for n,a,b in result["writes"])[phase] == [1,1], result
    print("PASS exact lite script, matched setter-count and state fixture")


if __name__ == "__main__":
    main()
