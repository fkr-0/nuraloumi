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

typedef struct {
    const char *name;
    gint seqnum;
    gint reported;
} SegmentObservation;

static GstPadProbeReturn observe_segment(GstPad *pad, GstPadProbeInfo *info, gpointer user_data)
{
    (void)pad;
    SegmentObservation *observation = user_data;
    if (GST_PAD_PROBE_INFO_TYPE(info) & GST_PAD_PROBE_TYPE_BUFFER) {
        gint seq = g_atomic_int_get(&observation->seqnum);
        if (seq && g_atomic_int_compare_and_exchange(&observation->reported, 0, 1))
            g_print("sink=%s BUFFER seqnum=%u\n", observation->name, (guint32)seq);
    } else {
        GstEvent *event = GST_PAD_PROBE_INFO_EVENT(info);
        if (GST_EVENT_TYPE(event) == GST_EVENT_SEGMENT) {
            guint32 seq = gst_event_get_seqnum(event);
            g_atomic_int_set(&observation->seqnum, (gint)seq);
            g_atomic_int_set(&observation->reported, 0);
            g_print("sink=%s SEGMENT seqnum=%u\n", observation->name, seq);
        } else if (GST_EVENT_TYPE(event) == GST_EVENT_FLUSH_START || GST_EVENT_TYPE(event) == GST_EVENT_FLUSH_STOP)
            g_atomic_int_set(&observation->seqnum, 0);
    }
    return GST_PAD_PROBE_OK;
}

int main(int argc, char **argv)
{
    gst_init(&argc, &argv);
    if (argc != 3)
        return 2;
    Probe p = {0};
    SegmentObservation audio_observation = { "audio", 0, 0 }, video_observation = { "video", 0, 0 };
    GstElement *pipeline;
    if (g_str_equal(argv[1], "nonseekable")) {
        pipeline = gst_parse_launch("audiotestsrc is-live=true ! fakesink sync=true", NULL);
    } else {
        pipeline = gst_element_factory_make("playbin", NULL);
        GstElement *audio = gst_element_factory_make("fakesink", NULL);
        GstElement *video = gst_element_factory_make("fakesink", NULL);
        if (!pipeline || !audio || !video)
            return 3;
        if (g_getenv("NURA_PROBE_SEEK_CORRELATION")) {
            GstPad *pad = gst_element_get_static_pad(audio, "sink");
            gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM | GST_PAD_PROBE_TYPE_EVENT_FLUSH | GST_PAD_PROBE_TYPE_BUFFER, observe_segment, &audio_observation, NULL);
            gst_object_unref(pad);
            pad = gst_element_get_static_pad(video, "sink");
            gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM | GST_PAD_PROBE_TYPE_EVENT_FLUSH | GST_PAD_PROBE_TYPE_BUFFER, observe_segment, &video_observation, NULL);
            gst_object_unref(pad);
        }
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
    gboolean correlate = g_getenv("NURA_PROBE_SEEK_CORRELATION") != NULL && !g_str_equal(argv[1], "nonseekable");
    guint32 seek_seqnum = GST_SEQNUM_INVALID;
    int async_after_seek = 0, matched_async = 0;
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
            case GST_MESSAGE_ASYNC_DONE:
                if (GST_MESSAGE_SRC(msg) == GST_OBJECT(pipeline)) {
                    guint32 seq = gst_message_get_seqnum(msg);
                    g_print("bus=ASYNC_DONE seqnum=%u expected=%u\n", seq, seek_seqnum);
                    if (seek_seqnum != GST_SEQNUM_INVALID) {
                        ++async_after_seek;
                        matched_async += seq == seek_seqnum;
                    }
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
        if (correlate && playing && seek_seqnum == GST_SEQNUM_INVALID && now - begin >= 2 * G_USEC_PER_SEC) {
            GstQuery *q = gst_query_new_seeking(GST_FORMAT_TIME);
            if (gst_element_query(pipeline, q)) {
                GstFormat f;
                gboolean seekable;
                gint64 start, stop;
                gst_query_parse_seeking(q, &f, &seekable, &start, &stop);
                if (f == GST_FORMAT_TIME && seekable && start >= 0 && stop > start) {
                    GstEvent *event = gst_event_new_seek(1., GST_FORMAT_TIME, GST_SEEK_FLAG_FLUSH | GST_SEEK_FLAG_ACCURATE,
                        GST_SEEK_TYPE_SET, start + (stop-start)/2, GST_SEEK_TYPE_NONE, GST_CLOCK_TIME_NONE);
                    seek_seqnum = gst_event_get_seqnum(event);
                    gboolean accepted = gst_element_send_event(pipeline, event);
                    g_print("seek seqnum=%u accepted=%d\n", seek_seqnum, accepted);
                }
            }
            gst_query_unref(q);
        }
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
    if (correlate)
        g_print("seek-correlation summary seqnum=%u async_after=%d matched=%d\n", seek_seqnum, async_after_seek, matched_async);
    gst_object_unref(bus);
    gst_object_unref(pipeline);
    return error || !p.queries ? 1 : 0;
}
