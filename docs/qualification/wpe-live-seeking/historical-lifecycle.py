#!/usr/bin/env python3
"""Compile exact downstream live range functions and a guarded experimental variant.

Run only inside a Docker container. Adapters model WebKit/GStreamer scheduling
and query results; this is NOT a native WebKit/GStreamer integration test.
Usage: python3 test-live-range-lifecycle.py downstream.patch
"""
import pathlib
import subprocess
import sys
import tempfile

patch = pathlib.Path(sys.argv[1]).read_text()
added = "\n".join(line[1:] for line in patch.splitlines()
                  if line.startswith("+") and not line.startswith("+++"))

def extract(signature):
    start = added.index(signature)
    brace = added.index("{", start)
    depth = 1
    end = brace + 1
    while depth:
        depth += (added[end] == "{") - (added[end] == "}")
        end += 1
    return added[start:end]

functions = "\n\n".join(extract(s) for s in (
    "static std::optional<PlatformTimeRanges::Range> queryLiveSeekableRange(",
    "std::optional<PlatformTimeRanges::Range> MediaPlayerPrivateGStreamer::liveSeekableRange(",
    "void MediaPlayerPrivateGStreamer::scheduleLiveSeekableRangeQuery(",
    "void MediaPlayerPrivateGStreamer::didQueryLiveSeekableRange(",
))

def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new)

# This guarded variant is a lifecycle experiment, not an upstream-ready patch.
# Generation lives on the main thread; a callback carries a value snapshot.
fixed = functions
fixed = replace_once(fixed,
    "gst_query_parse_seeking(query.get(), nullptr, &isSeekable, &start, &stop);",
    "GstFormat format;\n    gst_query_parse_seeking(query.get(), &format, &isSeekable, &start, &stop);")
fixed = replace_once(fixed, "if (!isSeekable || start < 0 || stop <= start)",
    "if (format != GST_FORMAT_TIME || !isSeekable || start < 0 || stop <= start)")
fixed = replace_once(fixed,
    "|| isMediaSource() || isMediaStreamPlayer())\n        return std::nullopt;",
    "|| isMediaSource() || isMediaStreamPlayer() || m_isEndReached || m_isPlayerShuttingDown) {\n        invalidateRange();\n        return std::nullopt;\n    }")
fixed = replace_once(fixed, "m_liveSeekableRange = std::nullopt;\n        return std::nullopt;",
    "invalidateRange();\n        return std::nullopt;")
fixed = replace_once(fixed,
    "if (!m_pipeline || GST_STATE(m_pipeline.get()) < GST_STATE_PAUSED)",
    "if (!m_pipeline || m_didErrorOccur || isMediaSource() || isMediaStreamPlayer() || m_isEndReached || m_isPlayerShuttingDown || GST_STATE(m_pipeline.get()) < GST_STATE_PAUSED)")
fixed = replace_once(fixed,
    "using WeakPlayer = ThreadSafeWeakPtr<MediaPlayerPrivateGStreamer>;",
    "using WeakPlayer = ThreadSafeWeakPtr<MediaPlayerPrivateGStreamer>;\n    struct Request { WeakPlayer player; uint64_t generation; };")
fixed = replace_once(fixed,
    "RunLoop::mainSingleton().dispatch([weakThis = *static_cast<WeakPlayer*>(userData), range] {",
    "auto request = *static_cast<Request*>(userData);\n        RunLoop::mainSingleton().dispatch([weakThis = request.player, generation = request.generation, range] {")
fixed = replace_once(fixed, "player->didQueryLiveSeekableRange(range);",
    "player->didQueryLiveSeekableRange(generation, range);")
