#!/usr/bin/env python3
"""Extract candidate production methods; compile in Docker with native Gst ABI.

WebKit objects and async dispatch are deterministic adapters, not a WebKit build.
The GstElement/GstQuery types, GObject property, refcount and query ABI are real.
"""
import pathlib
import subprocess
import sys
import tempfile

patch = pathlib.Path(sys.argv[1]).read_text()
# Apply the patch to the exact full release methods, not a reconstruction from
# diff context (which cannot contain the complete stock lifecycle methods).
with tempfile.TemporaryDirectory() as source_tmp:
    root = pathlib.Path(source_tmp)
    source = root / "Source/WebCore/platform/graphics/gstreamer"
    source.mkdir(parents=True)
    for name in ("MediaPlayerPrivateGStreamer.h", "MediaPlayerPrivateGStreamer.cpp"):
        (source / name).write_bytes((pathlib.Path(sys.argv[2]) / name).read_bytes())
    subprocess.run(["patch", "-p1", "--batch", "--fuzz=0", "-i", str(pathlib.Path(sys.argv[1]).resolve())], cwd=root, check=True)
    added = (source / "MediaPlayerPrivateGStreamer.h").read_text() + "\n" + (source / "MediaPlayerPrivateGStreamer.cpp").read_text()

def extract(signature):
    start = added.index(signature)
    brace = added.index("{", start)
    end, depth = brace + 1, 1
    while depth:
        depth += (added[end] == "{") - (added[end] == "}")
        end += 1
    return added[start:end]

structs = "\n".join(extract(s) + ";" for s in (
    "struct LiveSeekableQueryResult", "struct LiveSeekableQueryState", "struct LiveSeekableFence", "struct LiveOwnedSeek"))
methods = "\n".join(extract(s) for s in (
    "MediaTime MediaPlayerPrivateGStreamer::minTimeSeekable()",
    "bool MediaPlayerPrivateGStreamer::liveSeekableMode()",
    "bool MediaPlayerPrivateGStreamer::liveSeekableQueryEligible()",
    "void MediaPlayerPrivateGStreamer::invalidateLiveSeekableRange(",
    "void MediaPlayerPrivateGStreamer::synchronizeLiveSeekableFence()",
    "MediaPlayerPrivateGStreamer::LiveSeekableQueryResult MediaPlayerPrivateGStreamer::queryLiveSeekableRange(",
    "MediaPlayerPrivateGStreamer::LiveSeekableQueryResult MediaPlayerPrivateGStreamer::liveSeekableResult()",
    "std::optional<PlatformTimeRanges::Range> MediaPlayerPrivateGStreamer::liveSeekableRange()",
    "void MediaPlayerPrivateGStreamer::scheduleLiveSeekableRangeQuery()",
    "void MediaPlayerPrivateGStreamer::didQueryLiveSeekableRange(",
    "const PlatformTimeRanges& MediaPlayerPrivateGStreamer::seekable()",
    "bool MediaPlayerPrivateGStreamer::liveOwnedSeekCurrent(",
    "void MediaPlayerPrivateGStreamer::clearLiveOwnedSeek()",
    "void MediaPlayerPrivateGStreamer::rejectLiveOwnedSeek(",
    "void MediaPlayerPrivateGStreamer::validateLiveOwnedSeek()",
    "void MediaPlayerPrivateGStreamer::liveOwnedSeekExpired()",
    "bool MediaPlayerPrivateGStreamer::installLiveSeekProbes(",
    "void MediaPlayerPrivateGStreamer::didObserveLiveSeekBuffer(",
    "void MediaPlayerPrivateGStreamer::finishSeek()",
    "void MediaPlayerPrivateGStreamer::didPreroll()",
    "Ref<MediaTimePromise> MediaPlayerPrivateGStreamer::seekToTarget(",
    "bool MediaPlayerPrivateGStreamer::prepareSeek("))
pending_block = extract("if ((getStateResult == GST_STATE_CHANGE_SUCCESS || (m_liveOwnedSeek")
pending_method = ("void MediaPlayerPrivateGStreamer::updatePendingForTest(GstStateChangeReturn getStateResult, GstState state, GstState pending) { auto player=m_player.get(); "
                  + pending_block + "}")
