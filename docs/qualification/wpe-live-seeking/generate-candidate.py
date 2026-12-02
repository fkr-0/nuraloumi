#!/usr/bin/env python3
"""Generate candidate 0002 from the two exact release media sources, inside Docker.

The output is a review candidate, not an enabled or native-qualified WebKit.
Every replacement is uniquely anchored; no fuzzy patching.
"""
import difflib
from pathlib import Path
import sys

source = Path(sys.argv[1])
prefix = "Source/WebCore/platform/graphics/gstreamer/"
hname = "MediaPlayerPrivateGStreamer.h"
cname = "MediaPlayerPrivateGStreamer.cpp"
old = {name: (source / name).read_text() for name in (hname, cname)}
h, cpp = old[hname], old[cname]

def edit(text, before, after):
    assert text.count(before) == 1, (before, text.count(before))
    return text.replace(before, after)

h = edit(h, "#include <wtf/LoggerHelper.h>\n", "#include <atomic>\n#include <memory>\n#include <wtf/LoggerHelper.h>\n#include <wtf/MonotonicTime.h>\n")
h = edit(h, "MediaTime minTimeSeekable() const final { return MediaTime::zeroTime(); }", "MediaTime minTimeSeekable() const final;")
h = edit(h, "    mutable std::optional<bool> m_isLiveStream;\n", """    mutable std::optional<bool> m_isLiveStream;

    // Main-thread state. Only the shared fence atomics are touched by streaming threads.
    struct LiveSeekableQueryResult {
        enum class Kind { Unavailable, Finite, LiveWindow };
        Kind kind { Kind::Unavailable };
        MediaTime duration { MediaTime::invalidTime() };
        std::optional<PlatformTimeRanges::Range> range;
    };
    struct LiveSeekableQueryState {
        struct Request {
            uint64_t generation;
            uint64_t serial;
            uint64_t uriRevision;
            uint64_t mediaRevision;
            MonotonicTime started;
        };
        uint64_t generation { 0 };
        uint64_t nextSerial { 0 };
        uint64_t uriRevision { 0 };
        uint64_t mediaRevision { 0 };
        std::optional<Request> pending;
        std::optional<MonotonicTime> lastStart;
        std::optional<MonotonicTime> resultStart;
        LiveSeekableQueryResult result;
        bool sawLive { false };
        bool knownFinite { false };

        void invalidate(bool newLoad)
        {
            ++generation;
            pending.reset();
            result = { };
            resultStart.reset();
            if (newLoad) {
                knownFinite = false;
                sawLive = false;
                lastStart.reset();
            }
        }

        bool canStart(MonotonicTime now) const
        {
            return (!pending || now - pending->started >= 2_s)
                && (!lastStart || now - *lastStart >= 1_s);
        }

        Request begin(MonotonicTime now)
        {
            lastStart = now;
            pending = Request { generation, ++nextSerial, uriRevision, mediaRevision, now };
            return *pending;
        }

        bool accepts(const Request& request, MonotonicTime now, uint64_t currentURI, uint64_t currentMedia) const
        {
            return pending && request.generation == generation && request.serial == pending->serial
                && request.uriRevision == uriRevision && request.uriRevision == currentURI
                && request.mediaRevision == mediaRevision && request.mediaRevision == currentMedia
                && now - request.started < 2_s;
        }

        void publish(const Request& request, LiveSeekableQueryResult answer)
        {
            pending.reset();
            resultStart = request.started;
            result = answer;
            if (answer.kind == LiveSeekableQueryResult::Kind::LiveWindow) {
                sawLive = true;
                knownFinite = false;
            } else if (answer.kind == LiveSeekableQueryResult::Kind::Finite)
                knownFinite = true;
        }

        LiveSeekableQueryResult fresh(MonotonicTime now) const
        {
            if (!resultStart || now - *resultStart >= 2_s)
                return { };
            return result;
        }
    };
    struct LiveSeekableFence {
        std::atomic<uint64_t> uriRevision { 0 };
        std::atomic<uint64_t> mediaRevision { 0 };
        std::atomic<unsigned> outstanding { 0 };
    };
    mutable LiveSeekableQueryState m_liveSeekableState;
    std::shared_ptr<LiveSeekableFence> m_liveSeekableFence;
    gulong m_liveSeekableURIHandler { 0 };
    gulong m_liveSeekableBusHandler { 0 };
    bool m_liveSeekableQueryAllowed { false };
""")
h = edit(h, "    void recalculateDurationIfNeeded() const; // It's called from other const methods.\n", """    void recalculateDurationIfNeeded() const; // It's called from other const methods.
    bool liveSeekableMode() const;
    bool liveSeekableQueryEligible() const;
    void synchronizeLiveSeekableFence() const;
    void invalidateLiveSeekableRange(bool newLoad) const;
    LiveSeekableQueryResult liveSeekableResult() const;
    std::optional<PlatformTimeRanges::Range> liveSeekableRange() const;
    void scheduleLiveSeekableRangeQuery() const;
    void didQueryLiveSeekableRange(LiveSeekableQueryState::Request, LiveSeekableQueryResult);
    static LiveSeekableQueryResult queryLiveSeekableRange(GstElement*);
""")
# Exact main-thread lifecycle boundaries.
cpp = edit(cpp, '    m_isPlayerShuttingDown.store(true);\n', """    m_isPlayerShuttingDown.store(true);
    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
""")
cpp = edit(cpp, """        gst_bus_disable_sync_message_emission(bus.get());""", """        if (m_liveSeekableURIHandler)
            g_signal_handler_disconnect(m_pipeline.get(), std::exchange(m_liveSeekableURIHandler, 0));
        if (m_liveSeekableBusHandler)
            g_signal_handler_disconnect(bus.get(), std::exchange(m_liveSeekableBusHandler, 0));
        gst_bus_disable_sync_message_emission(bus.get());""")
