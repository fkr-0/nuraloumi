/* SPDX-License-Identifier: MIT
 *
 * NuraBrowser's single-threaded WPEPlatform lifecycle. Platform selection is
 * performed by WebKit using WPE_PLATFORM, not a libwpe backend object.
 */
#include "engine.h"

#include <nurabrowser/contract.h>
#include <wpe/wpe-platform.h>

#include "lite-player.h"
#include "media-sniff.h"
#include "../navigation/startup.h"

#include <errno.h>
#include <json-glib/json-glib.h>
#include <math.h>
#include <glib-unix.h>
#include <glib/gstdio.h>
#include <signal.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct {
    NuraBrowserContext context;
    int result;
    gboolean stopping;
    gboolean nav_attached;
    gboolean control_started;
    gboolean require_load_completion;
    guint sigint_source;
    guint sigterm_source;
    guint timer_source;
    guint media_probe_source;
    GCancellable *media_probe_cancel;
    WPEView *wpe_view;       /* Borrowed: owned by context.view. */
    WPEDisplay *display;     /* Borrowed: owned by WPEView. */
} NuraBrowserEngine;

static void on_wpe_closed(WPEView *view, gpointer user_data);
static void on_display_disconnected(WPEDisplay *display, GError *error, gpointer user_data);
static void on_web_process_terminated(WebKitWebView *view,
                                      WebKitWebProcessTerminationReason reason,
                                      gpointer user_data);
static gboolean on_load_failed(WebKitWebView *view, WebKitLoadEvent stage,
                               const char *uri, GError *error, gpointer user_data);
static void on_load_changed(WebKitWebView *view, WebKitLoadEvent stage,
                            gpointer user_data);

/* WPE 2.54's GStreamer WebCodecs decoder can crash on some ARMv7 media
 * capability probes (VideoDecoder.isConfigSupported -> gst_caps_set_simple).
 * Keep the workaround opt-in until a matching WebKit/GStreamer fix lands;
 * ordinary HTML video, MSE and HLS must remain available. */
static gboolean
configure_webcodecs_compatibility(WebKitWebView *view, GError **error)
{
#ifndef NURA_PRODUCER_PROFILE
#define NURA_PRODUCER_PROFILE "system"
#endif
    /* The distro SDK may contain video even for the browser-only engine.
     * Disable media elements/MSE before loading a page. An explicitly
     * selected media-capable producer leaves ordinary WebKit settings alone;
     * this does not assert codec, GL, or physical presentation availability. */
    if (g_strcmp0(NURA_PRODUCER_PROFILE, "browser-only") == 0) {
        WebKitSettings *settings = webkit_web_view_get_settings(view);
        if (!settings) {
            g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_FAILED,
                                "WPE browser-only settings unavailable");
            return FALSE;
        }
        webkit_settings_set_enable_media(settings, FALSE);
        webkit_settings_set_enable_mediasource(settings, FALSE);
        if (webkit_settings_get_enable_media(settings) ||
            webkit_settings_get_enable_mediasource(settings)) {
            g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_FAILED,
                                "WPE browser-only media policy not applied");
            return FALSE;
        }
    }
    const char *disable_video = g_getenv("NURA_DISABLE_WEB_CODECS_VIDEO");
    if (!disable_video || g_strcmp0(disable_video, "0") == 0)
        return TRUE;
    if (g_strcmp0(disable_video, "1") != 0) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_INVALID_ARGUMENT,
                            "NURA_DISABLE_WEB_CODECS_VIDEO must be 0 or 1");
        return FALSE;
    }

    g_autoptr(WebKitFeatureList) features = webkit_settings_get_all_features();
    WebKitFeature *video = features ?
        webkit_feature_list_find(features, "WebCodecsVideo") : NULL;
    WebKitSettings *settings = webkit_web_view_get_settings(view);
    if (!video || !settings) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_NOT_SUPPORTED,
                            "WPE does not expose the WebCodecsVideo feature");
        return FALSE;
    }
    webkit_settings_set_feature_enabled(settings, video, FALSE);
    if (webkit_settings_get_feature_enabled(settings, video)) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_FAILED,
                            "WebCodecsVideo could not be disabled");
        return FALSE;
    }
    g_message("NuraBrowser: WebCodecsVideo disabled for ARMv7 media compatibility");
    return TRUE;
}