# Pull the production dispatch clamp, not a reimplemented algorithm.
marker = "if (liveSeekableMode()) {\n        auto liveRange = liveSeekableRange();"
seek_block = extract(marker)
# Compile the actual signal-installation body, with real GObject/GstBus.
fence_block = extract('if (CStringView::unsafeFromUTF8(g_getenv("WEBKIT_GST_LIVE_SEEKABLE_RANGE"))')
fence_body = fence_block[fence_block.index("{")+1:-1]
prefix = r'''
#include <gst/gst.h>
#include <algorithm>
#include <atomic>
#include <cassert>
#include <cstdint>
#include <cstring>
#include <functional>
#include <iostream>
#include <memory>
#include <optional>
#include <string>
#include <thread>
#include <vector>
#include <utility>
#undef GST_DEBUG_OBJECT
#define GST_DEBUG_OBJECT(...) do {} while(0)
#undef GST_INFO_OBJECT
#define GST_INFO_OBJECT(...) do {} while(0)
#define ENABLE(x) 0
namespace WTF { using std::move; }

struct MediaTime {
    int64_t n = -1;
    MediaTime() = default;
    MediaTime(int64_t v, uint32_t) : n(v) {}
    static MediaTime invalidTime() { return {}; }
    static MediaTime zeroTime() { return {0, 1}; }
    bool isValid() const { return n != -1; }
    bool isFinite() const { return n != INT64_MAX; }
    auto operator<=>(const MediaTime&) const = default;
};
struct PlatformTimeRanges {
    struct Range { MediaTime start, end; };
    std::optional<Range> value;
    PlatformTimeRanges() = default;
    PlatformTimeRanges(MediaTime a, MediaTime b) : value(Range{a,b}) {}
    static const PlatformTimeRanges& emptyRanges() { static PlatformTimeRanges r; return r; }
};
struct MediaPlayerPrivateInterface {
    const PlatformTimeRanges& seekable() const { return PlatformTimeRanges::emptyRanges(); }
};
enum class PlatformMediaError { Cancelled, InvalidState };
struct MockPromise {
    unsigned resolves=0, rejects=0;
    PlatformMediaError error=PlatformMediaError::Cancelled;
    MediaTime result;
    static std::shared_ptr<MockPromise> createAndReject(PlatformMediaError e) {
        auto p=std::make_shared<MockPromise>(); p->rejects=1;p->error=e;return p;
    }
    static std::shared_ptr<MockPromise> createAndResolve(MediaTime t) {
        auto p=std::make_shared<MockPromise>(); p->resolves=1;p->result=t;return p;
    }
};
using MediaTimePromise=MockPromise;
template<class T> using Ref=std::shared_ptr<T>;
struct MockProducer {
    std::shared_ptr<MockPromise> state=std::make_shared<MockPromise>();
    MockProducer()=default;
    MockProducer(PlatformMediaError) {}
    auto promise() const { return state; }
    void reject(PlatformMediaError e) { ++state->rejects; state->error=e; }
    void resolve(MediaTime t) { ++state->resolves; state->result=t; }
};
struct MockTimer {
    double delay=0;
    void startOneShot(double d) { delay=d; }
    void stop() { delay=0; }
};
static double clockNow = 10;
struct MonotonicTime {
    double v;
    static MonotonicTime now() { return {clockNow}; }
    double operator-(MonotonicTime rhs) const { return v-rhs.v; }
};
constexpr double operator""_s(unsigned long long v) { return v; }

template<class T> void ref(T* p) { gst_object_ref(p); }
template<> void ref(GstQuery* p) { gst_query_ref(p); }
template<class T> void unref(T* p) { gst_object_unref(p); }
template<> void unref(GstQuery* p) { gst_query_unref(p); }
template<class T> struct GRefPtr {
    T* p = nullptr;
    GRefPtr() = default;
    GRefPtr(T* p, bool adopt=false) : p(p) { if (p && !adopt) ref(p); }
    GRefPtr(const GRefPtr& rhs) : GRefPtr(rhs.p) {}
    GRefPtr& operator=(GRefPtr rhs) { std::swap(p,rhs.p); return *this; }
    ~GRefPtr() { if (p) unref(p); }
    explicit operator bool() const { return p; }
    T* get() const { return p; }
};
template<class T> GRefPtr<T> adoptGRef(T* p) { return {p,true}; }
template<class T> struct GUniqueOutPtr {
    T* p = nullptr;
    ~GUniqueOutPtr() { g_free(p); }
    T*& outPtr() { return p; }
    T* get() const { return p; }
};
using CString = std::string;
struct URL {
    std::string value = "http://fixture/live";
    struct Str {
        std::string value;
        CString utf8() const { return value; }
    };
    Str string() const { return {value}; }
};
template<class T> using RefPtr = std::shared_ptr<T>;
template<class T> struct ThreadSafeWeakPtr {
    std::weak_ptr<T> ptr;
    ThreadSafeWeakPtr(const T& t) : ptr(const_cast<T&>(t).weak_from_this()) {}
    ThreadSafeWeakPtr(std::shared_ptr<T> t) : ptr(t) {}
    auto get() const { return ptr.lock(); }
};
template<class T> ThreadSafeWeakPtr(const T&) -> ThreadSafeWeakPtr<T>;

static std::thread::id mainThread = std::this_thread::get_id();
static std::vector<std::function<void()>> completions;
struct RunLoop {
    static RunLoop mainSingleton() { return {}; }
    void dispatch(std::function<void()> f) { completions.push_back(std::move(f)); }
};
struct Job {
    GstElement* element;
    GstElementCallAsyncFunc callback;
    gpointer data;
    GDestroyNotify destroy;
};
static std::vector<Job> jobs;
static void fakeAsync(GstElement* e, GstElementCallAsyncFunc f, gpointer data, GDestroyNotify d)
{
    // Do not retain here: explicitly test RequestData's GRefPtr.
    jobs.push_back({e,f,data,d});
}
#define gst_element_call_async fakeAsync
static void runJob(size_t index=0)
{
    auto job = jobs.at(index);
    jobs.erase(jobs.begin()+index);
    std::thread worker([&] { job.callback(job.element,job.data); job.destroy(job.data); });
    worker.join();
}
static void runCompletion(size_t index=0)
{
    auto f = std::move(completions.at(index));
    completions.erase(completions.begin()+index);
    f();
}

struct QueryAnswer {
    bool durationOK = true;
    GstFormat durationFormat = GST_FORMAT_TIME;
    gint64 duration = -1;
    bool seekingOK = true;
    GstFormat seekFormat = GST_FORMAT_TIME;
    bool seekable = true;
    gint64 start = 10, stop = 20;
};
static QueryAnswer input;
static int queryCount = 0;
static bool onlyWorkerQueries = true;
static int finalized = 0;

typedef struct _ProbeElement {
    GstElement parent;
    gchar* uri;
} ProbeElement;
typedef struct _ProbeElementClass { GstElementClass parent; } ProbeElementClass;
G_DEFINE_TYPE(ProbeElement, probe_element, GST_TYPE_ELEMENT)
static gboolean query(GstElement*, GstQuery* q)
{
    ++queryCount;
    onlyWorkerQueries &= std::this_thread::get_id() != mainThread;
    if (GST_QUERY_TYPE(q) == GST_QUERY_DURATION) {
        if (!input.durationOK) return FALSE;
        // Deliberately corrupt the returned format without violating the setter precondition.
        gst_structure_set(gst_query_writable_structure(q), "format", GST_TYPE_FORMAT, input.durationFormat, nullptr);
        gst_query_set_duration(q,input.durationFormat,input.duration);
        return TRUE;
    }
    if (GST_QUERY_TYPE(q) == GST_QUERY_SEEKING) {
        if (!input.seekingOK) return FALSE;
        gst_query_set_seeking(q,input.seekFormat,input.seekable,input.start,input.stop);
        return TRUE;
    }
    return FALSE;
}
static void getProperty(GObject* object, guint id, GValue* value, GParamSpec*)
{
    if (id == 1) g_value_set_string(value,reinterpret_cast<ProbeElement*>(object)->uri);
}
static void setProperty(GObject* object, guint id, const GValue* value, GParamSpec*)
{
    if (id != 1) return;
    auto* p = reinterpret_cast<ProbeElement*>(object);
    g_free(p->uri);
    p->uri = g_value_dup_string(value);
}
static void finalize(GObject* object)
{
    ++finalized;
    g_free(reinterpret_cast<ProbeElement*>(object)->uri);
    G_OBJECT_CLASS(probe_element_parent_class)->finalize(object);
}
static void probe_element_init(ProbeElement* p) { p->uri=g_strdup("http://fixture/live"); }
static void probe_element_class_init(ProbeElementClass* klass)
{
    auto* object = G_OBJECT_CLASS(klass);
    object->get_property=getProperty;
    object->set_property=setProperty;
    object->finalize=finalize;
    g_object_class_install_property(object,1,g_param_spec_string("current-uri","URI","URI",nullptr,
        static_cast<GParamFlags>(G_PARAM_READWRITE)));
    GST_ELEMENT_CLASS(klass)->query=query;
}
struct MockPlayer {
    int notices=0;
    void durationChanged() { ++notices; }
    float rate() const { return 1; }
    bool isLooping() const { return false; }
};
struct SeekTarget { MediaTime time; };

struct MediaPlayerPrivateGStreamer : MediaPlayerPrivateInterface, std::enable_shared_from_this<MediaPlayerPrivateGStreamer> {
'''
middle = r'''
    mutable LiveSeekableQueryState m_liveSeekableState;
    std::shared_ptr<LiveSeekableFence> m_liveSeekableFence = std::make_shared<LiveSeekableFence>();
    bool m_liveSeekableQueryAllowed=true, m_didErrorOccur=false, m_isEndReached=false;
    std::optional<bool> m_isLiveStream;
    uint64_t m_nextLiveSeekSerial=0;
    std::optional<LiveOwnedSeek> m_liveOwnedSeek;
    std::vector<std::pair<GRefPtr<GstPad>,gulong>> m_liveSeekProbes;
    mutable PlatformTimeRanges m_liveSeekableSnapshot;
    MockTimer m_liveOwnedSeekTimer;
    std::optional<MockProducer> m_seekPromise;
    bool m_isSeekPending=false, m_canFallBackToLastFinishedSeekPosition=false, m_isChangingRate=false;
    bool m_hasAudio=false, m_hasVideo=false;
    GRefPtr<GstElement> m_audioSink, m_videoSink;
    MediaTime m_timeOfOverlappingSeek=MediaTime::invalidTime();
    void invalidateCachedPosition() {}
    bool prepareSeek(const SeekTarget&);
    Ref<MediaTimePromise> seekToTarget(const SeekTarget&);
    void updatePendingForTest(GstStateChangeReturn,GstState,GstState);
    MediaTime currentTime() const { return m_isSeeking?m_seekTarget.time:MediaTime{0,1}; }
    MediaTime maxTimeSeekable() const { return {100,1}; }
    bool isSeamlessSeekingEnabled() const { return false; }
    bool m_shouldResetPipeline=false, dispatchOK=true;
    uint64_t dispatchedSerial=0;
    bool doSeek(const SeekTarget&,float) { dispatchedSerial=0;return dispatchOK; }
    bool doSeekInternal(const SeekTarget&,float,bool,bool,uint64_t serial) { dispatchedSerial=serial;return dispatchOK; }
    enum class ChangePipelineStateResult { Failed, Success };
    ChangePipelineStateResult changePipelineState(GstState) { return ChangePipelineStateResult::Success; }
    void loadingFailed(int) {}
    void updatePlaybackRate() { m_isChangingRate=false; }
    struct MediaPlayer { enum class ReadyState { HaveNothing, HaveMetadata }; enum NetworkState { Empty }; };
    MediaPlayer::ReadyState m_readyState = MediaPlayer::ReadyState::HaveMetadata;
    GstState m_currentState = GST_STATE_PAUSED;
    bool m_isDelayingLoad=false, m_isSeeking=false, suspended=false, shutting=false, mse=false, stream=false;
    GRefPtr<GstElement> m_pipeline;
    GRefPtr<GstBus> bus;
    gulong m_liveSeekableURIHandler=0, m_liveSeekableBusHandler=0;
    void installFences();
    URL m_url;
    mutable MediaTime m_cachedDuration;
    SeekTarget m_seekTarget;
    std::shared_ptr<MockPlayer> player=std::make_shared<MockPlayer>();
    ThreadSafeWeakPtr<MockPlayer> m_player{player};
    MediaPlayerPrivateGStreamer()
    {
        m_pipeline = adoptGRef(GST_ELEMENT(g_object_new(probe_element_get_type(),nullptr)));
        gst_element_set_state(m_pipeline.get(),GST_STATE_PAUSED);
        m_liveSeekableFence->pipelineBelowPaused.store(false);
    }
    ~MediaPlayerPrivateGStreamer() {
        if (m_liveOwnedSeek) rejectLiveOwnedSeek(m_liveOwnedSeek->serial,PlatformMediaError::Cancelled);
        if (m_liveSeekableURIHandler) g_signal_handler_disconnect(m_pipeline.get(),m_liveSeekableURIHandler);
        if (m_liveSeekableBusHandler) g_signal_handler_disconnect(bus.get(),m_liveSeekableBusHandler);
        if (bus) { gst_bus_disable_sync_message_emission(bus.get()); gst_bus_set_flushing(bus.get(),TRUE); }
        if(m_pipeline) gst_element_set_state(m_pipeline.get(), GST_STATE_NULL);
    }
    bool isMediaSource() const { return mse; }
    bool isMediaStreamPlayer() const { return stream; }
    bool isPlayerShuttingDown() const { return shutting; }
    bool isSuspended() const { return suspended; }
    bool liveSeekableMode() const;
    bool liveSeekableQueryEligible() const;
    void invalidateLiveSeekableRange(bool);
    bool liveOwnedSeekCurrent(uint64_t) const;
    void clearLiveOwnedSeek();
    void rejectLiveOwnedSeek(uint64_t, PlatformMediaError);
    void validateLiveOwnedSeek();
    void liveOwnedSeekExpired();
    bool installLiveSeekProbes(uint64_t, guint32);
    void didObserveLiveSeekBuffer(uint64_t, guint32, unsigned);
    void finishSeek();
    void didPreroll();
    const PlatformTimeRanges& seekable() const;
    void synchronizeLiveSeekableFence() const;
    LiveSeekableQueryResult liveSeekableResult() const;
    std::optional<PlatformTimeRanges::Range> liveSeekableRange() const;
    MediaTime minTimeSeekable() const;
    void scheduleLiveSeekableRangeQuery() const;
    void didQueryLiveSeekableRange(LiveSeekableQueryState::Request, LiveSeekableQueryResult);
    static LiveSeekableQueryResult queryLiveSeekableRange(GstElement*);
    bool seekDispatch(const SeekTarget& target, float rate, MediaTime& startTime, MediaTime& endTime) {
        uint64_t liveSerial=0;
'''
suffix = r'''
        return true;
    }
};
static std::atomic<unsigned> liveSeekableOutstandingQueries { 0 };
'''
tests = r'''
using P=MediaPlayerPrivateGStreamer;
using Kind=P::LiveSeekableQueryResult::Kind;
static int good=0,bad=0;
static void check(const char* label,bool pass)
{
    std::cout << label << ": " << (pass ? "PASS" : "FAIL") << std::endl;
    if(pass) ++good; else ++bad;
}
static std::shared_ptr<P> makePlayer()
{
    assert(jobs.empty() && completions.empty());
    clockNow+=5; input={};
    return std::make_shared<P>();
}
static void drain()
{
    while(!jobs.empty()) runJob();
    while(!completions.empty()) runCompletion();
}
static void refresh(const std::shared_ptr<P>& p)
{
    p->scheduleLiveSeekableRangeQuery();
    drain();
}
static std::shared_ptr<MockPromise> own(const std::shared_ptr<P>& p, guint32 seq, unsigned sinks=3)
{
    p->m_seekPromise.emplace();
    p->m_liveOwnedSeek=P::LiveOwnedSeek{++p->m_nextLiveSeekSerial,p->m_liveSeekableFence->uriRevision.load(),p->m_liveSeekableFence->seekRevision.load(),MonotonicTime::now(),seq,sinks,0};
    p->m_isSeeking=true;
    p->m_isSeekPending=false;
    p->m_seekTarget.time={15,1};
    p->m_liveOwnedSeekTimer.startOneShot(5);
    return p->m_seekPromise->state;
}
static GRefPtr<GstPad> makeSink(GRefPtr<GstElement>& element)
{
    element=adoptGRef(gst_element_factory_make("fakesink",nullptr));
    assert(element);
    g_object_set(element.get(),"sync",FALSE,"async",FALSE,nullptr);
    auto src=adoptGRef(gst_pad_new(nullptr,GST_PAD_SRC));
    auto sink=adoptGRef(gst_element_get_static_pad(element.get(),"sink"));
    assert(gst_pad_link(src.get(),sink.get())==GST_PAD_LINK_OK);
    assert(gst_element_set_state(element.get(),GST_STATE_PLAYING)!=GST_STATE_CHANGE_FAILURE);
    assert(gst_pad_set_active(src.get(),TRUE));
    assert(gst_pad_push_event(src.get(),gst_event_new_stream_start("fixture")));
    return src;
}
static void segmentBuffer(GstPad* src,guint32 seq)
{
    GstSegment segment;
    gst_segment_init(&segment,GST_FORMAT_TIME);
    auto event=gst_event_new_segment(&segment);
    gst_event_set_seqnum(event,seq);
    assert(gst_pad_push_event(src,event));
    auto buffer=gst_buffer_new_allocate(nullptr,16,nullptr);
    GST_BUFFER_PTS(buffer)=0;
    assert(gst_pad_push(src,buffer)==GST_FLOW_OK);
}
static void closeSink(GRefPtr<GstElement>& sink,GRefPtr<GstPad>& src)
{
    gst_pad_set_active(src.get(),FALSE);
    gst_element_set_state(sink.get(),GST_STATE_NULL);
}
static bool rangeIs(const std::shared_ptr<P>& p,int64_t a,int64_t b)
{
    auto r=p->liveSeekableRange();
    return r && r->start.n==a && r->end.n==b;
}
int main(int argc,char** argv)
{
    gst_init(&argc,&argv);
    {
        auto p=makePlayer(); refresh(p);
        check("valid native TIME window",rangeIs(p,10,20));
        check("first live duration notice",p->player->notices==1);
        p->scheduleLiveSeekableRangeQuery();
        check("pending/throttle coalescing",jobs.empty());
        clockNow+=1.1; input.start=14; input.stop=24; refresh(p);
        check("sliding refresh",rangeIs(p,14,24) && p->player->notices==1);
        clockNow+=1.1; input.seekingOK=false; refresh(p);
        check("failed refresh revokes",!p->liveSeekableRange());
        check("failed refresh does not pretend finite",!p->m_liveSeekableState.knownFinite);
    }
    for (int test=0;test<7;++test) {
        auto p=makePlayer();
        const char* labels[]={"negative start","empty window","nonseekable","wrong seeking format","wrong duration format","negative malformed duration","unbounded stop"};
        switch(test) {
            case 0:input.start=-1;break;
            case 1:input.stop=input.start;break;
            case 2:input.seekable=false;break;
            case 3:input.seekFormat=GST_FORMAT_BYTES;break;
            case 4:input.durationFormat=GST_FORMAT_BYTES;break;
            case 5:input.duration=-2;break;
            case 6:input.stop=-1;break;
        }
        refresh(p);
        check(labels[test],p->liveSeekableResult().kind==Kind::Unavailable);
    }
    {
        auto p=makePlayer();input.duration=99;refresh(p);
        check("finite typed duration",p->liveSeekableResult().kind==Kind::Finite && p->liveSeekableResult().duration.n==99);
        check("finite VOD no artificial duration notice",p->player->notices==0);
    }
    {
        auto p=makePlayer();p->scheduleLiveSeekableRangeQuery();runJob();
        p->invalidateLiveSeekableRange(true);p->scheduleLiveSeekableRangeQuery();
        auto pending=p->m_liveSeekableState.pending->serial;
        runCompletion();
        check("same element reload rejects old callback",!p->m_liveSeekableState.sawLive);
        check("old completion cannot clear new pending",p->m_liveSeekableState.pending && p->m_liveSeekableState.pending->serial==pending);
        input.start=30;input.stop=40;drain();
        check("new generation publishes its range",rangeIs(p,30,40));
    }
    {
        auto p=makePlayer();p->scheduleLiveSeekableRangeQuery();runJob();
        ++p->m_liveSeekableFence->uriRevision;
        runCompletion();
        check("async redirect fence rejects queued answer",!p->m_liveSeekableState.sawLive && p->player->notices==0);
        g_object_set(p->m_pipeline.get(),"current-uri","http://fixture/redirected",nullptr);
        p->synchronizeLiveSeekableFence();
        refresh(p);
        check("unacknowledged current URI fails closed",!p->liveSeekableRange());
        p->m_url.value="http://fixture/redirected";clockNow+=1.1;refresh(p);
        check("acknowledged redirect retries",rangeIs(p,10,20));
    }
    {
        auto p=makePlayer();p->scheduleLiveSeekableRangeQuery();runJob();
        ++p->m_liveSeekableFence->mediaRevision;runCompletion();
        check("off-main media boundary rejects old callback",!p->m_liveSeekableState.sawLive);
        clockNow+=1.1;refresh(p);
        check("media boundary retry",rangeIs(p,10,20));
        p->invalidateLiveSeekableRange(false);clockNow+=1.1;input.duration=90;refresh(p);
        check("live-to-finite",p->liveSeekableResult().kind==Kind::Finite && p->m_cachedDuration.n==90 && p->player->notices==2);
    }
    for(int test=0;test<7;++test) {
        auto p=makePlayer();p->scheduleLiveSeekableRangeQuery();runJob();
        const char* labels[]={"cancel/READY","teardown","direct error","EOS","MSE","MediaStream","suspension"};
        switch(test) {
            case 0:p->m_liveSeekableQueryAllowed=false;break;
            case 1:p->shutting=true;break;
            case 2:p->m_didErrorOccur=true;break;
            case 3:p->m_isEndReached=true;break;
            case 4:p->mse=true;break;
            case 5:p->stream=true;break;
            case 6:p->suspended=true;break;
        }
        p->invalidateLiveSeekableRange(true);runCompletion();
        check(labels[test],!p->liveSeekableRange() && !p->m_liveSeekableState.sawLive && p->player->notices==0 && jobs.empty());
    }
    {
        auto p=makePlayer();p->m_liveSeekableFence.reset();p->scheduleLiveSeekableRangeQuery();
        check("disabled no query",jobs.empty());
    }
    {
        auto p=makePlayer();gst_element_set_state(p->m_pipeline.get(),GST_STATE_READY);
        p->m_currentState=GST_STATE_READY;
        p->scheduleLiveSeekableRangeQuery();check("before preroll no query",jobs.empty());
    }
    {
        auto p=makePlayer();refresh(p);
        clockNow+=2.1; p->scheduleLiveSeekableRangeQuery();
        check("expired cache inaccessible while query hangs",!p->liveSeekableRange());
        clockNow+=2.1;p->scheduleLiveSeekableRangeQuery();
        auto serial=p->m_liveSeekableState.pending->serial;
        clockNow+=2.1;p->scheduleLiveSeekableRangeQuery();
        check("hung calls bounded to two",jobs.size()==2 && p->m_liveSeekableFence->outstanding==2);
        runJob(0);runCompletion();
        check("expired old callback leaves newer pending",p->m_liveSeekableState.pending && p->m_liveSeekableState.pending->serial==serial);
        p->scheduleLiveSeekableRangeQuery();
        check("retry after physical slot drains",jobs.size()==2);
        input.start=40;input.stop=50;
        runJob(1);runCompletion();
        auto after=p->m_liveSeekableState.result;
        input.start=60;input.stop=70;
        runJob(0);runCompletion();
        check("out-of-order completion cannot replace newer range",after.range && rangeIs(p,40,50));
        drain();
    }
    {
        auto p=makePlayer();auto fence=p->m_liveSeekableFence;
        auto before=finalized;
        p->scheduleLiveSeekableRangeQuery();
        p.reset();
        check("explicit retained GstElement outlives player",finalized==before && fence->outstanding==1);
        drain();
        check("weak teardown and destroy notify release",finalized==before+1 && fence->outstanding==0);
    }
    {
        std::vector<std::shared_ptr<P>> players;
        for(int i=0;i<9;++i){auto p=std::make_shared<P>(); p->scheduleLiveSeekableRangeQuery();players.push_back(p);}
        check("global bounded admission",jobs.size()==8 && liveSeekableOutstandingQueries==8);
        drain();
        check("global slots released",liveSeekableOutstandingQueries==0);
    }
    {
        auto p=makePlayer();refresh(p);p->m_isSeeking=true;
        MediaTime start,end;
        check("clamp lower boundary",p->seekDispatch({{1,1}},1,start,end) && start.n==10 && p->m_seekTarget.time.n==10);
        check("clamp upper boundary",p->seekDispatch({{99,1}},1,start,end) && start.n==20 && p->m_seekTarget.time.n==20);
        check("reverse seek window start",p->seekDispatch({{18,1}},-1,start,end) && start.n==10 && end.n==18);
        check("reverse seek zero-length rejected",!p->seekDispatch({{1,1}},-1,start,end));
        check("invalid seek rejected",!p->seekDispatch({MediaTime::invalidTime()},1,start,end));
        check("infinite seek rejected",!p->seekDispatch({{INT64_MAX,1}},1,start,end));
        check("negative seek rejected",!p->seekDispatch({{-2,1}},1,start,end));
        clockNow+=2.1;
        check("pending dispatch expired range rejected",!p->seekDispatch({{15,1}},1,start,end));
        drain();
    }
    {
        auto p=makePlayer(); p->installFences();
        p->scheduleLiveSeekableRangeQuery(); runJob();
        std::thread redirect([&]{g_object_set(p->m_pipeline.get(),"current-uri","http://fixture/redirected",nullptr);});
        redirect.join(); runCompletion();
        check("native notify::current-uri fences queued reply",p->m_liveSeekableFence->uriRevision==1 && !p->m_liveSeekableState.sawLive);
        p->m_url.value="http://fixture/redirected";
        refresh(p);
        check("native URI fence resumes on acknowledged URI",rangeIs(p,10,20));
        clockNow+=1.1; p->scheduleLiveSeekableRangeQuery();runJob();
        std::thread duration([&]{gst_bus_post(p->bus.get(),gst_message_new_duration_changed(GST_OBJECT(p->m_pipeline.get())));});
        duration.join();runCompletion();
        check("native sync-message duration fence",p->m_liveSeekableFence->mediaRevision==1 && !p->liveSeekableRange());
        drain();
    }
    {
        auto p=makePlayer();p->m_readyState=P::MediaPlayer::ReadyState::HaveNothing;
        p->scheduleLiveSeekableRangeQuery();
        check("metadata gate blocks same-element pre-preroll query",jobs.empty());
    }
    {
        auto p=makePlayer(); p->installFences();
        // Streaming thread posts a READY message before main handles it.
        std::thread down([&]{gst_bus_post(p->bus.get(),gst_message_new_state_changed(GST_OBJECT(p->m_pipeline.get()),GST_STATE_PAUSED,GST_STATE_READY,GST_STATE_VOID_PENDING));});
        down.join();
        p->scheduleLiveSeekableRangeQuery();
        check("sync READY closes stale main PAUSED admission",jobs.empty() && p->m_liveSeekableFence->pipelineBelowPaused.load());
        p->m_currentState=GST_STATE_READY;
        std::thread up([&]{gst_bus_post(p->bus.get(),gst_message_new_state_changed(GST_OBJECT(p->m_pipeline.get()),GST_STATE_READY,GST_STATE_PAUSED,GST_STATE_VOID_PENDING));});
        up.join();
        p->scheduleLiveSeekableRangeQuery();
        check("main READY snapshot blocks before main transition",jobs.empty());
        p->m_currentState=GST_STATE_PAUSED;
        p->m_readyState=P::MediaPlayer::ReadyState::HaveNothing;
        p->scheduleLiveSeekableRangeQuery();
        check("resumed PAUSED still requires metadata",jobs.empty());
        p->m_readyState=P::MediaPlayer::ReadyState::HaveMetadata;
        refresh(p);
        check("main PAUSED and metadata resume admission",rangeIs(p,10,20));
    }
    {
        auto p=makePlayer();
        auto old=own(p,100);
        auto oldSerial=p->m_liveOwnedSeek->serial;
        p->rejectLiveOwnedSeek(oldSerial,PlatformMediaError::Cancelled);
        auto next=own(p,200);
        auto serial=p->m_liveOwnedSeek->serial;
        p->didPreroll();
        p->finishSeek();
        p->didObserveLiveSeekBuffer(oldSerial,100,3);
        p->didObserveLiveSeekBuffer(serial,100,3);
        p->liveOwnedSeekExpired(); // early/stale timer must not reject new owner
        check("old ASYNC_DONE/state/segment/timer cannot settle newer owner",old->rejects==1 && next->resolves==0 && next->rejects==0 && p->m_liveOwnedSeek->serial==serial);
        p->didObserveLiveSeekBuffer(serial,200,1);
        check("one of two sinks does not complete",next->resolves==0);
        p->didObserveLiveSeekBuffer(serial,200,2);
        check("all correlated sinks resolve exactly once",next->resolves==1 && next->rejects==0 && !p->m_liveOwnedSeek && !p->m_isSeeking);
        p->didObserveLiveSeekBuffer(serial,200,3);
        check("duplicate correlated completion ignored",next->resolves==1);
    }
    for (int test=0;test<9;++test) {
        auto p=makePlayer();
        auto promise=own(p,300);
        auto serial=p->m_liveOwnedSeek->serial;
        const char* labels[]={"reload/cancel/READY direct fence","redirect revision","bus terminal revision","error flag","EOS flag","suspend flag","shutdown flag","expiry","duration event not terminal"};
        switch(test) {
            case 0:p->invalidateLiveSeekableRange(true);break;
            case 1:++p->m_liveSeekableFence->uriRevision;break;
            case 2:++p->m_liveSeekableFence->seekRevision;break;
            case 3:p->m_didErrorOccur=true;break;
            case 4:p->m_isEndReached=true;break;
            case 5:p->suspended=true;break;
            case 6:p->shutting=true;break;
            case 7:clockNow+=5.1;p->liveOwnedSeekExpired();break;
            case 8:++p->m_liveSeekableFence->mediaRevision;p->invalidateLiveSeekableRange(false);break;
        }
        p->validateLiveOwnedSeek();
        if(test==8) {
            check(labels[test],p->m_liveOwnedSeek && promise->rejects==0);
            p->didObserveLiveSeekBuffer(serial,300,3);
            check("duration refresh retains live ownership",promise->resolves==1);
        } else {
            check(labels[test],!p->m_liveOwnedSeek && !p->m_isSeeking && !p->m_isSeekPending && promise->rejects==1);
            p->didObserveLiveSeekBuffer(serial,300,3);
            check("late terminal completion cannot resolve",promise->resolves==0 && promise->rejects==1);
        }
    }
    {
        auto p=makePlayer();
        p->m_hasAudio=true; p->m_hasVideo=true;
        auto audio=makeSink(p->m_audioSink), video=makeSink(p->m_videoSink);
        auto promise=own(p,400);
        auto serial=p->m_liveOwnedSeek->serial;
        check("native linked sink probes install",p->installLiveSeekProbes(serial,400));
        segmentBuffer(audio.get(),399);
        segmentBuffer(video.get(),399);
        check("native wrong-sequence SEGMENT/buffer ignored",completions.empty());
        segmentBuffer(audio.get(),400);
        drain();
        check("native matching audio buffer alone retains promise",promise->resolves==0 && p->m_liveOwnedSeek);
        segmentBuffer(video.get(),400);
        drain();
        check("native matching video completes same live promise",promise->resolves==1 && promise->rejects==0 && p->m_liveSeekProbes.empty());
        closeSink(p->m_audioSink,audio);closeSink(p->m_videoSink,video);
    }
    {
        auto p=makePlayer();
        refresh(p);
        auto first=p->seekable().value;
        check("DOM range composed from single snapshot",first && first->start.n==10 && first->end.n==20);
        clockNow+=2.1;
        check("expired DOM snapshot empty",!p->seekable().value);
        drain();
    }
    {
        auto p=makePlayer();
        p->m_seekPromise.emplace();
        auto stock=p->m_seekPromise->state;
        p->m_isSeeking=true;p->m_seekTarget.time={5,1};
        p->invalidateLiveSeekableRange(true);
        p->didPreroll();
        check("unowned stock promise unaffected by live fence",stock->resolves==1 && stock->rejects==0);
    }
    {
        auto p=makePlayer();
        refresh(p);
        auto first=p->seekToTarget({{11,1}});
        check("full seekToTarget creates live owner and dispatches its serial",p->m_liveOwnedSeek && p->dispatchedSerial==p->m_liveOwnedSeek->serial && !first->resolves && !first->rejects);
        auto oldSerial=p->m_liveOwnedSeek->serial;
        auto second=p->seekToTarget({{19,1}});
        check("full overlapping seek rejects old and creates distinct owner",first->rejects==1 && p->m_liveOwnedSeek && p->m_liveOwnedSeek->serial!=oldSerial && !second->rejects);
        p->didPreroll();
        check("full ASYNC_DONE path leaves overlapping owner pending",!second->rejects && !second->resolves);
        p->invalidateLiveSeekableRange(true);
        check("full live admission settles on lifecycle invalidation",second->rejects==1 && !p->m_liveOwnedSeek);
    }
    {
        auto p=makePlayer();
        refresh(p);
        p->dispatchOK=false;
        auto promise=p->seekToTarget({{15,1}});
        check("full prepareSeek dispatch failure rejects owned promise",promise->rejects==1 && promise->error==PlatformMediaError::InvalidState && !p->m_liveOwnedSeek);
    }
    {
        auto p=makePlayer();
        auto promise=own(p,500);
        p->m_isSeekPending=true;
        auto serial=p->m_liveOwnedSeek->serial;
        p->updatePendingForTest(GST_STATE_CHANGE_NO_PREROLL,GST_STATE_PAUSED,GST_STATE_VOID_PENDING);
        check("actual updateStates NO_PREROLL block commits owned pending seek",p->dispatchedSerial==serial && !p->m_isSeekPending && !promise->resolves && !promise->rejects);
        p->m_isSeekPending=true; p->dispatchOK=false;
        p->updatePendingForTest(GST_STATE_CHANGE_NO_PREROLL,GST_STATE_PAUSED,GST_STATE_VOID_PENDING);
        check("actual pending dispatch failure settles without sawLive",promise->rejects==1 && !p->m_liveOwnedSeek);
    }
    {
        auto p=makePlayer();
        refresh(p);
        gst_element_set_state(p->m_pipeline.get(),GST_STATE_NULL);
        p->m_pipeline=adoptGRef(gst_parse_launch("audiotestsrc is-live=true ! fakesink sync=false",nullptr));
        auto state=gst_element_set_state(p->m_pipeline.get(),GST_STATE_PAUSED);
        check("real native live pipeline NO_PREROLL",state==GST_STATE_CHANGE_NO_PREROLL);
        auto promise=p->seekToTarget({{15,1}});
        check("full prepareSeek accepts NO_PREROLL only for live owner",p->m_liveOwnedSeek && p->dispatchedSerial==p->m_liveOwnedSeek->serial && !promise->rejects);
        p->invalidateLiveSeekableRange(true);
    }
    {
        auto p=makePlayer(); p->installFences();
        auto old=own(p,600);
        std::thread redirect([&]{g_object_set(p->m_pipeline.get(),"current-uri","http://fixture/redirected",nullptr);});
        redirect.join();
        check("native URI notify queues prompt ownership validation",!completions.empty());
        drain();
        check("native URI notify settles old owner",old->rejects==1 && !p->m_liveOwnedSeek);
        auto next=own(p,601);
        p->validateLiveOwnedSeek();
        check("old redirect validation cannot reject newer URI owner",next->rejects==0 && p->m_liveOwnedSeek);
        p->invalidateLiveSeekableRange(true);
    }

    // Independent reviewer: finite duration becomes visible before a subsequent seek.
    // Model a late pipeline ASYNC_DONE from the previous live-owned seek, then
    // independently a stale SUCCESS updateStates completion from that seek.
    for (int stale=0;stale<2;++stale) {
        auto p=makePlayer();
        refresh(p);
        auto old=p->seekToTarget({{11,1}});
        auto serial=p->m_liveOwnedSeek->serial;
        ++p->m_liveSeekableFence->mediaRevision;
        p->invalidateLiveSeekableRange(false);
        clockNow+=1.1;input.duration=90;refresh(p);
        check("review: typed finite transition while live owner exists",p->liveSeekableResult().kind==Kind::Finite && p->m_liveOwnedSeek && !old->rejects);
        auto next=p->seekToTarget({{30,1}});
        check("review: actual finite seek retires live owner",old->rejects==1 && !p->m_liveOwnedSeek && p->m_isSeeking && !p->m_isSeekPending && !next->resolves && !next->rejects);
        p->didObserveLiveSeekBuffer(serial,0,3);
        check("review: stale correlated callback cannot settle finite successor",!next->resolves && !next->rejects);
        if (!stale) p->didPreroll();
        else p->updatePendingForTest(GST_STATE_CHANGE_SUCCESS,GST_STATE_PAUSED,GST_STATE_VOID_PENDING);
        check(stale ? "review: stale SUCCESS must not settle finite successor" : "review: stale ASYNC_DONE must not settle finite successor",!next->resolves && !next->rejects && p->m_isSeeking);
        std::cout << "review: successor resolves=" << next->resolves << " rejects=" << next->rejects << " seeking=" << p->m_isSeeking << std::endl;
        drain();
    }
    {
        auto p=makePlayer(); p->m_hasAudio=true; p->m_hasVideo=true;
        auto audio=makeSink(p->m_audioSink);
        auto promise=own(p,700);
        auto serial=p->m_liveOwnedSeek->serial;
        check("review: missing required video sink fails closed",!p->installLiveSeekProbes(serial,700));
        p->rejectLiveOwnedSeek(serial,PlatformMediaError::InvalidState);
        check("review: partial installation removed on owner failure",p->m_liveSeekProbes.empty() && promise->rejects==1 && !p->m_liveOwnedSeek);
        segmentBuffer(audio.get(),700);drain();
        check("review: retired partially installed probe cannot complete",promise->resolves==0 && promise->rejects==1);
        closeSink(p->m_audioSink,audio);
    }
    check("all actual GstQuery calls executed off main",queryCount>0 && onlyWorkerQueries);
    check("all requests drained",jobs.empty() && completions.empty() && liveSeekableOutstandingQueries==0);
    std::cout<<good<<"/"<<good+bad<<" passed"<<std::endl;
    return bad?1:0;
}
'''
with tempfile.TemporaryDirectory() as td:
    path=pathlib.Path(td)
    code=path/"candidate.cpp"
    install = ('void MediaPlayerPrivateGStreamer::installFences() { '
               'bus=adoptGRef(gst_bus_new()); gst_bus_enable_sync_message_emission(bus.get()); '
               + fence_body + '}')
    code.write_text(prefix+structs+middle+seek_block+suffix+methods+pending_method+install+tests)
    flags=subprocess.check_output(["pkg-config","--cflags","--libs","gstreamer-1.0"],text=True).split()
    subprocess.run(["c++","-std=c++20","-Wall","-Wextra","-Werror","-pthread",str(code),"-o",str(path/"test"),*flags],check=True)
    subprocess.run([str(path/"test")],check=True,timeout=30)
