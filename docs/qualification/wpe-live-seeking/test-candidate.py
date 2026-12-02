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
added = "\n".join(line[1:] for line in patch.splitlines()
                  if line.startswith(("+", " ")) and not line.startswith("+++"))

def extract(signature):
    start = added.index(signature)
    brace = added.index("{", start)
    end, depth = brace + 1, 1
    while depth:
        depth += (added[end] == "{") - (added[end] == "}")
        end += 1
    return added[start:end]

structs = "\n".join(extract(s) + ";" for s in (
    "struct LiveSeekableQueryResult", "struct LiveSeekableQueryState", "struct LiveSeekableFence"))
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
    "void MediaPlayerPrivateGStreamer::didQueryLiveSeekableRange("))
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
struct PlatformTimeRanges { struct Range { MediaTime start, end; }; };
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
};
struct SeekTarget { MediaTime time; };

struct MediaPlayerPrivateGStreamer : std::enable_shared_from_this<MediaPlayerPrivateGStreamer> {
'''
middle = r'''
    mutable LiveSeekableQueryState m_liveSeekableState;
    std::shared_ptr<LiveSeekableFence> m_liveSeekableFence = std::make_shared<LiveSeekableFence>();
    bool m_liveSeekableQueryAllowed=true, m_didErrorOccur=false, m_isEndReached=false;
    struct MediaPlayer { enum class ReadyState { HaveNothing, HaveMetadata }; };
    MediaPlayer::ReadyState m_readyState = MediaPlayer::ReadyState::HaveMetadata;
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
    }
    ~MediaPlayerPrivateGStreamer() {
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
    void invalidateLiveSeekableRange(bool) const;
    void synchronizeLiveSeekableFence() const;
    LiveSeekableQueryResult liveSeekableResult() const;
    std::optional<PlatformTimeRanges::Range> liveSeekableRange() const;
    MediaTime minTimeSeekable() const;
    void scheduleLiveSeekableRangeQuery() const;
    void didQueryLiveSeekableRange(LiveSeekableQueryState::Request, LiveSeekableQueryResult);
    static LiveSeekableQueryResult queryLiveSeekableRange(GstElement*);
    bool seekDispatch(const SeekTarget& target, float rate, MediaTime& startTime, MediaTime& endTime) {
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
    code.write_text(prefix+structs+middle+seek_block+suffix+methods+install+tests)
    flags=subprocess.check_output(["pkg-config","--cflags","--libs","gstreamer-1.0"],text=True).split()
    subprocess.run(["c++","-std=c++20","-Wall","-Wextra","-Werror","-pthread",str(code),"-o",str(path/"test"),*flags],check=True)
    subprocess.run([str(path/"test")],check=True,timeout=30)