/* Opt-in, bounded, metadata-only HTMLMediaElement diagnostics. No URL, title,
 * page text, resource name or error message is ever serialized. The numeric
 * frame counter deliberately remains null when the browser lacks its API. */
static const char media_probe_script[] =
    "(() => { const selected=()=>document.querySelector('video.nura-lite-media.nura-lite-active')||document.querySelector('video');const v=selected();"
    "if(!window.__nuraC2State){"
    "const t={seq:0,events:[],bound:new WeakSet(),seen:new WeakSet(),"
    "lastVideo:null,lastState:null};window.__nuraC2State=t;"
    "const types=['play','pause','seeking','seeked','playing','waiting',"
    "'stalled','canplay','loadedmetadata','error','ended'];"
    "t.record=(x,kind)=>{"
    "t.events.push([++t.seq,kind,Math.round(performance.now()),"
    "Number.isFinite(x.currentTime)?x.currentTime:null,!!x.paused,"
    "x.readyState,!!x.seeking]);if(t.events.length>12)t.events.shift()};"
    "t.accept=(x,kind,e)=>{if(x!==selected()||"
    "t.seen.has(e))return;t.seen.add(e);t.record(x,kind)};"
    "types.forEach((name,index)=>document.addEventListener(name,e=>"
    "t.accept(e.target,index+1,e),true));"
    "t.bind=x=>{if(t.bound.has(x))return;t.bound.add(x);"
    "types.forEach((name,index)=>x.addEventListener(name,e=>"
    "t.accept(x,index+1,e)))};"
    "t.sample=x=>{if(!x){t.lastVideo=null;t.lastState=null;return;}"
    "t.bind(x);const key=[!!x.paused,x.readyState,!!x.seeking].join(',');"
    "if(t.lastVideo!==x||t.lastState!==key){"
    "t.lastVideo=x;t.lastState=key;t.record(x,12)}}}"
    "window.__nuraC2State.sample(v);"
    "const m=typeof MediaSource !== 'undefined';"
    "const codec='video/mp4; codecs=\"avc1.42E01E, mp4a.40.2\"';"
    "const h=v ? v.canPlayType('application/vnd.apple.mpegurl') : '';"
    "const f=v && v.getVideoPlaybackQuality ? v.getVideoPlaybackQuality() : null;"
    "const b=v && v.buffered ? v.buffered.length : 0;"
    "if(v && !v.__nuraC2){v.__nuraC2={playing:false,stalled:false};"
    "v.addEventListener('playing',()=>v.__nuraC2.playing=true);"
    "v.addEventListener('stalled',()=>v.__nuraC2.stalled=true);"
    "v.addEventListener('error',()=>v.__nuraC2.error=true)}"
    "if(!window.__nuraC2Rejection){window.__nuraC2Rejection={rejected:false};"
    "addEventListener('unhandledrejection',e=>{if(e.reason &&"
    "(e.reason.name==='NotAllowedError'||e.reason.name==='NotSupportedError'))"
    "window.__nuraC2Rejection.rejected=true})}"
    "return JSON.stringify({videoCount:document.querySelectorAll('video').length,"
    "monotonicMs:Math.round(performance.now()),mse:m,"
    "mseH264Aac:m ? MediaSource.isTypeSupported(codec) : false,"
    "h264aac:v ? v.canPlayType(codec)!=='' : null,"
    "nativeHls:h!=='',readyState:v ? v.readyState : null,"
    "networkState:v ? v.networkState : null,"
    "networkError:!!(v && v.networkState===3),"
    "mediaError:!!(v && (v.error || v.__nuraC2.error)),"
    "playRejected:window.__nuraC2Rejection.rejected,"
    "stalled:!!(v && v.__nuraC2.stalled),"
    "playingEvent:!!(v && v.__nuraC2.playing),"
    "currentTime:v ? v.currentTime : null,"
    "presentedFrames:f ? f.totalVideoFrames : null,"
    "totalVideoFrames:f ? f.totalVideoFrames : null,"
    "stateEventsDropped:window.__nuraC2State.seq-window.__nuraC2State.events.length,"
    "stateEvents:window.__nuraC2State.events,"
    "droppedVideoFrames:f ? f.droppedVideoFrames : null,"
    "seeking:!!(v && v.seeking),seekableRanges:v ? v.seekable.length : 0,"
    "seekableStart:v && v.seekable.length ? v.seekable.start(0) : null,"
    "seekableEnd:v && v.seekable.length ? v.seekable.end(v.seekable.length-1) : null,"
    "bufferedRanges:b,playing:!!(v && !v.paused && !v.ended),"
    "paused:v ? v.paused : null,muted:v ? v.muted : null,"
    "volume:v ? v.volume : null,duration:v ? v.duration : null,"
    "videoWidth:v ? v.videoWidth : null,videoHeight:v ? v.videoHeight : null,"
    "audioTrackCount:v && v.audioTracks ? v.audioTracks.length : null,"
    "audioDecodedBytes:v && Number.isFinite(v.webkitAudioDecodedByteCount) ? v.webkitAudioDecodedByteCount : null,"
    "bufferedAhead:v && b ? v.buffered.end(b-1)-v.currentTime : null,"
    "liteVideo:!!(v && v.classList.contains('nura-lite-media') && v.parentElement && v.parentElement.classList.contains('nura-lite-player')),"
    "iframeCount:document.querySelectorAll('iframe').length,"
    "audioCount:document.querySelectorAll('audio').length})"
    "})()";