cpp = edit(cpp, 'void MediaPlayerPrivateGStreamer::load(const String& urlString)\n{\n', """void MediaPlayerPrivateGStreamer::load(const String& urlString)
{
    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
""")
cpp = edit(cpp, 'void MediaPlayerPrivateGStreamer::cancelLoad()\n{\n', """void MediaPlayerPrivateGStreamer::cancelLoad()
{
    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
""")
cpp = edit(cpp, '    change = gst_element_set_state(m_pipeline.get(), newState);\n', """    if (newState < GST_STATE_PAUSED) {
        m_liveSeekableQueryAllowed = false;
        invalidateLiveSeekableRange(true);
    }
    change = gst_element_set_state(m_pipeline.get(), newState);
    if (newState >= GST_STATE_PAUSED && change != GST_STATE_CHANGE_FAILURE)
        m_liveSeekableQueryAllowed = true;
""")
cpp = edit(cpp, 'void MediaPlayerPrivateGStreamer::setPlaybinURL(const URL& url)\n{\n', """void MediaPlayerPrivateGStreamer::setPlaybinURL(const URL& url)
{
    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
""")
cpp = edit(cpp, '    m_didErrorOccur = true;\n    if (forceNotifications', """    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
    m_didErrorOccur = true;
    if (forceNotifications""")
cpp = edit(cpp, '        if (issueError) {\n            m_didErrorOccur = true;', """        if (issueError) {
            m_liveSeekableQueryAllowed = false;
            invalidateLiveSeekableRange(true);
            m_didErrorOccur = true;""")
cpp = edit(cpp, '        if (playbinURL == newURL) {\n', """        if (playbinURL == newURL) {
            invalidateLiveSeekableRange(true);
""")
cpp = edit(cpp, '    m_isEndReached = true;\n    recalculateDurationIfNeeded();', """    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
    m_isEndReached = true;
    recalculateDurationIfNeeded();""")