fixed = replace_once(fixed, "new WeakPlayer { *this }", "new Request { WeakPlayer { *this }, m_generation }")
fixed = replace_once(fixed, "delete static_cast<WeakPlayer*>(userData);", "delete static_cast<Request*>(userData);")
fixed = replace_once(fixed,
    "didQueryLiveSeekableRange(std::optional<PlatformTimeRanges::Range> range)\n{\n    m_isLiveSeekableRangeQueryPending = false;",
    "didQueryLiveSeekableRange(uint64_t generation, std::optional<PlatformTimeRanges::Range> range)\n{\n    if (generation != m_generation)\n        return;\n    m_isLiveSeekableRangeQueryPending = false;\n    if (!m_pipeline || m_didErrorOccur || isMediaSource() || isMediaStreamPlayer() || m_isEndReached || m_isPlayerShuttingDown || GST_STATE(m_pipeline.get()) < GST_STATE_PAUSED || platformDuration().isValid()) {\n        invalidateRange();\n        return;\n    }")
fixed = replace_once(fixed, "if (!range)\n        return;",
    "if (!range) {\n        m_liveSeekableRange.reset();\n        return;\n    }")

prefix = r'''
#include <algorithm>
#include <cstdint>
#include <functional>
#include <iostream>
#include <memory>
#include <optional>
#include <vector>
#include <string>
using std::int64_t;
using gint64 = int64_t;
using gboolean = bool;
using gpointer = void*;
constexpr bool FALSE = false;
constexpr int GST_FORMAT_TIME = 3, GST_STATE_PAUSED = 3;
using GstFormat = int;
constexpr int64_t GST_SECOND = 1000000000;
#define GST_CLOCK_TIME_IS_VALID(v) (static_cast<uint64_t>(v) != UINT64_MAX)
#define GST_DEBUG_OBJECT(...) do {} while (0)
#define GST_INFO_OBJECT(...) do {} while (0)
#define GST_STATE(p) ((p)->state)
struct MediaTime {
    int64_t n = -1;
    MediaTime() = default;
    MediaTime(int64_t value, int64_t) : n(value) {}
    static MediaTime invalidTime() { return {}; }
    bool isValid() const { return n >= 0; }
};
struct PlatformTimeRanges { struct Range { MediaTime start, end; }; };
using Range = PlatformTimeRanges::Range;
struct GstQuery { int format = GST_FORMAT_TIME; bool seekable = true; int64_t start = 10, stop = 20; };
struct GstElement {
    int state = GST_STATE_PAUSED;
    bool durationOK = false, queryOK = true;
    int64_t duration = -1;
    GstQuery response;
};
bool gst_element_query_duration(GstElement* p, int, int64_t* out) { *out = p->duration; return p->durationOK; }
template<class T> using GRefPtr = std::unique_ptr<T>;
GstQuery* gst_query_new_seeking(int f) { auto* q = new GstQuery; q->format = f; return q; }
template<class T> GRefPtr<T> adoptGRef(T* p) { return GRefPtr<T>(p); }
bool gst_element_query(GstElement* p, GstQuery* q) { *q = p->response; return p->queryOK; }
void gst_query_parse_seeking(GstQuery* q, GstFormat* f, gboolean* b, gint64* s, gint64* e) {
    if (f) *f = q->format;
    *b = q->seekable; *s = q->start; *e = q->stop;
}
static std::vector<std::function<void()>> gstJobs, mainJobs;
static void runOne(std::vector<std::function<void()>>& jobs) {
    auto job = std::move(jobs.front()); jobs.erase(jobs.begin()); job();
}
void gst_element_call_async(GstElement* p, void (*callback)(GstElement*, gpointer), gpointer data, void (*destroy)(gpointer)) {
    gstJobs.emplace_back([=] { callback(p, data); destroy(data); });
}
struct RunLoop {
    static RunLoop& mainSingleton() { static RunLoop loop; return loop; }
    void dispatch(std::function<void()> job) { mainJobs.push_back(std::move(job)); }
};
template<class T> struct ThreadSafeWeakPtr {
    std::weak_ptr<T> ptr;
    ThreadSafeWeakPtr(const T& p) : ptr(const_cast<T&>(p).shared_from_this()) {}
    std::shared_ptr<T> get() const { return ptr.lock(); }
};
#define RefPtr std::shared_ptr
static long long clockNow = 10;
struct MonotonicTime { long long t = 0; static MonotonicTime now() { return {clockNow}; } };
long long operator-(MonotonicTime a, MonotonicTime b) { return a.t-b.t; }
constexpr long long operator""_s(unsigned long long n) { return n; }
static bool enabled = true;
bool isLiveSeekableRangeEnabled() { return enabled; }
struct Observer { int changes = 0; void durationChanged() { ++changes; } };
struct MediaPlayerPrivateGStreamer : std::enable_shared_from_this<MediaPlayerPrivateGStreamer> {
    std::shared_ptr<GstElement> m_pipeline = std::make_shared<GstElement>();
    bool m_didErrorOccur = false, mse = false, stream = false, m_isEndReached = false, m_isPlayerShuttingDown = false;
    mutable std::optional<Range> m_liveSeekableRange;
    mutable MonotonicTime m_liveSeekableRangeQueryTime;
    mutable bool m_isLiveSeekableRangeQueryPending = false;
    mutable uint64_t m_generation = 0;
    MediaTime m_cachedDuration;
    std::shared_ptr<Observer> observer = std::make_shared<Observer>();
    struct WeakObserver { std::weak_ptr<Observer> ptr; auto get() const { return ptr.lock(); } };
    WeakObserver m_player { observer };
    GstElement* pipeline() const { return m_pipeline.get(); }
    bool isMediaSource() const { return mse; }
    bool isMediaStreamPlayer() const { return stream; }
    MediaTime platformDuration() const {
        if (!m_pipeline || !m_pipeline->durationOK || m_pipeline->duration < 0) return {};
        return MediaTime(m_pipeline->duration, GST_SECOND);
    }
    void invalidateRange() const {
        ++m_generation;
        m_liveSeekableRange.reset();
        m_isLiveSeekableRangeQueryPending = false;
        m_liveSeekableRangeQueryTime = {};
    }
    // Models the upstream load/reset or teardown event at the actual call boundary.
    // In the experimental variant these would need explicit integration hooks.
    void reload() {
#ifdef GUARDED
        invalidateRange();
#else
        m_liveSeekableRange.reset();
#endif
    }
    void cancel() {
#ifdef GUARDED
        invalidateRange();
#endif
        m_pipeline->state = 2;
    }
    std::optional<Range> liveSeekableRange() const;
    void scheduleLiveSeekableRangeQuery() const;
#ifdef GUARDED
    void didQueryLiveSeekableRange(uint64_t, std::optional<Range>);
#else
    void didQueryLiveSeekableRange(std::optional<Range>);
#endif
};
'''
tests = r'''
int main() {
    int passed=0, total=0;
    auto test=[&](const char* name, bool pass) {
        ++total; passed += pass; std::cout << name << ": " << (pass ? "PASS" : "FAIL") << "\n";
    };
    auto fresh=[] {
        gstJobs.clear(); mainJobs.clear(); clockNow += 10; enabled=true;
        return std::make_shared<MediaPlayerPrivateGStreamer>();
    };
    auto drain=[] { while (!gstJobs.empty()) runOne(gstJobs); while (!mainJobs.empty()) runOne(mainJobs); };
    auto query=[](auto p) { p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); runOne(mainJobs); };
    auto p=fresh(); query(p);
    test("valid window", p->m_liveSeekableRange && p->m_liveSeekableRange->start.n==10 && p->m_liveSeekableRange->end.n==20);
    test("single first notification", p->observer->changes==1);
    p->m_pipeline->response.start=11; p->m_pipeline->response.stop=21;
    ++clockNow; query(p);
    test("sliding refresh", p->m_liveSeekableRange && p->m_liveSeekableRange->start.n==11 && p->observer->changes==1);
    p->m_pipeline->queryOK=false; ++clockNow; query(p);
    test("failed refresh revokes window", !p->m_liveSeekableRange);
    p=fresh(); p->m_pipeline->response.start=-1; query(p); test("negative start", !p->m_liveSeekableRange);
    p=fresh(); p->m_pipeline->response.stop=10; query(p); test("empty window", !p->m_liveSeekableRange);
    p=fresh(); p->m_pipeline->response.seekable=false; query(p); test("not seekable", !p->m_liveSeekableRange);
    p=fresh(); p->m_pipeline->response.format=2; query(p); test("wrong format", !p->m_liveSeekableRange);
    p=fresh(); p->m_pipeline->durationOK=true; p->m_pipeline->duration=100; query(p); test("finite query", !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->reload();
    drain(); test("same pipeline reload rejects old result", !p->m_liveSeekableRange && !p->observer->changes);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->reload();
    p->m_pipeline->response.start=30; p->m_pipeline->response.stop=40; ++clockNow;
    p->scheduleLiveSeekableRangeQuery();
    runOne(mainJobs);
    test("stale completion cannot clear new pending", p->m_isLiveSeekableRangeQueryPending && !p->m_liveSeekableRange);
    drain(); test("new generation publishes its own range", p->m_liveSeekableRange && p->m_liveSeekableRange->start.n==30);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->cancel(); drain();
    test("cancel rejects queued callback", !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->m_isPlayerShuttingDown=true; p->m_pipeline.reset(); drain();
    test("teardown rejects queued callback", !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->m_pipeline->durationOK=true; p->m_pipeline->duration=100; drain();
    test("live to finite rejects in-flight result", !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->mse=true; drain();
    test("MSE excludes in-flight result", !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->stream=true; drain();
    test("MediaStream excludes in-flight result", !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->m_isEndReached=true; drain();
    test("EOS excludes in-flight result", !p->m_liveSeekableRange);
    p=fresh(); auto observer=p->observer; p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p.reset(); drain();
    test("weak owner destruction", !observer->changes);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); p->scheduleLiveSeekableRangeQuery();
    test("pending coalescing", gstJobs.size()==1); drain();
    p=fresh(); p->m_pipeline->state=2; p->scheduleLiveSeekableRangeQuery();
    test("before preroll no query", gstJobs.empty());
    p=fresh(); enabled=false; test("disabled getter does not queue", !p->liveSeekableRange() && gstJobs.empty());
    p=fresh(); p->mse=true; test("MSE getter does not queue", !p->liveSeekableRange() && gstJobs.empty());
    p=fresh(); p->m_pipeline->durationOK=true; p->m_pipeline->duration=100;
    test("VOD getter does not queue", !p->liveSeekableRange() && gstJobs.empty());
    p=fresh(); query(p); p->m_pipeline->durationOK=true; p->m_pipeline->duration=100;
    test("finite getter clears prior live window", !p->liveSeekableRange() && !p->m_liveSeekableRange);
    p=fresh(); p->scheduleLiveSeekableRangeQuery(); runOne(gstJobs); p->m_didErrorOccur=true; drain();
    test("error excludes in-flight result", !p->m_liveSeekableRange);
    p=fresh(); query(p); p->scheduleLiveSeekableRangeQuery(); test("one-second throttle", gstJobs.empty());
    p=fresh(); p->m_pipeline->durationOK=true; p->m_pipeline->duration=-2; query(p);
    test("negative malformed duration fails closed", !p->m_liveSeekableRange);
    std::cout << passed << "/" << total << " passed\n";
    return passed==total ? 0 : 1;
}
'''
with tempfile.TemporaryDirectory() as d:
    for label, source, flags in (("downstream", functions, []), ("guarded-experiment", fixed, ["-DGUARDED"])):
        p = pathlib.Path(d) / (label + ".cpp")
        binary = p.with_suffix("")
        p.write_text(prefix + source + tests)
        subprocess.run(["g++", "-std=c++20", "-Wall", "-Wextra", "-Werror", *flags, str(p), "-o", str(binary)], check=True)
        print("=== " + label + " ===", flush=True)
        result = subprocess.run([str(binary)], check=False)
        if label == "downstream":
            assert result.returncode == 1, "negative baseline did not falsify"
        else:
            assert result.returncode == 0, "experimental guard failed"