/* Only numeric/boolean/null fields from the explicit schema may enter logs.
 * Re-serialize the parsed object rather than logging the raw JS string. */
static char *
sanitize_media_probe_json(const char *json)
{
    static const char * const booleans[] = {
        "mse", "mseH264Aac", "nativeHls", "networkError", "mediaError",
        "playRejected", "stalled", "playingEvent", "playing", "seeking",
        "h264aac", "paused", "muted", "liteVideo"
    };
    static const char * const numbers[] = {
        "videoCount", "monotonicMs", "readyState", "networkState",
        "currentTime", "presentedFrames", "totalVideoFrames", "droppedVideoFrames",
        "stateEventsDropped",
        "seekableRanges", "seekableStart", "seekableEnd", "bufferedRanges",
        "volume", "duration", "videoWidth", "videoHeight", "audioTrackCount",
        "audioDecodedBytes", "bufferedAhead", "iframeCount", "audioCount"
    };
    if (!json || strlen(json) >= 4096)
        return NULL;
    g_autoptr(JsonParser) parser = json_parser_new();
    if (!json_parser_load_from_data(parser, json, -1, NULL))
        return NULL;
    JsonNode *root = json_parser_get_root(parser);
    if (!root || !JSON_NODE_HOLDS_OBJECT(root))
        return NULL;
    JsonObject *object = json_node_get_object(root);
    if (json_object_get_size(object) != G_N_ELEMENTS(booleans) + G_N_ELEMENTS(numbers) + 1)
        return NULL;
    for (guint i = 0; i < G_N_ELEMENTS(booleans); i++) {
        JsonNode *node = json_object_get_member(object, booleans[i]);
        if (!node || (!JSON_NODE_HOLDS_NULL(node) &&
            (!JSON_NODE_HOLDS_VALUE(node) || json_node_get_value_type(node) != G_TYPE_BOOLEAN)))
            return NULL;
    }
    for (guint i = 0; i < G_N_ELEMENTS(numbers); i++) {
        JsonNode *node = json_object_get_member(object, numbers[i]);
        if (!node)
            return NULL;
        if (JSON_NODE_HOLDS_NULL(node))
            continue;
        if (!JSON_NODE_HOLDS_VALUE(node))
            return NULL;
        GType type = json_node_get_value_type(node);
        if (type != G_TYPE_INT64 && type != G_TYPE_DOUBLE)
            return NULL;
        if (!isfinite(json_node_get_double(node)))
            return NULL;
    }
    /* State event tuple: sequence, kind (1..11 = DOM event, 12 = sampled state), monotonic milliseconds,
     * media seconds (or null), paused, readyState, seeking. Replay the last
     * twelve events every poll; consumers deduplicate by document/sequence.
     * The cumulative eviction counter identifies gaps. Never log page text. */
    JsonNode *events_node = json_object_get_member(object, "stateEvents");
    if (!events_node || !JSON_NODE_HOLDS_ARRAY(events_node))
        return NULL;
    JsonArray *events = json_node_get_array(events_node);
    if (json_array_get_length(events) > 12)
        return NULL;
    JsonNode *evicted = json_object_get_member(object, "stateEventsDropped");
    if (!JSON_NODE_HOLDS_VALUE(evicted) ||
        json_node_get_value_type(evicted) != G_TYPE_INT64)
        return NULL;
    gint64 previous = json_node_get_int(evicted);
    if (previous < 0 || previous > G_GINT64_CONSTANT(9007199254740980))
        return NULL;
    gint64 previous_time = -1;
    for (guint i = 0; i < json_array_get_length(events); i++) {
        JsonNode *entry = json_array_get_element(events, i);
        if (!JSON_NODE_HOLDS_ARRAY(entry))
            return NULL;
        JsonArray *tuple = json_node_get_array(entry);
        if (json_array_get_length(tuple) != 7)
            return NULL;
        for (guint j = 0; j < 7; j++) {
            JsonNode *field = json_array_get_element(tuple, j);
            if (j == 3 && JSON_NODE_HOLDS_NULL(field))
                continue;
            if (!JSON_NODE_HOLDS_VALUE(field))
                return NULL;
            GType type = json_node_get_value_type(field);
            if (j == 4 || j == 6) {
                if (type != G_TYPE_BOOLEAN)
                    return NULL;
            } else if (j == 3) {
                if ((type != G_TYPE_INT64 && type != G_TYPE_DOUBLE) ||
                    !isfinite(json_node_get_double(field)) ||
                    json_node_get_double(field) < 0)
                    return NULL;
            } else if (type != G_TYPE_INT64) {
                return NULL;
            }
        }
        gint64 seq = json_array_get_int_element(tuple, 0);
        gint64 kind = json_array_get_int_element(tuple, 1);
        gint64 stamp = json_array_get_int_element(tuple, 2);
        gint64 ready = json_array_get_int_element(tuple, 5);
        if (seq != previous + 1 || kind < 1 || kind > 12 ||
            stamp < 0 || stamp < previous_time || ready < 0 || ready > 4)
            return NULL;
        previous = seq;
        previous_time = stamp;
    }
    return json_to_string(root, FALSE);
}

