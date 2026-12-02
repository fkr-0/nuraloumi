/* Actual GStreamer queries, not a WebKit or DOM acceptance test. */
#include <gst/gst.h>
#include <stdio.h>
#include <stdlib.h>

typedef struct {
    gint pending;
    gint queries;
    gint valid_live;
    gint finite;
    gint unavailable;
} Probe;

static void query(GstElement *pipeline, gpointer data)
{
    Probe *p = data;
    gint64 duration = -1, start = -1, stop = -1;
    GstFormat df = GST_FORMAT_UNDEFINED, sf = GST_FORMAT_UNDEFINED;
    gboolean seekable = FALSE;
    GstQuery *d = gst_query_new_duration(GST_FORMAT_TIME);
    GstQuery *s = gst_query_new_seeking(GST_FORMAT_TIME);
    gint64 before = g_get_monotonic_time();
    gboolean dok = gst_element_query(pipeline, d);
    if (dok)
        gst_query_parse_duration(d, &df, &duration);
    gboolean sok = gst_element_query(pipeline, s);
    if (sok)
        gst_query_parse_seeking(s, &sf, &seekable, &start, &stop);

    const char *kind = "unavailable";
    if (dok && df == GST_FORMAT_TIME && duration >= 0) {
        kind = "finite";
        g_atomic_int_inc(&p->finite);
    } else if ((!dok || (df == GST_FORMAT_TIME && duration == -1))
        && sok && sf == GST_FORMAT_TIME && seekable && start >= 0 && stop > start) {
        kind = "live-window";
        g_atomic_int_inc(&p->valid_live);
    } else
        g_atomic_int_inc(&p->unavailable);

    g_print("query=%d duration_ok=%d duration_format=%s duration_ns=%" G_GINT64_FORMAT
        " seeking_ok=%d seeking_format=%s seekable=%d start_ns=%" G_GINT64_FORMAT
        " stop_ns=%" G_GINT64_FORMAT " classification=%s elapsed_us=%" G_GINT64_FORMAT "\n",
        g_atomic_int_add(&p->queries, 1) + 1, dok, gst_format_get_name(df), duration,
        sok, gst_format_get_name(sf), seekable, start, stop, kind,
        g_get_monotonic_time() - before);
    gst_query_unref(d);
    gst_query_unref(s);
    g_atomic_int_set(&p->pending, 0);
}

int main(int argc, char **argv)
{
    gst_init(&argc, &argv);
    if (argc != 3)
        return 2;
    Probe p = {0};
    GstElement *pipeline;
    if (g_str_equal(argv[1], "nonseekable")) {
        pipeline = gst_parse_launch("audiotestsrc is-live=true ! fakesink sync=true", NULL);
    } else {
        pipeline = gst_element_factory_make("playbin", NULL);
        GstElement *audio = gst_element_factory_make("fakesink", NULL);
        GstElement *video = gst_element_factory_make("fakesink", NULL);
        if (!pipeline || !audio || !video)
            return 3;
        g_object_set(audio, "sync", TRUE, NULL);
        g_object_set(video, "sync", TRUE, NULL);
        g_object_set(pipeline, "uri", argv[1], "audio-sink", audio, "video-sink", video, NULL);
        /* playbin takes ownership of the initially floating sink references. */
    }
    if (!pipeline)
        return 3;
    GstBus *bus = gst_element_get_bus(pipeline);
    GstStateChangeReturn state = gst_element_set_state(pipeline, GST_STATE_PLAYING);
    g_print("initial_state_return=%d\n", state);
    if (state == GST_STATE_CHANGE_FAILURE)
        return 4;
    gint64 begin = g_get_monotonic_time(), last = begin - G_USEC_PER_SEC;
    gint64 last_loop = begin, max_loop_gap = 0;
    gboolean playing = FALSE, eos = FALSE, error = FALSE;
    while (g_get_monotonic_time() - begin < (gint64)atoi(argv[2]) * G_USEC_PER_SEC) {
        GstMessage *msg = gst_bus_timed_pop(bus, 100 * GST_MSECOND);
        if (msg) {
            switch (GST_MESSAGE_TYPE(msg)) {
            case GST_MESSAGE_ERROR: {
                GError *e = NULL;
                gchar *debug = NULL;
                gst_message_parse_error(msg, &e, &debug);
                g_printerr("ERROR %s (%s)\n", e->message, debug ? debug : "");
                g_clear_error(&e);
                g_free(debug);
                error = TRUE;
                break;
            }
            case GST_MESSAGE_STATE_CHANGED:
                if (GST_MESSAGE_SRC(msg) == GST_OBJECT(pipeline)) {
                    GstState old, current, pending;
                    gst_message_parse_state_changed(msg, &old, &current, &pending);
                    g_print("state=%s -> %s pending=%s\n", gst_element_state_get_name(old),
                        gst_element_state_get_name(current), gst_element_state_get_name(pending));
                    playing = current >= GST_STATE_PAUSED;
                }
                break;
            case GST_MESSAGE_DURATION_CHANGED:
                g_print("bus=DURATION_CHANGED\n");
                break;
            case GST_MESSAGE_EOS:
                g_print("bus=EOS\n");
                eos = TRUE;
                break;
            default:
                break;
            }
            gst_message_unref(msg);
        }
        gint64 now = g_get_monotonic_time();
        max_loop_gap = MAX(max_loop_gap, now - last_loop);
        last_loop = now;
        if (error || eos)
            break;
        if (playing && now - last >= G_USEC_PER_SEC && g_atomic_int_compare_and_exchange(&p.pending, 0, 1)) {
            last = now;
            gst_element_call_async(pipeline, query, &p, NULL);
        }
    }
    /* Stop polling; keep Probe storage alive until the single async call drains.
       Outer subprocess deadline handles a genuinely hung plugin or state change. */
    gst_element_set_state(pipeline, GST_STATE_NULL);
    for (int i = 0; i < 200 && g_atomic_int_get(&p.pending); ++i)
        g_usleep(10000);
    if (g_atomic_int_get(&p.pending)) {
        g_printerr("async query did not drain; aborting subprocess\n");
        _Exit(5);
    }
    g_print("summary queries=%d finite=%d live=%d unavailable=%d eos=%d error=%d max_main_loop_gap_us=%" G_GINT64_FORMAT "\n",
        p.queries, p.finite, p.valid_live, p.unavailable, eos, error, max_loop_gap);
    gst_object_unref(bus);
    gst_object_unref(pipeline);
    return error || !p.queries ? 1 : 0;
}
