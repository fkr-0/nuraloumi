#!/usr/bin/env python3
"""WPE 2.54 fixture qualification. No site scripts or external writes.

Uses exact embedded C source, reduced public-page fixture DOM, and simulated
bootstrap selector. This is not a full-site or sustained playback test.
"""
import argparse
import json
import os
from pathlib import Path
import re
import unittest
import gi
for ns in ('WPEPlatform', 'WPEPlatformHeadless', 'WPEWebKit'):
    try:
        gi.require_version(ns, '2.0')
    except ValueError as error:  # hosted CI has no WPE GObject-introspection typelibs
        raise unittest.SkipTest(f'WPE 2.54 GI namespace unavailable: {error}')
from gi.repository import GLib, WPEPlatformHeadless as Headless, WPEWebKit as W

HERE = Path(__file__).resolve().parent
FIX = HERE / 'lite-player-fixtures'
HEADER = HERE.parent / 'src/engine/lite-player.h'
ENGINE = HEADER.with_name('engine.c')
ALLOW = ['https://www.tagesschau.de/*', 'https://tagesschau.de/*']
WORLD = 'nura-lite-video'


def embedded(name):
    if name == 'nura_lite_script':
        return literal('nura_lite_script_prefix') + literal(name)
    return literal(name)


def literal(name):
    body = HEADER.read_text().split(f'static const char {name}[] =\n', 1)[1].split('\n    ;', 1)[0]
    return ''.join(json.loads(line.strip()) for line in body.splitlines())


def c2_script():
    body = ENGINE.read_text().split('static const char media_probe_script[] =', 1)[1]
    body = body.split('/* Only numeric', 1)[0]
    return ''.join(json.loads(m.group()) for m in re.finditer(r'"(?:\\.|[^"\\])*"', body))