static void
on_media_probe_result(GObject *source, GAsyncResult *result, gpointer user_data)
{
    (void)user_data;
    g_object_set_data(source, "nura-media-c2-pending", NULL);
    g_autoptr(GError) error = NULL;
    JSCValue *value = webkit_web_view_evaluate_javascript_finish(
        WEBKIT_WEB_VIEW(source), result, &error);
    if (!value) {
        if (g_error_matches(error, G_IO_ERROR, G_IO_ERROR_CANCELLED))
            return;
        g_message("NURA_MEDIA_C2 {\"probeError\":true}");
        return;
    }
    g_autofree char *json = jsc_value_to_string(value);
    g_autofree char *safe_json = sanitize_media_probe_json(json);
    if (safe_json)
        g_message("NURA_MEDIA_C2 %s", safe_json);
    else
        g_message("NURA_MEDIA_C2 {\"probeError\":true}");
    g_object_unref(value);
}

static gboolean
poll_media_probe(gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    if (!engine->context.view ||
        g_object_get_data(G_OBJECT(engine->context.view), "nura-media-c2-pending"))
        return G_SOURCE_CONTINUE;
    g_object_set_data(G_OBJECT(engine->context.view), "nura-media-c2-pending", GINT_TO_POINTER(1));
    webkit_web_view_evaluate_javascript(engine->context.view,
        media_probe_script, -1, "nura-media-c2", NULL, engine->media_probe_cancel,
        on_media_probe_result, NULL);
    return G_SOURCE_CONTINUE;
}

static void
request_stop(NuraBrowserEngine *engine, int result)
{
    if (engine->stopping)
        return;
    engine->stopping = TRUE;
    engine->result = result;
    if (engine->context.loop)
        g_main_loop_quit(engine->context.loop);
}

