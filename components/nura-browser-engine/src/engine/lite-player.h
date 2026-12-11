/* SPDX-License-Identifier: MIT
 * Embedded user content: no runtime file lookup or platform dependency.
 * The test harness extracts these exact C string literals.
 */
#ifndef NURA_LITE_PLAYER_H
#define NURA_LITE_PLAYER_H

static const char nura_lite_script[] =
    "(() => {\n"
    "  'use strict';\n"
    "  if (location.protocol !== 'https:' || !['www.tagesschau.de','tagesschau.de'].includes(location.hostname)) return;\n"
    "  const selector = '.v-instance[data-v-type=\"MediaPlayer\"][data-v]';\n"
    "  function https(value) {\n"
    "    try { const u = new URL(value); return u.protocol === 'https:' && !u.username && !u.password ? u : null; }\n"
    "    catch (_) { return null; }\n"
    "  }\n"
    "  function source(config) {\n"
    "    if (!config || config.playerType !== 'video' || config.ratio !== '16x9') return null;\n"
    "    const streams = config.mc && config.mc.streams;\n"
    "    if (!Array.isArray(streams)) return null;\n"
    "    for (const stream of streams) {\n"
    "      if (!stream || stream.kind !== 'main' || stream.isAudioOnly || !Array.isArray(stream.media)) continue;\n"
    "      for (const media of stream.media) {\n"
    "        if (!media || !['application/vnd.apple.mpegurl','application/x-mpegurl'].includes(media.mimeType)) continue;\n"
    "        const u = https(media.url);\n"
    "        if (u && /\\.m3u8$/i.test(u.pathname)) return u.href;\n"
    "      }\n"
    "    }\n"
    "    return null;\n"
    "  }\n"
    "  function replace(box) {\n"
    "    // Never dismantle an already mounted site player. Unknown schemas fall back unchanged.\n"
    "    if (box.children.length) return;\n"
    "    let config;\n"
    "    try { config = JSON.parse(box.getAttribute('data-v')); } catch (_) { return; }\n"
    "    const url = source(config);\n"
    "    if (!url) return;\n"
    "    const video = document.createElement('video');\n"
    "    video.className = 'nura-lite-media';\n"
    "    video.preload = 'none';\n"
    "    video.playsInline = true;\n"
    "    const poster = https(config.posterImage && config.posterImage.urlS);\n"
    "    if (poster) video.poster = poster.href;\n"
    "    const button = document.createElement('button');\n"
    "    button.className = 'nura-lite-toggle';\n"
    "    button.type = 'button';\n"
    "    function update() {\n"
    "      const label = video.error ? 'Video nicht verf\u00fcgbar \u2013 erneut versuchen' : video.paused ? 'Video abspielen' : 'Video pausieren';\n"
    "      button.setAttribute('aria-label', label);\n"
    "      button.textContent = video.paused ? label : '';\n"
    "    }\n"
    "    button.addEventListener('click', () => {\n"
    "      if (!video.paused) { video.pause(); return; }\n"
    "      if (!video.getAttribute('src')) video.src = url;\n"
    "      else if (video.error) video.load();\n"
    "      video.play().catch(update);\n"
    "    });\n"
    "    for (const event of ['play','pause','ended','error']) video.addEventListener(event, update);\n"
    "    update();\n"
    "    // The site's bootstrap selects .v-instance[data-v-type]. Remove only this\n"
    "    // container from that set, before its player has initialized.\n"
    "    box.classList.remove('v-instance','preloadingskeleton--mediaplayer--16x9');\n"
    "    box.classList.add('nura-lite-player');\n"
    "    box.removeAttribute('data-v-type');\n"
    "    box.append(video, button);\n"
    "  }\n"
    "  function scan(node) {\n"
    "    if (node.nodeType !== 1 && node.nodeType !== 9) return;\n"
    "    if (node.nodeType === 1 && node.matches(selector)) replace(node);\n"
    "    node.querySelectorAll(selector).forEach(replace);\n"
    "  }\n"
    "  // Parser-time interception; no polling, frame callbacks, or timeupdate.\n"
    "  const observer = new MutationObserver(records => {\n"
    "    for (const record of records) for (const node of record.addedNodes) scan(node);\n"
    "  });\n"
    "  observer.observe(document, {childList:true, subtree:true});\n"
    "  scan(document);\n"
    "  document.addEventListener('DOMContentLoaded', () => {\n"
    "    scan(document); observer.disconnect();\n"
    "  }, {once:true});\n"
    "})();\n"
    ;

static const char nura_lite_style[] =
    "div.nura-lite-player { position:relative; aspect-ratio:16 / 9; width:100%; overflow:hidden; background:#000; }\n"
    ".nura-lite-player > video.nura-lite-media { position:absolute; inset:0; width:100%; height:100%; object-fit:contain; }\n"
    ".nura-lite-player > button.nura-lite-toggle { position:absolute; inset:0; width:100%; height:100%; padding:0; border:0; color:white; background:transparent; font:inherit; cursor:pointer; text-shadow:0 1px 5px black,0 1px 5px black; }\n"
    ".nura-lite-player > button.nura-lite-toggle:focus-visible { outline:3px solid white; outline-offset:-4px; }\n"
    ;

static void
nura_install_lite_player(WebKitWebView *view)
{
    if (g_strcmp0(g_getenv("NURABROWSER_LITE_VIDEO"), "1") != 0)
        return;
    const gchar *allow[] = { "https://www.tagesschau.de/*", "https://tagesschau.de/*", NULL };
    WebKitUserContentManager *manager = webkit_web_view_get_user_content_manager(view);
    WebKitUserScript *script = webkit_user_script_new_for_world(
        nura_lite_script, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
        WEBKIT_USER_SCRIPT_INJECT_AT_DOCUMENT_START, "nura-lite-video", allow, NULL);
    WebKitUserStyleSheet *style = webkit_user_style_sheet_new_for_world(
        nura_lite_style, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
        WEBKIT_USER_STYLE_LEVEL_USER, "nura-lite-video", allow, NULL);
    webkit_user_content_manager_add_script(manager, script);
    webkit_user_content_manager_add_style_sheet(manager, style);
    webkit_user_script_unref(script);
    webkit_user_style_sheet_unref(style);
    g_message("NURABROWSER_LITE_VIDEO_ENABLED");
}
#endif