def run(row, enabled, display, malformed=False, unrelated=False, case="normal", native=True):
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
    if case == "populated":
        fixture = fixture.replace('></div>', '>Site fallback</div>')
    if case == "late-attributes":
        fixture = fixture.replace('data-v-type=', 'data-late-type=').replace('data-v=', 'data-late-v=')
        fixture += """<script>
          const box=document.querySelector('[data-late-type]');
          box.setAttribute('data-v-type',box.dataset.lateType);
          box.setAttribute('data-v',box.dataset.lateV);
        </script>"""
    if case == "two":
        fixture += fixture
    markup = '<!doctype html><meta charset=utf-8><header id="header">Header</header><main style="width:640px">' + fixture + '</main>'
    bootstrap = """for(const x of document.querySelectorAll('.v-instance[data-v-type="MediaPlayer"]')) x.dataset.mockSiteMounted='yes';"""
    if case == "inline-bootstrap":
        markup += '<script>' + bootstrap + '</script>'
    else:
        markup += "<script>document.addEventListener('DOMContentLoaded',()=>{" + bootstrap + "});</script>"
    expected = enabled and native and not malformed and not unrelated and case != "populated"
    result = {}
    def fail(msg):
        result['error'] = str(msg)
        loop.quit()
    def finish(v, r, _):
        try:
            extra = json.loads(v.evaluate_javascript_finish(r).to_string())
            if case == 'two':
                assert extra['liteVideo'] and extra['currentTime'] == 23, extra
                result['c2ActiveTime'] = extra['currentTime']
            else:
                assert extra == [True, True, True, True], extra
                result['promiseRace'] = extra
            loop.quit()
        except Exception as e:
            fail(e)
    def evaluated(v, r, _):
        try:
            state = json.loads(v.evaluate_javascript_finish(r).to_string())
            assert state['header'] == 'Header', state
            assert state['nativeHls'] == native, state
            assert state['lite'] == expected, state
            assert state['siteMounted'] == (not expected), state
            if expected:
                assert state['src'] == row['expected'], state
                assert state['controls'] is False, state
                assert state['boxWidth'] == 640 and state['boxHeight'] == 360, state
                assert state['siteClassPreserved'], state
                if case == 'two':
                    assert state['interaction'] == [True, True, True, True, True], state
                if case == 'redundant-events':
                    assert state['interaction'] == [True] * 8, state
            result.update(state)
            if case == 'two':
                v.evaluate_javascript(c2_script(), -1, WORLD, None, None, finish, None)
            elif case == 'promise-race':
                v.evaluate_javascript('JSON.stringify(window.__litePromiseChecks)', -1, WORLD, None, None, finish, None)
            else:
                loop.quit()
        except Exception as e:
            fail(e)
    def loaded(v, stage):
        if stage != W.LoadEvent.FINISHED: return
        script = '''(() => {
          const box=document.querySelector('main > div'); const v=box.querySelector('video');
          const videos=[...document.querySelectorAll('.nura-lite-media')];
          const interaction=[];
          if(v && videos.length === 2) {
            const states=new Map();
            for(const x of videos) {
              const state={paused:true,requests:0,pauses:0};
              states.set(x,state);
              Object.defineProperty(x,'paused',{get:()=>state.paused});
              x.play=()=>{state.paused=false;state.requests++;return new Promise(()=>{});};
              x.pause=()=>{state.paused=true;state.pauses++;};
            }
            const [a,b]=videos;
            Object.defineProperty(a,'currentTime',{get:()=>11});
            Object.defineProperty(b,'currentTime',{get:()=>23});
            const click=x=>x.parentElement.querySelector('button').click();
            click(a);
            interaction.push(!a.paused && a.classList.contains('nura-lite-active') && !b.hasAttribute('src'));
            click(a);
            interaction.push(a.paused && states.get(a).pauses===1 && a.parentElement.querySelector('button').textContent==='Video abspielen');
            click(a);
            interaction.push(!a.paused && states.get(a).requests===2);
            click(b);
            interaction.push(a.paused && !b.paused && states.get(a).pauses===2);
            interaction.push(!a.classList.contains('nura-lite-active') && b.classList.contains('nura-lite-active'));
          } else if(v && CASE==='redundant-events') {
            let paused=true, error=null;
            const button=box.querySelector('button');
            Object.defineProperty(v,'paused',{get:()=>paused});
            Object.defineProperty(v,'error',{get:()=>error});
            v.play=()=>{paused=false;return new Promise(()=>{});};
            v.pause=()=>{paused=true;};
            const observer=new MutationObserver(()=>{});
            observer.observe(button,{attributes:true,attributeFilter:['aria-label'],childList:true});
            const repeat=name=>{for(let i=0;i<64;i++)v.dispatchEvent(new Event(name));};
            const count=()=>observer.takeRecords().length;
            const state=(label,text)=>button.getAttribute('aria-label')===label && button.textContent===text;
            repeat('pause');
            interaction.push(count()===0 && state('Video abspielen','Video abspielen'));
            button.click();
            interaction.push(count()>0 && state('Video pausieren','Video wird geladen'));
            repeat('play');
            interaction.push(count()===0 && state('Video pausieren','Video wird geladen'));
            button.click();
            interaction.push(count()>0 && state('Video abspielen','Video abspielen'));
            repeat('pause');
            interaction.push(count()===0 && state('Video abspielen','Video abspielen'));
            button.setAttribute('aria-label','external'); button.textContent='external';
            count();
            v.dispatchEvent(new Event('pause'));
            interaction.push(count()>0 && state('Video abspielen','Video abspielen'));
            button.click(); count();
            paused=true; error={code:2}; v.dispatchEvent(new Event('error'));
            const failed=button.getAttribute('aria-label');
            interaction.push(count()>0 && failed.includes('erneut versuchen') && state(failed,failed));
            repeat('error');
            interaction.push(count()===0 && state(failed,failed));
            observer.disconnect();
          } else if(v && CASE==='promise-race') {
            let paused=true, error=null;
            const requests=[];
            const button=box.querySelector('button');
            Object.defineProperty(v,'paused',{get:()=>paused});
            Object.defineProperty(v,'error',{get:()=>error});
            v.play=()=>{paused=false;return new Promise((resolve,reject)=>requests.push({resolve,reject}));};
            v.pause=()=>{paused=true;};
            v.load=()=>{error=null;};
            window.__litePromiseChecks=[];
            button.click();
            button.click();
            button.click();
            requests[0].reject(new Error('old request'));
            queueMicrotask(()=>{
              window.__litePromiseChecks.push(button.textContent==='Video wird geladen');
              paused=true;
              requests[1].reject(new Error('current failure'));
              queueMicrotask(()=>{
                window.__litePromiseChecks.push(button.textContent.includes('erneut versuchen'));
                button.click();
                requests[2].resolve();
                queueMicrotask(()=>{
                  window.__litePromiseChecks.push(button.textContent==='' && !paused);
                  paused=true;
                  error={code:2};
                  v.dispatchEvent(new Event('error'));
                  window.__litePromiseChecks.push(button.textContent.includes('erneut versuchen'));
                });
              });
            });
          } else if(v) {
            v.play=()=>Promise.resolve();
            box.querySelector('button').click();
          }
          const r=box.getBoundingClientRect();
          return JSON.stringify({header:document.querySelector('header').textContent,lite:!!v,
            siteMounted:box.dataset.mockSiteMounted==='yes',src:v?.getAttribute('src')??null,
            siteClassPreserved:box.classList.contains('v-instance'),interaction,
            nativeHls:!!document.createElement('video').canPlayType('application/vnd.apple.mpegurl'),
            controls:v?.hasAttribute('controls')??null,boxWidth:r.width,boxHeight:r.height});
        })()'''
        v.evaluate_javascript(script.replace('CASE',json.dumps(case)), -1, WORLD, None, None, evaluated, None)
    view.connect('load-changed', loaded)
    view.connect('web-process-terminated', lambda *_: fail('WebProcess terminated'))
    source=GLib.timeout_add_seconds(12, lambda: (fail('timeout'), False)[1])
    view.load_html(markup, 'https://example.invalid/' if unrelated else row['page'])
    loop.run()
    GLib.source_remove(source) if result.get('error') != 'timeout' else None
    view.get_wpe_view().unmap()
    print(json.dumps({'fixture':row['file'],'enabled':enabled,'malformed':malformed,'unrelated':unrelated,'case':case,**result}),flush=True)
    if 'error' in result: raise RuntimeError(result['error'])