/* Keep one compositor toplevel; inactive WebKitWebView instances continue to
 * own independent history and WebProcesses without creating GTK windows.
 * Moving a view to the existing WPEPlatform toplevel is rejected if the
 * platform does not actually perform the attachment; never pretend to
 * support tabs while producing extra uncontrolled windows. */
static gboolean
activate_webkit_tab(WebKitWebView *old, WebKitWebView *next,
                    gpointer user_data, GError **error)
{
    NuraBrowserEngine *engine = user_data;
    if (!configure_webcodecs_compatibility(next, error))
        return FALSE;
    WPEView *old_wpe = webkit_web_view_get_wpe_view(old);
    WPEView *new_wpe = webkit_web_view_get_wpe_view(next);
    if (!old_wpe || !new_wpe) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_NOT_SUPPORTED,
                            "WPEPlatform view unavailable for tab switch");
        return FALSE;
    }
    WPEToplevel *toplevel = wpe_view_get_toplevel(old_wpe);
    if (!toplevel) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_NOT_SUPPORTED,
                            "No WPEPlatform toplevel available for tabs");
        return FALSE;
    }
    g_object_ref(toplevel);
    WPEToplevel *new_top = wpe_view_get_toplevel(new_wpe);
    if (new_top != toplevel) {
        wpe_view_set_visible(new_wpe, FALSE);
        wpe_view_set_toplevel(old_wpe, NULL);
        wpe_view_set_toplevel(new_wpe, toplevel);
        if (wpe_view_get_toplevel(new_wpe) != toplevel) {
            wpe_view_set_toplevel(old_wpe, toplevel);
            g_object_unref(toplevel);
            g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_NOT_SUPPORTED,
                                "WPEPlatform cannot move WebKit tabs to shared toplevel");
            return FALSE;
        }
    }
    wpe_view_set_visible(old_wpe, FALSE);
    wpe_view_set_visible(new_wpe, TRUE);
    g_signal_handlers_disconnect_by_data(old_wpe, engine);
    engine->wpe_view = new_wpe;
    g_signal_connect(new_wpe, "closed", G_CALLBACK(on_wpe_closed), engine);
    WPEDisplay *display = wpe_view_get_display(new_wpe);
    if (display != engine->display) {
        if (engine->display)
            g_signal_handlers_disconnect_by_data(engine->display, engine);
        engine->display = display;
        if (display)
            g_signal_connect(display, "disconnected",
                             G_CALLBACK(on_display_disconnected), engine);
    }
    if (!g_object_get_data(G_OBJECT(next), "nura-engine-signals")) {
        nura_install_lite_player(next);
        nura_install_media_sniff(next);
        g_signal_connect(next, "web-process-terminated",
                         G_CALLBACK(on_web_process_terminated), engine);
        g_signal_connect(next, "load-failed", G_CALLBACK(on_load_failed), engine);
        g_signal_connect(next, "load-changed", G_CALLBACK(on_load_changed), engine);
        g_object_set_data(G_OBJECT(next), "nura-engine-signals", GINT_TO_POINTER(1));
    }
    g_object_unref(toplevel);
    return TRUE;
}

static void
on_wpe_closed(WPEView *view, gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    if (view != engine->wpe_view)
        return; /* Hidden tabs cannot poison the active tab status. */
    /* A closed view before the headless CI deadline is not a successful
     * stability test, even if a load-finished event arrived earlier. */
    request_stop(engine, (engine->require_load_completion ||
                          !nurabrowser_nav_initial_load_succeeded(&engine->context))
                         ? EXIT_FAILURE : EXIT_SUCCESS);
}

static void
on_web_process_terminated(WebKitWebView *view,
                          WebKitWebProcessTerminationReason reason,
                          gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    nurabrowser_nav_view_terminated(&engine->context, view);
    if (view != engine->context.view)
        return;
    const char *detail = "unexpected termination";
    switch (reason) {
    case WEBKIT_WEB_PROCESS_CRASHED:
        detail = "WebProcess crashed";
        break;
    case WEBKIT_WEB_PROCESS_EXCEEDED_MEMORY_LIMIT:
        detail = "WebProcess exceeded memory limit";
        break;
    case WEBKIT_WEB_PROCESS_TERMINATED_BY_API:
        detail = "WebProcess terminated by API";
        break;
    default:
        break;
    }
    g_warning("NuraBrowser: %s; shutting down without automatic restart", detail);
    request_stop(user_data, EXIT_FAILURE);
}

