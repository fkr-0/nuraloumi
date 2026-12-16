/* SPDX-License-Identifier: MIT
 * Embedded user content: no runtime file lookup or platform dependency.
 * The test harness extracts these exact C string literals.
 */
#ifndef NURA_LITE_PLAYER_H
#define NURA_LITE_PLAYER_H

static const char nura_lite_script_prefix[] =
    "(() => {\n"
    "  'use strict';\n"
    "  if (location.protocol !== 'https:' || !['www.tagesschau.de','tagesschau.de'].includes(location.hostname)) return;\n"
    "  const selector = '.v-instance[data-v-type=\"MediaPlayer\"][data-v]';\n"
    "  let active = null;\n"
    "  let nativeHls;\n"
    "  function https(value) {\n"
    "    if (typeof value !== 'string') return null;\n"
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
    "    // Leave mounted players and nonempty fallback content alone.\n"
    "    if (nativeHls === false || !box.isConnected || box.children.length || box.textContent.trim()) return;\n"
    "    let config;\n"
    "    try { config = JSON.parse(box.getAttribute('data-v')); } catch (_) { return; }\n"
    "    const url = source(config);\n"
    "    if (!url) return;\n"
    "    const video = document.createElement('video');\n"
    "    if (nativeHls === undefined) nativeHls = !!video.canPlayType('application/vnd.apple.mpegurl');\n"
    "    if (!nativeHls) return;\n"
    "    video.className = 'nura-lite-media';\n"
    "    video.preload = 'none';\n"
    "    video.playsInline = true;\n"
    "    const poster = https(config.posterImage && config.posterImage.urlS);\n"
    "    if (poster) video.poster = poster.href;\n"
    "    const button = document.createElement('button');\n"
    "    button.className = 'nura-lite-toggle';\n"
    "    button.type = 'button';\n"
    ;

static const char nura_lite_script[] =
    "    let attempt = 0, pending = false, failed = false;\n"
    "    function update() {\n"
    "      const stop = pending || !video.paused;\n"
    "      const label = stop ? 'Video pausieren' : failed || video.error ?\n"
    "        'Video nicht verf\\u00fcgbar \\u2013 erneut versuchen' : 'Video abspielen';\n"
    "      // Only our own button: avoid redundant DOM writes on repeated media events.\n"
    "      // Read the live DOM so a site-side change is still repaired.\n"
    "      const text = pending ? 'Video wird geladen' : stop ? '' : label;\n"
    "      if (button.getAttribute('aria-label') !== label) button.setAttribute('aria-label', label);\n"
    "      if (button.textContent !== text) button.textContent = text;\n"
    "    }\n"
    "    function stop() {\n"
    "      ++attempt;\n"
    "      pending = false;\n"
    "      video.pause();\n"
    "      update();\n"
    "    }\n"
    "    button.addEventListener('click', () => {\n"
    "      if (pending || !video.paused) { stop(); return; }\n"
    "      // Only a user-started lite player becomes active. Do not pause site players.\n"
    "      if (active && active.video !== video) {\n"
    "        active.stop();\n"
    "        active.video.classList.remove('nura-lite-active');\n"
    "      }\n"
    "      active = {video, stop};\n"
    "      video.classList.add('nura-lite-active');\n"
    "      const token = ++attempt;\n"
    "      pending = true;\n"
    "      failed = false;\n"
    "      if (!video.getAttribute('src')) video.src = url;\n"
    "      else if (video.error) video.load();\n"
    "      update();\n"
    "      video.play().then(() => {\n"
    "        if (token !== attempt) return;\n"
    "        pending = false;\n"
    "        update();\n"
    "      }, () => {\n"
    "        if (token !== attempt) return;\n"
    "        pending = false;\n"
    "        failed = true;\n"
    "        update();\n"
    "      });\n"
    "    });\n"
    "    for (const event of ['play','pause','ended','error']) video.addEventListener(event, () => {\n"
    "      if (event === 'error' || event === 'ended') {\n"
    "        ++attempt;\n"
    "        pending = false;\n"
    "        failed = event === 'error';\n"
    "      }\n"
    "      update();\n"
    "    });\n"
    "    update();\n"
    "    // Removing the discriminator alone excludes this box from the observed\n"
    "    // bootstrap; keep the generic v-instance styling hook.\n"
    "    box.classList.remove('preloadingskeleton--mediaplayer--16x9');\n"
    "    box.classList.add('nura-lite-player');\n"
    "    box.removeAttribute('data-v-type');\n"
    "    box.append(video, button);\n"
    "  }\n"
    "  function scan(node) {\n"
    "    if (node.nodeType !== 1 && node.nodeType !== 9) return;\n"
    "    if (node.nodeType === 1 && node.matches(selector)) replace(node);\n"
    "    node.querySelectorAll(selector).forEach(replace);\n"
    "  }\n"
    "  // Parser-time interception, including attributes assigned after insertion.\n"
    "  // Stop observing before playback; no steady-state mutation or timer overhead.\n"
    "  const observer = new MutationObserver(records => {\n"
    "    for (const record of records) {\n"
    "      if (record.type === 'attributes') {\n"
    "        if (record.target.matches(selector)) replace(record.target);\n"
    "      } else {\n"
    "        for (const node of record.addedNodes) scan(node);\n"
    "      }\n"
    "    }\n"
    "  });\n"
    "  observer.observe(document, {childList:true, subtree:true, attributes:true,\n"
    "    attributeFilter:['data-v','data-v-type']});\n"
    "  scan(document);\n"
    "  function finish() { scan(document); observer.disconnect(); }\n"
    "  if (document.readyState === 'loading')\n"
    "    document.addEventListener('DOMContentLoaded', finish, {once:true});\n"
    "  else finish();\n"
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
    g_autofree gchar *source = g_strconcat(nura_lite_script_prefix, nura_lite_script, NULL);
    WebKitUserScript *script = webkit_user_script_new_for_world(
        source, WEBKIT_USER_CONTENT_INJECT_TOP_FRAME,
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