cpp = edit(cpp, '        gst_element_set_state(m_pipeline.get(), targetState);\n', """        if (targetState < GST_STATE_PAUSED) {
            m_liveSeekableQueryAllowed = false;
            invalidateLiveSeekableRange(true);
        }
        gst_element_set_state(m_pipeline.get(), targetState);
""")
cpp = edit(cpp, '        GST_DEBUG_OBJECT(pipeline(), "Changed state from %s to %s", gst_state_get_name(currentState), gst_state_get_name(newState));\n', """        if (newState < GST_STATE_PAUSED)
            invalidateLiveSeekableRange(true);
        GST_DEBUG_OBJECT(pipeline(), "Changed state from %s to %s", gst_state_get_name(currentState), gst_state_get_name(newState));
""")
# No extra potentially blocking duration query on the main thread.
cpp = edit(cpp, 'void MediaPlayerPrivateGStreamer::durationChanged()\n{\n', """void MediaPlayerPrivateGStreamer::durationChanged()
{
    if (liveSeekableMode()) {
        synchronizeLiveSeekableFence();
        invalidateLiveSeekableRange(false);
        if (m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite) {
            // A manifest refresh may be a live-to-finite transition. Let the
            // typed off-main answer decide; never re-query in its callback.
            m_cachedDuration = MediaTime::invalidTime();
            scheduleLiveSeekableRangeQuery();
            return;
        }
    }
""")
cpp = edit(cpp, '    GST_TRACE_OBJECT(pipeline(), "Cached duration: %s", m_cachedDuration.toString().utf8().data());\n', """    if (liveSeekableMode()) {
        synchronizeLiveSeekableFence();
        if (m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite && !m_isEndReached) {
            scheduleLiveSeekableRangeQuery();
            return MediaTime::positiveInfiniteTime();
        }
    }

    GST_TRACE_OBJECT(pipeline(), "Cached duration: %s", m_cachedDuration.toString().utf8().data());
""")
cpp = edit(cpp, '    bool isLiveStream = m_isLiveStream.value_or(false);\n    GST_TRACE_OBJECT(pipeline(), "isLiveStream:', """    if (liveSeekableMode()) {
        if (m_isEndReached && m_isLiveStream.value_or(false)) {
            return m_cachedDuration.isValid() && m_cachedDuration.isFinite() && m_cachedDuration >= MediaTime::zeroTime() ? m_cachedDuration : MediaTime::zeroTime();
        }
        auto result = liveSeekableResult();
        if (result.kind == LiveSeekableQueryResult::Kind::LiveWindow)
            return result.range->end;
        if (result.kind == LiveSeekableQueryResult::Kind::Finite)
            return result.duration;
        // Never substitute an infinite or synthesized duration for an
        // unavailable/expired DVR interval.
        if (m_liveSeekableState.sawLive || m_isLiveStream.value_or(false)) {
            if (m_liveSeekableState.knownFinite && m_cachedDuration.isValid() && m_cachedDuration.isFinite())
                return m_cachedDuration;
            return MediaTime::zeroTime();
        }
        // No new synchronous duration query. Use the existing finite duration
        // cache or wait for the typed asynchronous result.
        if (!m_cachedDuration.isValid() || !m_cachedDuration.isFinite() || m_cachedDuration < MediaTime::zeroTime())
            return MediaTime::zeroTime();
    }

    bool isLiveStream = m_isLiveStream.value_or(false);
    GST_TRACE_OBJECT(pipeline(), "isLiveStream:""")
cpp = edit(cpp, '    MediaTime now = currentTime();\n    MediaTime currentDuration = duration();', """    if (liveSeekableMode()) {
        synchronizeLiveSeekableFence();
        if (m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite && !m_isEndReached) {
            scheduleLiveSeekableRangeQuery();
            return;
        }
    }

    MediaTime now = currentTime();
    MediaTime currentDuration = duration();""")
# Seek path: validate and clamp before promise creation and at actual dispatch.
cpp = edit(cpp, '    // Avoid useless seeking.\n    if (inTarget.time == currentTime()) {', """    auto liveRange = liveSeekableRange();
    bool liveMode = liveSeekableMode();
    if (liveMode && (liveRange || m_liveSeekableState.sawLive || m_isLiveStream.value_or(false))
        && (!inTarget.time.isValid() || !inTarget.time.isFinite() || inTarget.time < MediaTime::zeroTime()))
        return MediaTimePromise::createAndReject(PlatformMediaError::InvalidState);

    // Avoid useless seeking.
    if (inTarget.time == currentTime() && (!liveRange || (inTarget.time >= liveRange->start && inTarget.time <= liveRange->end))) {""")
cpp = edit(cpp, '    if (m_isLiveStream.value_or(false)) {\n        // A live stream can', """    if ((m_isLiveStream.value_or(false) || (liveMode && m_liveSeekableState.sawLive))
        && !liveRange && !(liveMode && m_liveSeekableState.knownFinite)) {
        // A live stream can""")
cpp = edit(cpp, '    target.time = std::min(inTarget.time, maxTimeSeekable());', """    target.time = liveRange ? std::clamp(inTarget.time, liveRange->start, liveRange->end)
                            : std::min(inTarget.time, maxTimeSeekable());""")