static gboolean
on_load_failed(WebKitWebView *view, WebKitLoadEvent stage,
               const char *uri, GError *error, gpointer user_data)
{
    (void)uri; /* Never log navigation URLs, which may contain secrets. */
    NuraBrowserEngine *engine = user_data;
    if (view != engine->context.view)
        return FALSE;
    /* Avoid error->message: some transport errors embed the full URI. */
    g_warning("NuraBrowser: navigation load failed at stage %d (domain=%s, code=%d)",
              (int)stage, error ? g_quark_to_string(error->domain) : "unknown",
              error ? error->code : -1);
    /* FALSE allows WebKit's own error-page handler. A failed navigation
     * must not trigger a busy reload or terminate the control endpoint. */
    return FALSE;
}

static void
on_load_changed(WebKitWebView *view, WebKitLoadEvent stage, gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    if (view != engine->context.view)
        return;
    if (stage == WEBKIT_LOAD_STARTED)
        g_message("NuraBrowser: WebKit load-started");
}

static void
on_display_disconnected(WPEDisplay *display, GError *error, gpointer user_data)
{
    (void)display;
    g_warning("NuraBrowser: WPE display disconnected: %s",
              error ? error->message : "no detail");
    request_stop(user_data, EXIT_FAILURE);
}

static gboolean
on_sigint(gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    engine->sigint_source = 0;
    request_stop(engine, (engine->require_load_completion ||
                          !nurabrowser_nav_initial_load_succeeded(&engine->context))
                         ? EXIT_FAILURE : EXIT_SUCCESS);
    return G_SOURCE_REMOVE;
}

static gboolean
on_sigterm(gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    engine->sigterm_source = 0;
    request_stop(engine, (engine->require_load_completion ||
                          !nurabrowser_nav_initial_load_succeeded(&engine->context))
                         ? EXIT_FAILURE : EXIT_SUCCESS);
    return G_SOURCE_REMOVE;
}

static gboolean
on_ci_timeout(gpointer user_data)
{
    NuraBrowserEngine *engine = user_data;
    engine->timer_source = 0;
    if (!nurabrowser_nav_active_load_succeeded(&engine->context)) {
        g_warning("NuraBrowser: headless CI deadline failed (active navigation not successful)");
        request_stop(engine, EXIT_FAILURE);
    } else {
        g_message("NuraBrowser: headless CI PASS (load-finished, no load failure, deadline reached)");
        request_stop(engine, EXIT_SUCCESS);
    }
    return G_SOURCE_REMOVE;
}

/* The directory is persistent (not runtime/socket storage) and must not be
 * a symlink or accessible by other users. The navigation lane may store its
 * session metadata in context.state_dir. */
static gboolean
create_private_state_dir(NuraBrowserContext *ctx, GError **error)
{
    const char *state_base = g_get_user_state_dir();
    if (!state_base || !g_path_is_absolute(state_base)) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_INVALID_ARGUMENT,
                            "XDG state directory must be an absolute path");
        return FALSE;
    }
    ctx->state_dir = g_build_filename(state_base, "nura-browser", NULL);
    if (g_mkdir_with_parents(ctx->state_dir, 0700) != 0) {
        int saved_errno = errno;
        g_set_error(error, G_IO_ERROR, g_io_error_from_errno(saved_errno),
                    "Cannot create private browser state directory: %s",
                    g_strerror(saved_errno));
        return FALSE;
    }

    struct stat st;
    if (g_lstat(ctx->state_dir, &st) != 0 ||
        !S_ISDIR(st.st_mode) ||
        st.st_uid != geteuid() ||
        (st.st_mode & 0777) != 0700) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_PERMISSION_DENIED,
                            "Browser state directory must be owned by this user, real, and mode 0700");
        return FALSE;
    }
    return TRUE;
}

/* XDG_RUNTIME_DIR is pre-provisioned by the session manager. Never invent
 * /tmp fallbacks or mkdir arbitrary runtime paths. Control owns the socket. */
