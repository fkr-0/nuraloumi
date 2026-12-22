/* SPDX-License-Identifier: MIT
 * Media-source detector (probe, logging only). Enabled with NURABROWSER_MEDIA_SNIFF=1.
 * Reports media URLs the page uses so a native-player hand-off can be qualified.
 * It never changes page behaviour: hooks call through unmodified.
 */
#ifndef NURA_MEDIA_SNIFF_H
#define NURA_MEDIA_SNIFF_H
#include <string.h>

static const char nura_media_sniff_script[] =
    "(() => {\n"
    "  'use strict';\n"
    "  if (window.__nuraSniff) return;\n"
    "  const H = window.webkit && window.webkit.messageHandlers && window.webkit.messageHandlers.nuraMedia;\n"
    "  if (!H) return;\n"
    "  Object.defineProperty(window, '__nuraSniff', {value: 1});\n"
    "  const seen = new Set();\n"
    "  const MEDIA = /\\.(m3u8|mpd|mp4|m4v|webm|mov|mp3|m4a)(\\?|#|$)/i;\n"
    "  const top_ = (() => { try { return window === window.top; } catch (_) { return false; } })();\n"
    "  function rep(kind, url, extra) {\n"
    "    try {\n"
    "      const u = new URL(url, location.href).href;\n"
    "      const k = kind + ' ' + u;\n"
    "      if (seen.has(k) || seen.size > 400) return;\n"
    "      seen.add(k);\n"
    "      H.postMessage(JSON.stringify(Object.assign({kind, url: u.slice(0, 400), page: location.href.slice(0, 200), top: top_}, extra || {})));\n"
    "    } catch (_) {}\n"
    "  }\n"
    "  const of = window.fetch;\n"
    "  if (of) window.fetch = function (input) {\n"
    "    try { const u = typeof input === 'string' ? input : input && input.url; if (u && MEDIA.test(u)) rep('fetch', u); } catch (_) {}\n"
    "    return of.apply(this, arguments);\n"
    "  };\n"
    "  const ox = XMLHttpRequest.prototype.open;\n"
    "  XMLHttpRequest.prototype.open = function (m, u) {\n"
    "    try { if (MEDIA.test(String(u))) rep('xhr', String(u)); } catch (_) {}\n"
    "    return ox.apply(this, arguments);\n"
    "  };\n"
    "  if (window.MediaSource) {\n"
    "    const oa = MediaSource.prototype.addSourceBuffer;\n"
    "    MediaSource.prototype.addSourceBuffer = function (t) {\n"
    "      rep('mse-sourcebuffer', location.href, {mime: String(t)});\n"
    "      return oa.apply(this, arguments);\n"
    "    };\n"
    "  }\n"
    "  function vids() {\n"
    "    document.querySelectorAll('video').forEach(v => {\n"
    "      const s = v.currentSrc || v.src;\n"
    "      if (s) rep(s.startsWith('blob:') ? 'video-blob' : 'video-src', s,\n"
    "        {dur: isFinite(v.duration) ? Math.round(v.duration) : (v.duration === Infinity ? 'inf' : null), w: v.videoWidth, h: v.videoHeight});\n"
    "      else if (v.srcObject) rep('video-srcobject', location.href);\n"
    "      v.querySelectorAll('source[src]').forEach(x => rep('source-tag', x.src));\n"
    "    });\n"
    "  }\n"
    "  for (const e of ['loadstart', 'loadedmetadata', 'playing'])\n"
    "    document.addEventListener(e, ev => { if (ev.target && ev.target.tagName === 'VIDEO') vids(); }, true);\n"
    "  document.addEventListener('play', ev => {\n"
    "    const v = ev.target;\n"
    "    if (!v || v.tagName !== 'VIDEO' || window.__nuraHandedOff) return;\n"
    "    const d = v.duration;\n"
    "    // Report user-started playback only (the play event): audible, not a loop, not a short teaser.\n"
    "    // The browser may never reach 'playing' for a stream it cannot decode, so do not wait for it.\n"
    "    if (v.muted || v.volume === 0 || v.loop) return;\n"
    "    if (!(d === Infinity || isNaN(d) || d > 20)) return;\n"
    "    window.__nuraHandedOff = 1;\n"
    "    const s = v.currentSrc || v.src || '';\n"
    "    H.postMessage(JSON.stringify({kind: 'playing', url: s.slice(0, 400), page: location.href.slice(0, 300), dur: d === Infinity ? 'inf' : (isNaN(d) ? null : Math.round(d)), w: v.videoWidth, h: v.videoHeight, top: top_}));\n"
    "  }, true);\n"
    "  setInterval(() => {\n"
    "    try { performance.getEntriesByType('resource').forEach(e => { if (MEDIA.test(e.name)) rep('resource-' + e.initiatorType, e.name); }); } catch (_) {}\n"
    "    vids();\n"
    "  }, 3000);\n"
    "})();\n"
    ;