def main():
    # The fixture directly constructs a WebView, bypassing engine.c's guard.
    # Do not let a developer/CI sandbox bypass produce a qualifying PASS.
    if ('WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS' in os.environ or
            os.environ.get('WEBKIT_USE_SANDBOX', '1') != '1'):
        raise SystemExit('WPE fixture qualification requires the WebKit sandbox')
    parser=argparse.ArgumentParser()
    parser.add_argument('--no-native-hls',action='store_true')
    args=parser.parse_args()
    assert (W.get_major_version(),W.get_minor_version(),W.get_micro_version()) == (2,54,2)
    display=Headless.DisplayHeadless.new()
    if not display.connect(): raise RuntimeError('headless display unavailable')
    rows=json.loads((FIX/'manifest.json').read_text())
    if args.no_native_hls:
        run(rows[0], True, display, native=False)
        print('PASS native-HLS-unavailable fallback')
        return
    for row in rows:
        run(row, True, display)
        run(row, False, display)
    run(rows[0], True, display, malformed=True)
    run(rows[0], True, display, unrelated=True)
    for case in ('populated','late-attributes','inline-bootstrap','two','promise-race','redundant-events'):
        run(rows[0], True, display, case=case)
    print('PASS 16 WPE fixture cases')

if __name__ == '__main__': main()