static char *
control_socket_path(GError **error)
{
    const char *dir = g_getenv("XDG_RUNTIME_DIR");
    if (!dir || !g_path_is_absolute(dir)) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_INVALID_ARGUMENT,
                            "XDG_RUNTIME_DIR is required for control; use --no-control in standalone CI");
        return NULL;
    }

    g_autofree char *canonical = g_canonicalize_filename(dir, NULL);
    struct stat st;
    if (g_strcmp0(canonical, dir) != 0 ||
        g_lstat(dir, &st) != 0 || !S_ISDIR(st.st_mode) ||
        st.st_uid != geteuid() || (st.st_mode & 0077) != 0) {
        g_set_error_literal(error, G_IO_ERROR, G_IO_ERROR_PERMISSION_DENIED,
                            "XDG_RUNTIME_DIR must be a canonical, private directory owned by this user");
        return NULL;
    }
    return g_build_filename(dir, "nura-browser.sock", NULL);
}

static void
cleanup_engine(NuraBrowserEngine *engine)
{
    if (engine->media_probe_source)
        g_source_remove(engine->media_probe_source);
    if (engine->media_probe_cancel)
        g_cancellable_cancel(engine->media_probe_cancel);
    if (engine->timer_source)
        g_source_remove(engine->timer_source);
    if (engine->sigterm_source)
        g_source_remove(engine->sigterm_source);
    if (engine->sigint_source)
        g_source_remove(engine->sigint_source);

    if (engine->control_started)
        nurabrowser_control_stop(&engine->context);
    /* Disconnect platform notifications before releasing navigation's views.
     * WebKit owns the platform objects; the engine only borrows them. */
    if (engine->wpe_view)
        g_signal_handlers_disconnect_by_data(engine->wpe_view, engine);
    if (engine->display)
        g_signal_handlers_disconnect_by_data(engine->display, engine);
    engine->wpe_view = NULL;
    engine->display = NULL;
    if (engine->nav_attached)
        nurabrowser_nav_shutdown(&engine->context);

    if (engine->context.view) {
        g_signal_handlers_disconnect_by_data(engine->context.view, engine);
        g_clear_object(&engine->context.view);
    }
    g_clear_object(&engine->media_probe_cancel);
    if (engine->context.loop)
        g_main_loop_unref(engine->context.loop);
    g_clear_pointer(&engine->context.state_dir, g_free);
}