cpp = edit(cpp, '    if (!rate)\n        rate = 1.0;\n', """    if (liveSeekableMode()) {
        auto liveRange = liveSeekableRange();
        if (liveRange) {
            if (!target.time.isValid() || !target.time.isFinite() || target.time < MediaTime::zeroTime())
                return false;
            auto boundedTarget = std::clamp(target.time, liveRange->start, liveRange->end);
            if (rate < 0) {
                if (boundedTarget <= liveRange->start)
                    return false;
                startTime = liveRange->start;
                endTime = boundedTarget;
            } else
                startTime = boundedTarget;
            if (m_isSeeking)
                m_seekTarget.time = boundedTarget;
        } else if (m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite && !m_isEndReached)
            return false;
    }

    if (!rate)
        rate = 1.0;
""")
cpp = edit(cpp, '                GST_DEBUG_OBJECT(pipeline(), "[Seek] seeking to %s failed", toString(m_seekTarget.time).utf8().data());\n', """                GST_DEBUG_OBJECT(pipeline(), "[Seek] seeking to %s failed", toString(m_seekTarget.time).utf8().data());
                if (liveSeekableMode() && m_liveSeekableState.sawLive) {
                    if (auto seekPromise = std::exchange(m_seekPromise, std::nullopt))
                        seekPromise->reject(PlatformMediaError::InvalidState);
                }
""")
# Install shared non-owning signal fences before any URI assignment.
cpp = edit(cpp, '    gst_bus_enable_sync_message_emission(bus.get());\n', """    gst_bus_enable_sync_message_emission(bus.get());
    if (CStringView::unsafeFromUTF8(g_getenv("WEBKIT_GST_LIVE_SEEKABLE_RANGE")) == "1"_s && !isMediaSource() && !isMediaStream) {
        if (!m_liveSeekableFence)
            m_liveSeekableFence = std::make_shared<LiveSeekableFence>();
        using Fence = std::shared_ptr<LiveSeekableFence>;
        // notify::current-uri also covers redirects handled internally by playbin.
        m_liveSeekableURIHandler = g_signal_connect_data(m_pipeline.get(), "notify::current-uri", G_CALLBACK(+[](GObject*, GParamSpec*, gpointer data) {
            ++(*static_cast<Fence*>(data))->uriRevision;
        }), new Fence(m_liveSeekableFence), +[](gpointer data, GClosure*) {
            delete static_cast<Fence*>(data);
        }, GConnectFlags(0));
        struct BusFence {
            Fence fence;
            GstElement* pipeline; // identity only; the message owns its source.
        };
        m_liveSeekableBusHandler = g_signal_connect_data(bus.get(), "sync-message", G_CALLBACK(+[](GstBus*, GstMessage* message, gpointer data) {
            auto& context = *static_cast<BusFence*>(data);
            bool fromPipeline = GST_MESSAGE_SRC(message) == GST_OBJECT(context.pipeline);
            if (GST_MESSAGE_TYPE(message) == GST_MESSAGE_ERROR
                || (fromPipeline && (GST_MESSAGE_TYPE(message) == GST_MESSAGE_DURATION_CHANGED || GST_MESSAGE_TYPE(message) == GST_MESSAGE_EOS)))
                ++context.fence->mediaRevision;
            else if (fromPipeline && GST_MESSAGE_TYPE(message) == GST_MESSAGE_STATE_CHANGED) {
                GstState newState;
                gst_message_parse_state_changed(message, nullptr, &newState, nullptr);
                if (newState < GST_STATE_PAUSED)
                    ++context.fence->mediaRevision;
            }
        }), new BusFence { m_liveSeekableFence, m_pipeline.get() }, +[](gpointer data, GClosure*) {
            delete static_cast<BusFence*>(data);
        }, GConnectFlags(0));
    }
""")
# Periodic refresh without a new main-thread GStreamer query.
cpp = edit(cpp, '    setCachedPosition(playbackPosition);\n    invalidateCachedPositionOnNextIteration();\n    return playbackPosition;\n', """    setCachedPosition(playbackPosition);
    invalidateCachedPositionOnNextIteration();
    if (liveSeekableMode() && m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite)
        scheduleLiveSeekableRangeQuery();
    return playbackPosition;
""")
# Methods are extracted verbatim by the test harness.
methods = r'''
MediaTime MediaPlayerPrivateGStreamer::minTimeSeekable() const
{
    if (auto range = liveSeekableRange())
        return range->start;
    return MediaTime::zeroTime();
}

bool MediaPlayerPrivateGStreamer::liveSeekableMode() const
{
    return m_liveSeekableFence && !isMediaSource() && !isMediaStreamPlayer();
}

bool MediaPlayerPrivateGStreamer::liveSeekableQueryEligible() const
{
    return liveSeekableMode() && m_liveSeekableQueryAllowed && m_pipeline && !m_didErrorOccur
        && !m_isEndReached && !isPlayerShuttingDown() && !m_isDelayingLoad && !isSuspended()
        && m_readyState >= MediaPlayer::ReadyState::HaveMetadata
        && GST_STATE(m_pipeline.get()) >= GST_STATE_PAUSED;
}

void MediaPlayerPrivateGStreamer::invalidateLiveSeekableRange(bool newLoad) const
{
    if (!m_liveSeekableFence)
        return;
    auto uri = m_liveSeekableFence->uriRevision.load();
    auto media = m_liveSeekableFence->mediaRevision.load();
    newLoad |= uri != m_liveSeekableState.uriRevision;
    if (newLoad && m_liveSeekableState.sawLive)
        m_cachedDuration = MediaTime::invalidTime();
    m_liveSeekableState.invalidate(newLoad);
    m_liveSeekableState.uriRevision = uri;
    m_liveSeekableState.mediaRevision = media;
}

void MediaPlayerPrivateGStreamer::synchronizeLiveSeekableFence() const
{
    if (!m_liveSeekableFence)
        return;
    auto uri = m_liveSeekableFence->uriRevision.load();
    auto media = m_liveSeekableFence->mediaRevision.load();
    bool newLoad = uri != m_liveSeekableState.uriRevision;
    if (!newLoad && media == m_liveSeekableState.mediaRevision)
        return;
    if (newLoad && m_liveSeekableState.sawLive)
        m_cachedDuration = MediaTime::invalidTime();
    m_liveSeekableState.invalidate(newLoad);
    // Acknowledge only the revisions actually examined, not later events.
    m_liveSeekableState.uriRevision = uri;
    m_liveSeekableState.mediaRevision = media;
}

MediaPlayerPrivateGStreamer::LiveSeekableQueryResult MediaPlayerPrivateGStreamer::queryLiveSeekableRange(GstElement* pipeline)
{
    using Kind = LiveSeekableQueryResult::Kind;
    GRefPtr<GstQuery> durationQuery = adoptGRef(gst_query_new_duration(GST_FORMAT_TIME));
    if (gst_element_query(pipeline, durationQuery.get())) {
        GstFormat format = GST_FORMAT_UNDEFINED;
        gint64 duration = -1;
        gst_query_parse_duration(durationQuery.get(), &format, &duration);
        if (format != GST_FORMAT_TIME || duration < -1)
            return { };
        if (duration >= 0)
            return { Kind::Finite, MediaTime(duration, GST_SECOND), std::nullopt };
    }

    GRefPtr<GstQuery> seekingQuery = adoptGRef(gst_query_new_seeking(GST_FORMAT_TIME));
    if (!gst_element_query(pipeline, seekingQuery.get()))
        return { };
    GstFormat format = GST_FORMAT_UNDEFINED;
    gboolean seekable = FALSE;
    gint64 start = -1, stop = -1;
    gst_query_parse_seeking(seekingQuery.get(), &format, &seekable, &start, &stop);
    if (format != GST_FORMAT_TIME || !seekable || start < 0 || stop <= start)
        return { };
    return { Kind::LiveWindow, MediaTime::invalidTime(),
        PlatformTimeRanges::Range { MediaTime(start, GST_SECOND), MediaTime(stop, GST_SECOND) } };
}

MediaPlayerPrivateGStreamer::LiveSeekableQueryResult MediaPlayerPrivateGStreamer::liveSeekableResult() const
{
    if (!liveSeekableQueryEligible())
        return { };
    synchronizeLiveSeekableFence();
    scheduleLiveSeekableRangeQuery();
    // A streaming-thread boundary may have happened since synchronization.
    if (m_liveSeekableState.uriRevision != m_liveSeekableFence->uriRevision.load()
        || m_liveSeekableState.mediaRevision != m_liveSeekableFence->mediaRevision.load())
        return { };
    return m_liveSeekableState.fresh(MonotonicTime::now());
}

std::optional<PlatformTimeRanges::Range> MediaPlayerPrivateGStreamer::liveSeekableRange() const
{
    return liveSeekableResult().range;
}

static std::atomic<unsigned> liveSeekableOutstandingQueries { 0 };

void MediaPlayerPrivateGStreamer::scheduleLiveSeekableRangeQuery() const
{
    if (!liveSeekableQueryEligible())
        return;
    synchronizeLiveSeekableFence();
    auto now = MonotonicTime::now();
    if (!m_liveSeekableState.canStart(now))
        return;

    // At most two real calls per player (including retired/hung generations),
    // and eight globally (including calls outliving a destroyed player).
    // Only the main thread admits; GStreamer releases on destruction.
    if (m_liveSeekableFence->outstanding.load() >= 2 || liveSeekableOutstandingQueries.load() >= 8)
        return;
    ++m_liveSeekableFence->outstanding;
    ++liveSeekableOutstandingQueries;
    struct RequestData {
        ThreadSafeWeakPtr<MediaPlayerPrivateGStreamer> player;
        GRefPtr<GstElement> pipeline;
        std::shared_ptr<LiveSeekableFence> fence;
        LiveSeekableQueryState::Request identity;
        std::string uri;
        ~RequestData()
        {
            --fence->outstanding;
            --liveSeekableOutstandingQueries;
        }
    };
    auto* data = new RequestData { ThreadSafeWeakPtr { *this }, m_pipeline, m_liveSeekableFence,
        m_liveSeekableState.begin(now), std::string(m_url.string().utf8().data()) };

    // gst_element_call_async retains the call's element; RequestData also
    // explicitly retains the exact pipeline until the destroy notify runs.
    gst_element_call_async(data->pipeline.get(), +[](GstElement* pipeline, gpointer userData) {
        auto& request = *static_cast<RequestData*>(userData);
        auto matches = [&] {
            // Current URI may lag a same-playbin load until preroll. Do this
            // property read off main and require it before AND after querying.
            GUniqueOutPtr<gchar> currentURI;
            g_object_get(pipeline, "current-uri", &currentURI.outPtr(), nullptr);
            return currentURI.get() && !std::strcmp(currentURI.get(), request.uri.data())
                && request.identity.uriRevision == request.fence->uriRevision.load()
                && request.identity.mediaRevision == request.fence->mediaRevision.load();
        };
        LiveSeekableQueryResult answer;
        if (matches()) {
            answer = queryLiveSeekableRange(pipeline);
            if (!matches())
                answer = { };
        }
        RunLoop::mainSingleton().dispatch([weakThis = request.player, identity = request.identity, answer] {
            if (RefPtr player = weakThis.get())
                player->didQueryLiveSeekableRange(identity, answer);
        });
    }, data, +[](gpointer userData) {
        delete static_cast<RequestData*>(userData);
    });
}

void MediaPlayerPrivateGStreamer::didQueryLiveSeekableRange(LiveSeekableQueryState::Request identity, LiveSeekableQueryResult answer)
{
    // Do NOT synchronize or clear pending on a rejected completion: a new
    // generation or timeout may already have admitted a different request.
    if (!liveSeekableQueryEligible() || !m_liveSeekableState.accepts(identity, MonotonicTime::now(),
            m_liveSeekableFence->uriRevision.load(), m_liveSeekableFence->mediaRevision.load()))
        return;

    using Kind = LiveSeekableQueryResult::Kind;
    bool wasLive = m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite;
    m_liveSeekableState.publish(identity, answer);
    if (answer.kind == Kind::LiveWindow && !wasLive) {
        m_cachedDuration = MediaTime::invalidTime();
        if (RefPtr player = m_player.get())
            player->durationChanged();
    } else if (answer.kind == Kind::Finite && wasLive) {
        m_cachedDuration = answer.duration;
        if (RefPtr player = m_player.get())
            player->durationChanged();
    }
}

'''
cpp = edit(cpp, 'MediaTime MediaPlayerPrivateGStreamer::maxTimeLoaded() const\n', methods.lstrip() + 'MediaTime MediaPlayerPrivateGStreamer::maxTimeLoaded() const\n')
# Explicit algorithm header: clamp is not a transitive-include assumption.
cpp = edit(cpp, '#include <cstring>\n', '#include <algorithm>\n#include <cstring>\n#include <string>\n')

print("""NuraLoumi: opt-in native live seeking window; disabled by default.
Review candidate: typed off-main queries, generation/request/URI/media fences,
bounded physical admission, expiry, failure revocation and seek clamping.
Not native WebKit qualified. See docs/qualification/wpe-live-seeking.
""")
for name, modified in ((hname, h), (cname, cpp)):
    print("".join(difflib.unified_diff(old[name].splitlines(True), modified.splitlines(True),
          fromfile="a/" + prefix + name, tofile="b/" + prefix + name)), end="")
