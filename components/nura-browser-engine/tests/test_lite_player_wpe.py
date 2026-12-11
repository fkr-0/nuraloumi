#!/usr/bin/env python3
"""WPE 2.54 fixture qualification. No site scripts or external writes.

Uses exact embedded C source, reduced public-page fixture DOM, and simulated
bootstrap selector. This is not a full-site or sustained playback test.
"""
import json
from pathlib import Path
import re
import gi
for ns in ('WPEPlatform', 'WPEPlatformHeadless', 'WPEWebKit'):
    gi.require_version(ns, '2.0')
from gi.repository import GLib, WPEPlatformHeadless as Headless, WPEWebKit as W

HERE = Path(__file__).resolve().parent
FIX = HERE / 'lite-player-fixtures'
HEADER = HERE.parent / 'src/engine/lite-player.h'
ALLOW = ['https://www.tagesschau.de/*', 'https://tagesschau.de/*']
WORLD = 'nura-lite-video'


def embedded(name):
    body = HEADER.read_text().split(f'static const char {name}[] =\n', 1)[1].split('\n    ;', 1)[0]
    return ''.join(json.loads(line.strip()) for line in body.splitlines())


def run(row, enabled, display, malformed=False, unrelated=False):
    loop = GLib.MainLoop()
    manager = W.UserContentManager()
    if enabled:
        manager.add_script(W.UserScript.new_for_world(embedded('nura_lite_script'), W.UserContentInjectedFrames.TOP_FRAME, W.UserScriptInjectionTime.START, WORLD, ALLOW, None))
        manager.add_style_sheet(W.UserStyleSheet.new_for_world(embedded('nura_lite_style'), W.UserContentInjectedFrames.TOP_FRAME, W.UserStyleLevel.USER, WORLD, ALLOW, None))
    settings = W.Settings()
    settings.set_media_playback_requires_user_gesture(False)
    view = W.WebView(display=display, user_content_manager=manager, settings=settings, network_session=W.NetworkSession.new_ephemeral())
    view.get_wpe_view().resized(1280, 800)
    view.get_wpe_view().map()
    fixture = (FIX / row['file']).read_text()
    # No external media requests in this DOM test. Remove poster and override
    # play in the isolated world before click; preserve the real master URL.
    fixture = re.sub(r'&quot;posterImage&quot;:\s*\{[^}]*\},?', '', fixture)
    # JSON projection order has mc after posterImage; regex above removes key+comma.
    if malformed:
        fixture = fixture.replace('application/vnd.apple.mpegurl', 'video/mp4')
    markup = '<!doctype html><meta charset=utf-8><header id="header">Header</header><main style="width:640px">' + fixture + '</main>'
    markup += '''<script>document.addEventListener('DOMContentLoaded',()=>{
      for(const x of document.querySelectorAll('.v-instance[data-v-type="MediaPlayer"]')) x.dataset.mockSiteMounted='yes';
    });</script>'''
    expected = enabled and not malformed and not unrelated
    result = {}
    def fail(msg):
        result['error'] = str(msg)
        loop.quit()
    def evaluated(v, r, _):
        try:
            state = json.loads(v.evaluate_javascript_finish(r).to_string())
            assert state['header'] == 'Header', state
            assert state['lite'] == expected, state
            assert state['siteMounted'] == (not expected), state
            if expected:
                assert state['src'] == row['expected'], state
                assert state['controls'] is False, state
                assert state['boxWidth'] == 640 and state['boxHeight'] == 360, state
            result.update(state)
            loop.quit()
        except Exception as e:
            fail(e)
    def loaded(v, stage):
        if stage != W.LoadEvent.FINISHED: return
        script = '''(() => {
          const box=document.querySelector('main > div'); const v=box.querySelector('video');
          if(v){ HTMLMediaElement.prototype.play=()=>Promise.resolve(); box.querySelector('button').click(); }
          const r=box.getBoundingClientRect();
          return JSON.stringify({header:document.querySelector('header').textContent,lite:!!v,
            siteMounted:box.dataset.mockSiteMounted==='yes',src:v?.getAttribute('src')??null,
            controls:v?.hasAttribute('controls')??null,boxWidth:r.width,boxHeight:r.height});
        })()'''
        v.evaluate_javascript(script, -1, WORLD, None, None, evaluated, None)
    view.connect('load-changed', loaded)
    view.connect('web-process-terminated', lambda *_: fail('WebProcess terminated'))
    source=GLib.timeout_add_seconds(12, lambda: (fail('timeout'), False)[1])
    view.load_html(markup, 'https://example.invalid/' if unrelated else row['page'])
    loop.run()
    GLib.source_remove(source) if result.get('error') != 'timeout' else None
    view.get_wpe_view().unmap()
    print(json.dumps({'fixture':row['file'],'enabled':enabled,'malformed':malformed,'unrelated':unrelated,**result}),flush=True)
    if 'error' in result: raise RuntimeError(result['error'])


def main():
    assert (W.get_major_version(),W.get_minor_version(),W.get_micro_version()) == (2,54,2)
    display=Headless.DisplayHeadless.new()
    if not display.connect(): raise RuntimeError('headless display unavailable')
    rows=json.loads((FIX/'manifest.json').read_text())
    for row in rows:
        run(row, True, display)
        run(row, False, display)
    run(rows[0], True, display, malformed=True)
    run(rows[0], True, display, unrelated=True)
    print('PASS 10 WPE fixture cases')

if __name__ == '__main__': main()