static void
nura_media_sniff_on_message(WebKitUserContentManager *manager, JSCValue *value,
                            gpointer user_data)
{
    (void)manager;
    g_autofree gchar *text = jsc_value_to_string(value);
    g_message("NURA_MEDIA_SNIFF %s", text ? text : "(null)");
    if (text && g_strcmp0(g_getenv("NURABROWSER_MEDIA_HANDOFF"), "1") == 0 &&
        strstr(text, "\"kind\":\"playing\"")) {
        /* The sandboxed engine cannot start a player: pause the page and let the
         * outer launcher (which reads this log line) open the native player. */
        g_message("NURA_MEDIA_HANDOFF %s", text);
        /* The app discards engine stderr, so also publish the request as a file
         * in the (shared) runtime directory for the outer watcher. */
        const gchar *hf = g_getenv("NURABROWSER_HANDOFF_FILE");
        if (hf && *hf) {
            g_autoptr(GError) err = NULL;
            if (!g_file_set_contents(hf, text, -1, &err))
                g_message("NURA_MEDIA_HANDOFF_FILE_FAILED %s", err->message);
        }
        if (user_data)
            webkit_web_view_evaluate_javascript(WEBKIT_WEB_VIEW(user_data),
                "document.querySelectorAll('video').forEach(v => { try { v.pause(); } catch (_) {} });",
                -1, NULL, NULL, NULL, NULL, NULL);
    }
}

static void
nura_media_sniff_on_resource(WebKitWebView *view, WebKitWebResource *resource,
                             WebKitURIRequest *request, gpointer user_data)
{
    (void)view; (void)resource; (void)user_data;
    static GRegex *re;
    if (!re)
        re = g_regex_new("\\.(m3u8|mpd|mp4|m4v|webm|mov|mp3|m4a)([?#]|$)",
                         G_REGEX_CASELESS, 0, NULL);
    const gchar *uri = webkit_uri_request_get_uri(request);
    if (uri && re && g_regex_match(re, uri, 0, NULL)) {
        g_autofree gchar *cut = g_strndup(uri, 400);
        g_message("NURA_MEDIA_NET %s", cut);
    }
}

static void
nura_install_media_sniff(WebKitWebView *view)
{
    if (g_strcmp0(g_getenv("NURABROWSER_MEDIA_SNIFF"), "1") != 0)
        return;
    WebKitUserContentManager *manager = webkit_web_view_get_user_content_manager(view);
    if (!webkit_user_content_manager_register_script_message_handler(manager, "nuraMedia", NULL)) {
        g_message("NURA_MEDIA_SNIFF_UNAVAILABLE handler registration failed");
        return;
    }
    g_signal_connect(manager, "script-message-received::nuraMedia",
                     G_CALLBACK(nura_media_sniff_on_message), view);
    WebKitUserScript *script = webkit_user_script_new(
        nura_media_sniff_script, WEBKIT_USER_CONTENT_INJECT_ALL_FRAMES,
        WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, NULL, NULL);
    webkit_user_content_manager_add_script(manager, script);
    webkit_user_script_unref(script);
    g_signal_connect(view, "resource-load-started",
                     G_CALLBACK(nura_media_sniff_on_resource), NULL);
    g_message("NURA_MEDIA_SNIFF_ENABLED");
}
#endif