int
nurabrowser_engine_run(const NuraBrowserOptions *options)
{
    g_return_val_if_fail(options && options->url && options->platform,
                         EXIT_FAILURE);

    NuraBrowserEngine engine = { 0 };
    engine.result = EXIT_FAILURE;
    engine.require_load_completion = options->exit_after_ms != 0;
    g_autoptr(GError) error = NULL;
    g_autofree char *socket_path = NULL;

    /* The modern WPE (2022 GLib) API intentionally has no sandbox-disable
     * setter. Do not accept the WebKit emergency bypass environment flag. */
    if (g_getenv("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS")) {
        g_printerr("nura-browser: refusing to run with WebKit sandbox disabled\n");
        return EXIT_FAILURE;
    }
    const char *sandbox_toggle = g_getenv("WEBKIT_USE_SANDBOX");
    if (sandbox_toggle && g_strcmp0(sandbox_toggle, "1") != 0) {
        g_printerr("nura-browser: WEBKIT_USE_SANDBOX must remain enabled\n");
        return EXIT_FAILURE;
    }
    /* The native core can be started without the private-root shell wrapper.
     * Reject absent helpers here too, before WebKit creates any subprocess. */
    g_autofree char *bwrap = g_find_program_in_path("bwrap");
    g_autofree char *dbus_proxy = g_find_program_in_path("xdg-dbus-proxy");
    if (!bwrap || !dbus_proxy) {
        g_printerr("nura-browser: sandbox helpers unavailable (bwrap and xdg-dbus-proxy required)\n");
        return EXIT_FAILURE;
    }
    if (getuid() != geteuid()) {
        g_printerr("nura-browser: setuid execution is unsupported\n");
        return EXIT_FAILURE;
    }
    if (!g_setenv("WPE_PLATFORM", options->platform, TRUE)) {
        g_printerr("nura-browser: cannot select WPE_PLATFORM\n");
        return EXIT_FAILURE;
    }

    if (!create_private_state_dir(&engine.context, &error)) {
        g_printerr("nura-browser: %s\n", error->message);
        goto done;
    }
    if (!options->no_control) {
        socket_path = control_socket_path(&error);
        if (!socket_path) {
            g_printerr("nura-browser: %s\n", error->message);
            goto done;
        }
    }

    g_message("NuraBrowser: startup phase=view-construction");
    engine.context.loop = g_main_loop_new(NULL, FALSE);
    engine.sigint_source = g_unix_signal_add(SIGINT, on_sigint, &engine);
    engine.sigterm_source = g_unix_signal_add(SIGTERM, on_sigterm, &engine);
    if (options->exit_after_ms)
        engine.timer_source = g_timeout_add(options->exit_after_ms,
                                            on_ci_timeout, &engine);
    engine.context.view = WEBKIT_WEB_VIEW(g_object_new(WEBKIT_TYPE_WEB_VIEW,
                                                       NULL));
    if (!engine.context.view) {
        g_printerr("nura-browser: WebKitWebView construction failed\n");
        goto done;
    }

    if (engine.stopping)
        goto done;
    if (!configure_webcodecs_compatibility(engine.context.view, &error)) {
        g_printerr("nura-browser: media compatibility: %s\n", error->message);
        goto done;
    }

    nura_install_lite_player(engine.context.view);
    nura_install_media_sniff(engine.context.view);
    engine.wpe_view = webkit_web_view_get_wpe_view(engine.context.view);
    if (!engine.wpe_view) {
        g_printerr("nura-browser: WPEPlatform view unavailable (verify WPE 2.54+ build)\n");
        goto done;
    }

    /* WPEView and WPEDisplay are borrowed references: the view keeps them
     * alive until webkit_web_view's final unref below. */
    g_signal_connect(engine.wpe_view, "closed",
                     G_CALLBACK(on_wpe_closed), &engine);
    engine.display = wpe_view_get_display(engine.wpe_view);
    if (engine.display)
        g_signal_connect(engine.display, "disconnected",
                         G_CALLBACK(on_display_disconnected), &engine);
    g_signal_connect(engine.context.view, "web-process-terminated",
                     G_CALLBACK(on_web_process_terminated), &engine);
    g_signal_connect(engine.context.view, "load-failed",
                     G_CALLBACK(on_load_failed), &engine);
    g_signal_connect(engine.context.view, "load-changed",
                     G_CALLBACK(on_load_changed), &engine);
    g_object_set_data(G_OBJECT(engine.context.view),
                      "nura-engine-signals", GINT_TO_POINTER(1));

    g_message("NuraBrowser: startup phase=navigation");
    nurabrowser_nav_attach_initial(&engine.context,
        options->url_explicit || options->no_control ? options->url : NULL);
    engine.nav_attached = TRUE;
    nurabrowser_nav_set_activate_view(&engine.context, activate_webkit_tab, &engine);
    if (engine.stopping)
        goto done;

    if (!options->no_control) {
        g_message("NuraBrowser: startup phase=control-start");
        if (!nurabrowser_control_start(&engine.context, socket_path, &error)) {
            g_printerr("nura-browser: control startup failed: %s\n",
                       error ? error->message : "unknown error");
            goto done;
        }
        engine.control_started = TRUE;
        g_message("NuraBrowser: startup phase=ipc-listening");
    }

    /* Explicitly opt-in, independent from WebCodecs and composition. */
    if (g_strcmp0(g_getenv("NURABROWSER_HLS_PROBE_C2"), "1") == 0) {
        engine.media_probe_cancel = g_cancellable_new();
        engine.media_probe_source = g_timeout_add_seconds(1, poll_media_probe, &engine);
    }

    g_message("NuraBrowser: starting WPEPlatform '%s' (control %s)",
              options->platform, options->no_control ? "off" : "on");
    g_message("NuraBrowser: startup phase=main-loop");
    if (!engine.stopping)
        g_main_loop_run(engine.context.loop);
    if (!engine.stopping)
        g_warning("NuraBrowser: GLib loop exited without a verified stop event");

done:
    cleanup_engine(&engine);
    return engine.result;
}
