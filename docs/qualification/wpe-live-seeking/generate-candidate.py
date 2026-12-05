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
        // Sync bus state observation closes the gap before main-thread updateStates().
        std::atomic<bool> pipelineBelowPaused { true };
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
cpp = edit(cpp, '    GST_DEBUG_OBJECT(pipeline(), "Setting pipeline to READY state");\n', """    // The stock loaded/idle early return is deliberately above this fence.
    m_liveSeekableQueryAllowed = false;
    invalidateLiveSeekableRange(true);
    GST_DEBUG_OBJECT(pipeline(), "Setting pipeline to READY state");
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
        struct URIContext {
            Fence fence;
            ThreadSafeWeakPtr<MediaPlayerPrivateGStreamer> player;
        };
        m_liveSeekableURIHandler = g_signal_connect_data(m_pipeline.get(), "notify::current-uri", G_CALLBACK(+[](GObject*, GParamSpec*, gpointer data) {
            auto& context = *static_cast<URIContext*>(data);
            ++context.fence->uriRevision;
            RunLoop::mainSingleton().dispatch([weakThis = context.player] {
                if (RefPtr player = weakThis.get())
                    player->validateLiveOwnedSeek();
            });
        }), new URIContext { m_liveSeekableFence, ThreadSafeWeakPtr { *this } }, +[](gpointer data, GClosure*) {
            delete static_cast<URIContext*>(data);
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
                context.fence->pipelineBelowPaused.store(newState < GST_STATE_PAUSED);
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

# R3: a live DOM seek owns the existing promise slot explicitly. Pipeline
# ASYNC_DONE sequence numbers are not seek event sequence numbers (native
# playbin evidence); use a matching downstream SEGMENT followed by a buffer.
h = edit(h, "#include <memory>\n", "#include <memory>\n#include <vector>\n")
h = edit(h, "    MediaTime minTimeSeekable() const final;\n",
         "    MediaTime minTimeSeekable() const final;\n    const PlatformTimeRanges& seekable() const override;\n")
h = edit(h, "        std::atomic<bool> pipelineBelowPaused { true };\n",
         "        std::atomic<bool> pipelineBelowPaused { true };\n        std::atomic<uint64_t> seekRevision { 0 };\n")
h = edit(h, "    bool m_liveSeekableQueryAllowed { false };\n", """    bool m_liveSeekableQueryAllowed { false };
    struct LiveOwnedSeek {
        uint64_t serial;
        uint64_t uriRevision;
        uint64_t seekRevision;
        MonotonicTime started;
        guint32 seqnum { GST_SEQNUM_INVALID };
        unsigned requiredSinks { 0 };
        unsigned arrivedSinks { 0 };
    };
    uint64_t m_nextLiveSeekSerial { 0 };
    std::optional<LiveOwnedSeek> m_liveOwnedSeek;
    std::vector<std::pair<GRefPtr<GstPad>, gulong>> m_liveSeekProbes;
    mutable PlatformTimeRanges m_liveSeekableSnapshot;
""")
h = edit(h, "    void invalidateLiveSeekableRange(bool newLoad) const;\n", """    void invalidateLiveSeekableRange(bool newLoad);
    bool liveOwnedSeekCurrent(uint64_t) const;
    void rejectLiveOwnedSeek(uint64_t, PlatformMediaError);
    void validateLiveOwnedSeek();
    void liveOwnedSeekExpired();
    void clearLiveOwnedSeek();
    bool installLiveSeekProbes(uint64_t, guint32);
    void didObserveLiveSeekBuffer(uint64_t, guint32, unsigned);
    bool doSeekInternal(const SeekTarget&, float, bool, bool, uint64_t);
""")
h = edit(h, "    RunLoop::Timer m_eosTimerHandler;\n", "    RunLoop::Timer m_eosTimerHandler;\n    RunLoop::Timer m_liveOwnedSeekTimer;\n")
cpp = edit(cpp, '    , m_eosTimerHandler(RunLoop::mainSingleton(), "MediaPlayerPrivateGStreamer::EOSTimer"_s, this, &MediaPlayerPrivateGStreamer::eosTimerFired)\n',
          '    , m_eosTimerHandler(RunLoop::mainSingleton(), "MediaPlayerPrivateGStreamer::EOSTimer"_s, this, &MediaPlayerPrivateGStreamer::eosTimerFired)\n    , m_liveOwnedSeekTimer(RunLoop::mainSingleton(), "MediaPlayerPrivateGStreamer::LiveSeekTimer"_s, this, &MediaPlayerPrivateGStreamer::liveOwnedSeekExpired)\n')
cpp = edit(cpp, "bool MediaPlayerPrivateGStreamer::doSeek(const SeekTarget& target, float rate, bool isAsync, bool isSegment)\n{\n", """bool MediaPlayerPrivateGStreamer::doSeek(const SeekTarget& target, float rate, bool isAsync, bool isSegment)
{
    return doSeekInternal(target, rate, isAsync, isSegment, 0);
}

bool MediaPlayerPrivateGStreamer::doSeekInternal(const SeekTarget& target, float rate, bool isAsync, bool isSegment, uint64_t liveSerial)
{
    if (liveSerial && !liveOwnedSeekCurrent(liveSerial))
        return false;
""")
cpp = edit(cpp, "        } else if (m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite && !m_isEndReached)\n", "        } else if (liveSerial || (m_liveSeekableState.sawLive && !m_liveSeekableState.knownFinite && !m_isEndReached))\n")
cpp = edit(cpp, "    auto flag = (player->isLooping() && isSegment) ? GST_SEEK_FLAG_SEGMENT : GST_SEEK_FLAG_FLUSH;\n", "    auto flag = (!liveSerial && player->isLooping() && isSegment) ? GST_SEEK_FLAG_SEGMENT : GST_SEEK_FLAG_FLUSH;\n")
cpp = edit(cpp, "    if (isAsync) {\n        auto data = createAsyncSeekData();", """    if (liveSerial) {
        // Only this explicit dispatch path can attach the seek identity.
        if (!liveOwnedSeekCurrent(liveSerial) || !installLiveSeekProbes(liveSerial, gst_event_get_seqnum(event.get())))
            return false;
        // Never issue a second seamless segment seek for a live-owned flush.
        return gst_element_send_event(m_pipeline.get(), event.leakRef());
    }

    if (isAsync) {
        auto data = createAsyncSeekData();""")
cpp = edit(cpp, "Ref<MediaTimePromise> MediaPlayerPrivateGStreamer::seekToTarget(const SeekTarget& inTarget)\n{\n", """Ref<MediaTimePromise> MediaPlayerPrivateGStreamer::seekToTarget(const SeekTarget& inTarget)
{
    if (m_liveOwnedSeek)
        rejectLiveOwnedSeek(m_liveOwnedSeek->serial, PlatformMediaError::Cancelled);
""")
cpp = edit(cpp, "    Ref promise = m_seekPromise->promise();\n\n    if (!isSeamlessSeekingEnabled()", """    Ref promise = m_seekPromise->promise();

    if (liveRange) {
        // Do not inherit stock overlapping-seek flags or promise ownership.
        m_isSeeking = false;
        m_isSeekPending = false;
        m_timeOfOverlappingSeek = MediaTime::invalidTime();
        auto serial = ++m_nextLiveSeekSerial;
        m_liveOwnedSeek = LiveOwnedSeek { serial, m_liveSeekableState.uriRevision,
            m_liveSeekableFence->seekRevision.load(), MonotonicTime::now() };
        m_liveOwnedSeekTimer.startOneShot(5_s);
        if (m_liveSeekableState.mediaRevision != m_liveSeekableFence->mediaRevision.load()
            || !liveOwnedSeekCurrent(serial) || !prepareSeek(target))
            rejectLiveOwnedSeek(serial, PlatformMediaError::InvalidState);
        return promise;
    }

    if (!isSeamlessSeekingEnabled()""")
cpp = edit(cpp, "    if (getStateResult == GST_STATE_CHANGE_FAILURE || getStateResult == GST_STATE_CHANGE_NO_PREROLL) {\n",
          "    if (getStateResult == GST_STATE_CHANGE_FAILURE || (getStateResult == GST_STATE_CHANGE_NO_PREROLL && !m_liveOwnedSeek)) {\n")
cpp = edit(cpp, "        if (!doSeek(target, player->rate())) {\n", """        bool dispatched = m_liveOwnedSeek
            ? doSeekInternal(target, player->rate(), false, false, m_liveOwnedSeek->serial)
            : doSeek(target, player->rate());
        if (!dispatched) {
""")
# State/URI/error/EOS invalidation must not depend on sawLive (which reload clears).
cpp = edit(cpp, "void MediaPlayerPrivateGStreamer::handleMessage(GstMessage* message)\n{\n", """void MediaPlayerPrivateGStreamer::handleMessage(GstMessage* message)
{
    validateLiveOwnedSeek();
""")
cpp = edit(cpp, "void MediaPlayerPrivateGStreamer::finishSeek()\n{\n", """void MediaPlayerPrivateGStreamer::finishSeek()
{
    // Stock state changes and ASYNC_DONE are not correlated to live seeks.
    if (m_liveOwnedSeek)
        return;
""")
cpp = edit(cpp, "void MediaPlayerPrivateGStreamer::didPreroll()\n{\n", """void MediaPlayerPrivateGStreamer::didPreroll()
{
    if (m_liveOwnedSeek)
        return;
""")
cpp = edit(cpp, "    if (getStateResult == GST_STATE_CHANGE_SUCCESS && m_currentState >= GST_STATE_PAUSED) {\n        updatePlaybackRate();\n        if (player && m_isSeekPending) {", """    if ((getStateResult == GST_STATE_CHANGE_SUCCESS || (m_liveOwnedSeek && getStateResult == GST_STATE_CHANGE_NO_PREROLL))
        && m_currentState >= GST_STATE_PAUSED) {
        if (getStateResult == GST_STATE_CHANGE_SUCCESS && !m_liveOwnedSeek)
            updatePlaybackRate();
        if (m_liveOwnedSeek && m_isSeekPending) {
            auto serial = m_liveOwnedSeek->serial;
            m_isSeekPending = false;
            if (!player || !doSeekInternal(m_seekTarget, player->rate(), false, false, serial))
                rejectLiveOwnedSeek(serial, PlatformMediaError::InvalidState);
        } else if (player && m_isSeekPending) {""")
# Remove the parent's sawLive-conditioned promise rejection in the stock branch.
cpp = edit(cpp, """                if (liveSeekableMode() && m_liveSeekableState.sawLive) {
                    if (auto seekPromise = std::exchange(m_seekPromise, std::nullopt))
                        seekPromise->reject(PlatformMediaError::InvalidState);
                }
""", "")
cpp = edit(cpp, "        } else if (m_isSeeking && !(state == GST_STATE_PLAYING && pending == GST_STATE_PAUSED))\n", "        } else if (m_isSeeking && !m_liveOwnedSeek && !(state == GST_STATE_PLAYING && pending == GST_STATE_PAUSED))\n")
# A new rate operation must not masquerade as an owned live seek. Leave stock
# rate updates deferred until the owned seek settles and re-evaluate them then.
cpp = edit(cpp, "    if (isMediaStreamPlayer() || !m_isChangingRate)\n        return;\n", "    if (isMediaStreamPlayer() || !m_isChangingRate || m_liveOwnedSeek)\n        return;\n")
cpp = edit(cpp, "        m_isSuspended = true;\n        auto targetState", "        m_isSuspended = true;\n        if (m_liveOwnedSeek)\n            rejectLiveOwnedSeek(m_liveOwnedSeek->serial, PlatformMediaError::Cancelled);\n        auto targetState")
# URI and terminal-media revisions are distinct from duration refreshes. The
# latter can occur as a normal consequence of a seek; do not cancel on them.
cpp = edit(cpp, """            if (GST_MESSAGE_TYPE(message) == GST_MESSAGE_ERROR
                || (fromPipeline && (GST_MESSAGE_TYPE(message) == GST_MESSAGE_DURATION_CHANGED || GST_MESSAGE_TYPE(message) == GST_MESSAGE_EOS)))
                ++context.fence->mediaRevision;
""", """            if (GST_MESSAGE_TYPE(message) == GST_MESSAGE_ERROR || (fromPipeline && GST_MESSAGE_TYPE(message) == GST_MESSAGE_EOS)) {
                ++context.fence->seekRevision;
                ++context.fence->mediaRevision;
            } else if (fromPipeline && GST_MESSAGE_TYPE(message) == GST_MESSAGE_DURATION_CHANGED)
                ++context.fence->mediaRevision;
""")
cpp = edit(cpp, """                if (newState < GST_STATE_PAUSED)
                    ++context.fence->mediaRevision;
""", """                if (newState < GST_STATE_PAUSED) {
                    ++context.fence->seekRevision;
                    ++context.fence->mediaRevision;
                }
""")

# Methods are extracted verbatim by the test harness.
methods = r'''
MediaTime MediaPlayerPrivateGStreamer::minTimeSeekable() const
{
    if (auto range = liveSeekableRange())
        return range->start;
    return MediaTime::zeroTime();
}

const PlatformTimeRanges& MediaPlayerPrivateGStreamer::seekable() const
{
    if (!liveSeekableMode())
        return MediaPlayerPrivateInterface::seekable();

    // Do not compose DOM ranges from two independently expiring queries.
    auto result = liveSeekableResult();
    if (result.kind == LiveSeekableQueryResult::Kind::LiveWindow) {
        m_liveSeekableSnapshot = { result.range->start, result.range->end };
        return m_liveSeekableSnapshot;
    }
    if (result.kind == LiveSeekableQueryResult::Kind::Unavailable
        && !m_liveSeekableState.sawLive && !m_isLiveStream.value_or(false))
        return MediaPlayerPrivateInterface::seekable();
    MediaTime end = MediaTime::zeroTime();
    if (result.kind == LiveSeekableQueryResult::Kind::Finite)
        end = result.duration;
    else if (!m_didErrorOccur && (m_isEndReached || m_liveSeekableState.knownFinite
        || (!m_liveSeekableState.sawLive && !m_isLiveStream.value_or(false)))
        && m_cachedDuration.isValid() && m_cachedDuration.isFinite() && m_cachedDuration >= MediaTime::zeroTime())
        end = m_cachedDuration;
    if (end == MediaTime::zeroTime())
        return PlatformTimeRanges::emptyRanges();
    m_liveSeekableSnapshot = { MediaTime::zeroTime(), end };
    return m_liveSeekableSnapshot;
}

bool MediaPlayerPrivateGStreamer::liveOwnedSeekCurrent(uint64_t serial) const
{
    return m_liveOwnedSeek && m_liveOwnedSeek->serial == serial && m_liveSeekableFence
        && m_liveOwnedSeek->uriRevision == m_liveSeekableFence->uriRevision.load()
        && m_liveOwnedSeek->seekRevision == m_liveSeekableFence->seekRevision.load()
        && MonotonicTime::now() - m_liveOwnedSeek->started < 5_s
        && !m_didErrorOccur && !m_isEndReached && !isSuspended() && !isPlayerShuttingDown();
}

void MediaPlayerPrivateGStreamer::clearLiveOwnedSeek()
{
    m_liveOwnedSeek.reset();
    m_liveOwnedSeekTimer.stop();
    for (auto& probe : m_liveSeekProbes)
        gst_pad_remove_probe(probe.first.get(), probe.second);
    m_liveSeekProbes.clear();
}

void MediaPlayerPrivateGStreamer::rejectLiveOwnedSeek(uint64_t serial, PlatformMediaError error)
{
    if (!m_liveOwnedSeek || m_liveOwnedSeek->serial != serial)
        return;
    clearLiveOwnedSeek();
    m_isSeeking = false;
    m_isSeekPending = false;
    m_timeOfOverlappingSeek = MediaTime::invalidTime();
    invalidateCachedPosition();
    if (auto seekPromise = std::exchange(m_seekPromise, std::nullopt))
        seekPromise->reject(error);
}

void MediaPlayerPrivateGStreamer::validateLiveOwnedSeek()
{
    if (m_liveOwnedSeek && !liveOwnedSeekCurrent(m_liveOwnedSeek->serial))
        rejectLiveOwnedSeek(m_liveOwnedSeek->serial, PlatformMediaError::Cancelled);
}

void MediaPlayerPrivateGStreamer::liveOwnedSeekExpired()
{
    if (!m_liveOwnedSeek)
        return;
    auto elapsed = MonotonicTime::now() - m_liveOwnedSeek->started;
    if (elapsed < 5_s) {
        m_liveOwnedSeekTimer.startOneShot(5_s - elapsed);
        return;
    }
    rejectLiveOwnedSeek(m_liveOwnedSeek->serial, PlatformMediaError::InvalidState);
}

bool MediaPlayerPrivateGStreamer::installLiveSeekProbes(uint64_t serial, guint32 seqnum)
{
    if (!liveOwnedSeekCurrent(serial) || seqnum == GST_SEQNUM_INVALID || !m_liveSeekProbes.empty())
        return false;
    m_liveOwnedSeek->seqnum = seqnum;
    m_liveOwnedSeek->requiredSinks = (m_hasAudio ? 1u : 0u) | (m_hasVideo ? 2u : 0u);
    if (!m_liveOwnedSeek->requiredSinks)
        return false;

    struct SinkProbe {
        ThreadSafeWeakPtr<MediaPlayerPrivateGStreamer> player;
        uint64_t serial;
        guint32 seqnum;
        unsigned sink;
        std::atomic<bool> matchedSegment { false };
        std::atomic<bool> reported { false };
    };
    auto install = [&](GstElement* sink, unsigned bit) {
        if (!sink)
            return false;
        GRefPtr<GstPad> pad = adoptGRef(gst_element_get_static_pad(sink, "sink"));
        if (!pad || !gst_pad_is_linked(pad.get()))
            return false;
        auto id = gst_pad_add_probe(pad.get(), static_cast<GstPadProbeType>(GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM | GST_PAD_PROBE_TYPE_EVENT_FLUSH | GST_PAD_PROBE_TYPE_BUFFER),
            +[](GstPad*, GstPadProbeInfo* info, gpointer data) -> GstPadProbeReturn {
                auto& context = *static_cast<SinkProbe*>(data);
                if (GST_PAD_PROBE_INFO_TYPE(info) & GST_PAD_PROBE_TYPE_BUFFER) {
                    if (context.matchedSegment.load() && !context.reported.exchange(true)) {
                        RunLoop::mainSingleton().dispatch([weakThis = context.player, serial = context.serial, seqnum = context.seqnum, sink = context.sink] {
                            if (RefPtr player = weakThis.get())
                                player->didObserveLiveSeekBuffer(serial, seqnum, sink);
                        });
                    }
                } else {
                    auto* event = GST_PAD_PROBE_INFO_EVENT(info);
                    if (GST_EVENT_TYPE(event) == GST_EVENT_SEGMENT)
                        context.matchedSegment.store(gst_event_get_seqnum(event) == context.seqnum);
                    else if (GST_EVENT_TYPE(event) == GST_EVENT_FLUSH_START || GST_EVENT_TYPE(event) == GST_EVENT_FLUSH_STOP)
                        context.matchedSegment.store(false);
                }
                return GST_PAD_PROBE_OK;
            }, new SinkProbe { ThreadSafeWeakPtr { *this }, serial, seqnum, bit }, +[](gpointer data) {
                delete static_cast<SinkProbe*>(data);
            });
        if (!id)
            return false;
        m_liveSeekProbes.emplace_back(WTF::move(pad), id);
        return true;
    };
    return (!m_hasAudio || install(m_audioSink.get(), 1u)) && (!m_hasVideo || install(m_videoSink.get(), 2u));
}

void MediaPlayerPrivateGStreamer::didObserveLiveSeekBuffer(uint64_t serial, guint32 seqnum, unsigned sink)
{
    // A retired probe can have queued work on main. Never touch a newer owner.
    if (!m_liveOwnedSeek || m_liveOwnedSeek->serial != serial || m_liveOwnedSeek->seqnum != seqnum)
        return;
    if (!liveOwnedSeekCurrent(serial)) {
        rejectLiveOwnedSeek(serial, PlatformMediaError::Cancelled);
        return;
    }
    m_liveOwnedSeek->arrivedSinks |= sink & m_liveOwnedSeek->requiredSinks;
    if (m_liveOwnedSeek->arrivedSinks != m_liveOwnedSeek->requiredSinks)
        return;
    clearLiveOwnedSeek();
    // The existing finish path now has exactly the correlated promise and no overlap.
    finishSeek();
    if (m_isChangingRate)
        updatePlaybackRate();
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
        && m_currentState >= GST_STATE_PAUSED
        && !m_liveSeekableFence->pipelineBelowPaused.load();
}

void MediaPlayerPrivateGStreamer::invalidateLiveSeekableRange(bool newLoad)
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
    if (newLoad && m_liveOwnedSeek)
        rejectLiveOwnedSeek(m_liveOwnedSeek->serial, PlatformMediaError::Cancelled);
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
bounded physical admission, expiry, failure revocation, seek ownership and clamping.
Not native WebKit qualified. See docs/qualification/wpe-live-seeking.
""")
for name, modified in ((hname, h), (cname, cpp)):
    print("".join(difflib.unified_diff(old[name].splitlines(True), modified.splitlines(True),
          fromfile="a/" + prefix + name, tofile="b/" + prefix + name)), end="")
