#!/usr/bin/env python3
"""Offline source-regression gate for the WPE 2.54.2 producer.

Read an immutable local Git candidate and pinned regression harness revision.
Never build WebKit, fetch, publish, or access physical GPU/device nodes.
The optional native tests run only through the pinned Mesa/bubblewrap harness.
"""
import argparse
import ast
import hashlib
import itertools
import json
import os
from pathlib import Path, PurePosixPath
import re
import resource
import shutil
import subprocess
import sys
import tarfile
import tempfile

ARCHIVE_SHA = "f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56"
HARNESS_REV = "9242c42197bdd275aa59122a9cf7ddf876145244"
BOOTSTRAP = "scripts/patch_wpe_egl_bootstrap.py"
BOOTSTRAP_TEST = "scripts/test_patch_wpe_egl_bootstrap.py"
# Exact immutable controls; new candidates must supply a reviewed count.
PATCHER_TEST_COUNTS = {
    "7640e0a9db633fc1f0aed4c6787cfe29550b7fc7": 18,
    "4839e9291af09285dbe4403804125c00aecc8ec8": 21,
    "8ea2a31e363b9a1dc174a4cec609b734f9fc7be9": 21,
}
PROFILE = "scripts/wpe-source-profile.sh"
PRODUCER = "scripts/ci-build-nurabrowser-wpe-musl.sh"
PATCH_DIR = "patches/wpewebkit-2.54.2"
PATCHES = (
    "0001-acceleratedsurface-depth-only-fallback.patch",
    "0002-gstreamer-live-seekable-range.patch",
    "0003-jsc-reenable-armv7-baseline-jit.patch",
    "0004-texturemapper-repaint-discriminator.patch",
)
OPTIONS = "Source/JavaScriptCore/runtime/Options.h"
GL_CONTEXT = "Source/WebCore/platform/graphics/egl/GLContext.cpp"
GPU_PROCESS = "Source/WebKit/GPUProcess/glib/GPUProcessGLib.cpp"
PROFILE_FLAGS = ("CI_WPE_DEPTH_PATCH", "CI_WPE_LIVE_PATCH", "CI_WPE_BASELINE_JIT")
HARNESS_DIR = "docs/upstream/webkit"
HARNESS_FILES = (
    "test-egl-config.py", "test-egl-display.py", "test-wayland-feedback.py",
    "test-extension-token-matching.py", "test-gbm-platform-negotiation.py",
    "test-gstgl-wrapper.py", "test-gstgl-native-software.py",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def command(args, *, env=None, cwd=None, timeout=90):
    return subprocess.run(
        [str(arg) for arg in args], cwd=cwd, env=env, timeout=timeout,
        capture_output=True, text=True, check=False,
    )


def checked(args, **kw):
    result = command(args, **kw)
    require(result.returncode == 0,
            f"command failed ({result.returncode}): {args[0]}: {result.stderr[-3000:]}")
    return result.stdout.strip()


def resolve(repo, revision):
    return checked(["git", "-C", repo, "rev-parse", "--verify", "--end-of-options",
                    revision + "^{commit}"])


def materialize(repo, revision, path, dest):
    # Git object data, not the dirty checkout. No network or branch mutation.
    result = subprocess.run(["git", "-C", str(repo), "show", f"{revision}:{path}"],
                            capture_output=True, check=True, timeout=30)
    require(len(result.stdout) <= 2 * 1024 * 1024, f"oversized Git input: {path}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(result.stdout)


def source_path(path):
    p = PurePosixPath(path)
    require(p.parts and p.parts[0] == "Source" and len(p.parts) > 1
            and ".." not in p.parts and str(p) == path,
            f"invalid upstream source path: {path}")
    return path


def extract_selected(archive, wanted, dest):
    wanted = {source_path(p) for p in wanted}
    seen = set()
    total = 0
    with tarfile.open(archive, "r|xz") as tar:
        for member in tar:
            prefix = "wpewebkit-2.54.2/"
            if not member.name.startswith(prefix):
                continue
            path = member.name[len(prefix):]
            if path not in wanted:
                continue
            require(path not in seen and member.isfile(),
                    f"duplicate/nonregular upstream member: {path}")
            total += member.size
            require(0 <= member.size <= 16 * 1024 * 1024 and total <= 64 * 1024 * 1024,
                    "selected upstream members exceed bounded extraction budget")
            target = dest / path
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(member) as src, target.open("xb") as out:
                shutil.copyfileobj(src, out)
            seen.add(path)
    require(seen == wanted, f"missing upstream members: {sorted(wanted - seen)}")


def snapshot(root):
    return {str(p.relative_to(root)): sha(p) for p in root.rglob("*") if p.is_file()}


def bootstrap_paths(script):
    return {
        source_path(node.args[0].value)
        for node in ast.walk(ast.parse(script.read_text()))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
        and node.func.id == "Path" and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
        and node.args[0].value.startswith("Source/")
    }


def replace_once(text, old, new):
    require(text.count(old) == 1, f"pinned harness adapter drift: {old[:80]}")
    return text.replace(old, new, 1)


def release_gbm_harness(text):
    """Adapt only the mock class shell and expected pre-existing return-null policy.

    The factory and extension matcher are still extracted from actual generated
    release C++. This tests the reintegration negotiation, not a proof of
    renderer admission, pbuffer lifetime, or fallback safety. Those separate
    lanes may change the policy and require an explicit harness revision.
    """
    edits = (
        ("#define ASSERT(x)", "#define USE(x) 1\n#define ASSERT(x)"),
        ("#define eglQueryString query",
         "static EGLContext nativeContext=reinterpret_cast<EGLContext>(2);\n"
         "static EGLDisplay nativeDisplay=reinterpret_cast<EGLDisplay>(1);\n"
         "#define eglGetCurrentContext() nativeContext\n"
         "#define eglGetCurrentDisplay() nativeDisplay\n#define eglQueryString query"),
        ("struct GLContext {\n",
         "struct GLContext {\n"
         "    static GLContext* current() { static GLContext context; return &context; }\n"
         "    EGLContext platformContext() const { return nativeContext; }\n"
         "    struct ScopedGLContextCurrent { explicit ScopedGLContextCurrent(GLContext&) {} };\n"),
        ("struct GLDisplay {\n",
         "struct GLDisplay {\n"
         "    bool isSoftwareRendered() const { return false; }\n"
         "    EGLDisplay eglDisplay() const { return nativeDisplay; }\n"),
        ("struct PlatformDisplayGBM {\n",
         "struct PlatformDisplayGBM {\n"
         "    GLContext* sharingGLContext() { return GLContext::current(); }\n"
         "    GLDisplay& glDisplay() { return *gl; }\n"),
    )
    for old, new in edits:
        text = replace_once(text, old, new)
    require(text.count("expectedTerminal=true;") == 5, "GBM expected-policy adapter drift")
    return text.replace("expectedTerminal=true;", "expectedTerminal=false;")


# The previous verifier covered the pre-join source contract. Adapt only
# mock boundaries and expected lifetime semantics for the exact joined
# producer, not any generated production method bodies.
JOINED_BOOTSTRAP_SHA = "422fa36d752f2c253c6f4f6b3fdd46dcc25ac9c546bd22cb8ce89399df14fe90"
JOINED_NATIVE_HARNESS_REV = "ceb7be48b4de469416ea9e513ccffb79490ab404"
JOINED_NATIVE_HARNESS = "docs/qualification/wpe-downstream-pbuffer/test-gstgl-scope-replay.py"


def joined_display_harness(text):
    text = replace_once(text, "#define eglMakeCurrent trackedCurrent",
        """#define eglMakeCurrent trackedCurrent
static EGLDisplay trackedCurrentDisplay() {
    if (mode == "software") return eglGetCurrentDisplay();
    if (mode == "current-display") return reinterpret_cast<EGLDisplay>(1);
    if (mode == "foreign-display") return reinterpret_cast<EGLDisplay>(2);
    return EGL_NO_DISPLAY;
}
#define eglGetCurrentDisplay trackedCurrentDisplay""")
    text = replace_once(text, "terminateCalls == 1 && unbindCalls == 1;",
        'terminateCalls == 1 && unbindCalls == unsigned(mode == "current-display");')
    return replace_once(text, 'cases = ["no-display", "initial-failure", "version14", "version15"]',
        'cases = ["no-display", "initial-failure", "version14", "version15", '
        '"current-display", "foreign-display"]')


def joined_gbm_harness(text):
    text = release_gbm_harness(text)
    text = replace_once(text,
        "static EGLContext nativeContext=reinterpret_cast<EGLContext>(2);",
        "static EGLContext nativeContext=EGL_NO_CONTEXT;")
    text = replace_once(text,
        "static EGLDisplay nativeDisplay=reinterpret_cast<EGLDisplay>(1);",
        """static EGLDisplay nativeDisplay=EGL_NO_DISPLAY;
#define GL_RENDERER 0x1F01
static const unsigned char* glGetString(unsigned name) {
    assert(name==GL_RENDERER && nativeContext==reinterpret_cast<EGLContext>(2)
        && nativeDisplay==reinterpret_cast<EGLDisplay>(1));
    return reinterpret_cast<const unsigned char*>("Tegra");
}""")
    text = replace_once(text,
        "    EGLContext platformContext() const { return nativeContext; }\n"
        "    struct ScopedGLContextCurrent { explicit ScopedGLContextCurrent(GLContext&) {} };",
        """    static GLContext* currentContext() { return nativeContext ? current() : nullptr; }
    EGLContext platformContext() const { return reinterpret_cast<EGLContext>(2); }
    struct ScopedGLContextCurrent {
        EGLContext oldContext=nativeContext;
        EGLDisplay oldDisplay=nativeDisplay;
        explicit ScopedGLContextCurrent(GLContext& context) {
            nativeContext=context.platformContext();
            nativeDisplay=reinterpret_cast<EGLDisplay>(1);
        }
        ~ScopedGLContextCurrent() { nativeContext=oldContext; nativeDisplay=oldDisplay; }
    };""")
    text = replace_once(text,
        "    EGLDisplay eglDisplay() const { return nativeDisplay; }",
        "    EGLDisplay eglDisplay() const { return reinterpret_cast<EGLDisplay>(1); }\n"
        "    void terminate() {}")
    return replace_once(text,
        "    GLDisplay& glDisplay() { return *gl; }",
        "    GLDisplay& glDisplay() { return *gl; }\n    void clearGLContexts() {}")


def joined_gstgl_harness(text, header):
    start = header.index("private:\n    struct ScopedContextState")
    end = header.index("private:\n    static EGLContext createEGLContext", start)
    declaration = header[start:end]
    require("void restore(GLContext&);" in declaration
            and "bool m_didMakeCurrent;" in declaration, "joined scope header drift")
    text = replace_once(text,
        'scope=s[s.index("GLContext::ScopedGLContextCurrent::ScopedGLContextCurrent("):'
        's.index("#if ENABLE(MEDIA_TELEMETRY)",s.index("GLContext::ScopedGLContextCurrent::ScopedGLContextCurrent("))]',
        'start=s.index("GLContext::ScopedContextState::ScopedContextState()")\n'
        'scope=s[start:s.index("#if ENABLE(MEDIA_TELEMETRY)",start)]')
    old = """    class ScopedGLContextCurrent {
        struct {GLContext* glContext=nullptr;EGLDisplay display=nullptr;EGLContext context=nullptr;EGLSurface readSurface=nullptr,drawSurface=nullptr;} m_previous;
        GLContext& m_context;
    public:
        explicit ScopedGLContextCurrent(GLContext&);
        ~ScopedGLContextCurrent();
    };"""
    text = replace_once(text, old, declaration)
    # A stale logical tracker no longer vetoes a valid rebind. Preserve the
    # external native binding and clear the stale tracker. Separately inject
    # an actual native bind that lies about success: wrapping must reject it.
    text = replace_once(text,
        'mode=="tracked-other" || mode=="cached-active";',
        'mode=="tracked-other" || mode=="cached-active" || mode=="wrong-display";')
    text = replace_once(text,
        'if(mode=="bind-fail" || mode=="wrong-display" || mode=="zero-handle" || mode=="active-gst")',
        'if(mode=="bind-fail" || mode=="wrong-display-after-bind" || mode=="zero-handle" || mode=="active-gst")')
    text = replace_once(text,
        'currentDisplay=c?d:EGL_NO_DISPLAY; currentContext=c;readSurface=read;drawSurface=draw;return EGL_TRUE;',
        'currentDisplay=c?d:EGL_NO_DISPLAY; currentContext=c;readSurface=read;drawSurface=draw;\n'
        '    if(c==expectedContext && mode=="wrong-display-after-bind")currentDisplay=foreignDisplay;\n'
        '    return EGL_TRUE;')
    text = replace_once(text,
        'if(first)pass &= reinterpret_cast<Wrapped*>(first)->filled && !reinterpret_cast<Wrapped*>(first)->active;',
        'if(first)pass &= reinterpret_cast<Wrapped*>(first)->filled && !reinterpret_cast<Wrapped*>(first)->active;\n'
        '    if(mode=="wrong-display")pass &= makeCalls>=2 && GLContextWrapper::tracked==nullptr;')
    text = replace_once(text,
        '"bind-fail","wrong-display","wrapper-null",',
        '"bind-fail","wrong-display","wrong-display-after-bind","wrapper-null",')
    return replace_once(text, "#include <EGL/egl.h>",
        "#define WTF_MAKE_NONCOPYABLE(x)\n#define RELEASE_LOG_INFO(...) ((void)0)\n#include <EGL/egl.h>")


def run_profiles(inputs, base, patch_paths, work, env):
    pristine = snapshot(base)
    results = []
    for bits in itertools.product("01", repeat=3):
        root = work / ("profile-" + "".join(bits))
        shutil.copytree(base, root)
        profile_env = dict(env, **dict(zip(PROFILE_FLAGS, bits)))
        args = ["sh", inputs / PROFILE]
        plan = checked([*args, "plan", inputs], env=profile_env)
        applied = checked([*args, "apply", inputs, root], env=profile_env)
        require(plan == applied, f"profile plan differs from applied receipt: {bits}")
        after = snapshot(root)
        changed = {p for p in pristine.keys() | after.keys() if pristine.get(p) != after.get(p)}
        expected = set().union(*(paths for bit, paths in zip((*bits, "1"), patch_paths) if bit == "1"))
        require(changed == expected, f"profile {bits}: changed paths differ: {changed ^ expected}")
        require(after[OPTIONS] == pristine[OPTIONS], "runtime JIT default changed")
        compositor = (root / next(iter(patch_paths[-1]))).read_text()
        for token in ("WEBKIT_SL101_FULL_SOURCE_REPAINT", "WEBKIT_SL101_FULL_PLATFORM_DAMAGE",
                      "if (forceFullSourceRepaint || drawsOverlay())",
                      "if (forceFullPlatformDamage)\n        m_surface->setFrameDamageForPlatformOnly"):
            require(token in compositor, f"diagnostic repaint contract missing: {token}")
        again = command([*args, "apply", inputs, root], env=profile_env)
        require(again.returncode != 0 and snapshot(root) == after,
                f"profile reapplication accepted or changed source: {bits}")
        results.append({"profile": "".join(bits), "patches": plan.splitlines(),
                        "changed_files": sorted(changed), "reapply_rejected": True})
        shutil.rmtree(root)  # Only this invocation's private scratch tree.
    return results


def test_result(name, args, expected, *, env, cwd, native=False):
    result = command(args, env=env, cwd=cwd, timeout=120)
    output = result.stdout + result.stderr
    # Require the known case count, not just exit zero.
    marker = re.search(r"(?m)^" + re.escape(expected) + r"(?: native software cases)? passed(?:; 0 skipped)?\s*$", output)
    status = "pass" if result.returncode == 0 and marker else "fail"
    if native and result.returncode == 77:
        status = "skip"
    return {"name": name, "status": status, "exit": result.returncode,
            "expected": expected, "output": output[-24000:]}



def expected_patcher_tests(candidate, supplied=None):
    pinned = PATCHER_TEST_COUNTS.get(candidate)
    if supplied is not None:
        require(type(supplied) is int and supplied > 0,
                "expected patcher test count must be a positive integer")
        require(pinned is None or supplied == pinned,
                "expected patcher test count disagrees with pinned candidate")
    expected = pinned if pinned is not None else supplied
    require(expected is not None, "unknown candidate: --expected-patcher-tests required")
    return expected


def patcher_unittest_result(result, expected):
    # Default unittest text runner writes its report to stderr. Accept only
    # a complete, unambiguous report: one success dot per executed test,
    # exact count, timing, and bare OK. Skips, expected failures, duplicate
    # reports, extra stdout, and truncated reports are not qualification.
    require(type(expected) is int and expected > 0, "invalid expected test count")
    report = re.fullmatch(
        r"(\.+)\n-{70}\nRan ([1-9][0-9]*) (test|tests) in [0-9]+\.[0-9]+s\n\nOK\n",
        result.stderr,
    )
    passed = (result.returncode == 0 and not result.stdout and report is not None
              and len(report[1]) == expected and report[2] == str(expected)
              and report[3] == ("test" if expected == 1 else "tests"))
    return {"name": "patcher-unittests", "status": "pass" if passed else "fail",
            "exit": result.returncode, "expected": f"{expected}/{expected}",
            "output": result.stdout + result.stderr}


def gpu_process_control(base, work, env):
    """Independent review's exact GPUProcess body test; simulated factories."""
    source = (base / GPU_PROCESS).read_text()
    start = source.index("void GPUProcess::platformInitializeGPUProcess(")
    body = source[start:source.index("void GPUProcess::stopRunLoop()", start)]
    prefix = r'''
#include <memory>
#include <cassert>
#include <iostream>
#include <string>
#define USE(x) USE_##x
#define UNUSED_PARAM(x) (void)(x)
#define WTFLogAlways(...) ((void)0)
struct Terminal {};
#define CRASH() throw Terminal{}
namespace WTF { using std::move; }
static bool devicePresent, gbmSuccess, surfSuccess;
static int initCalls, gbmCalls, surfCalls, installs, displayID;
struct GPUProcessCreationParameters { int drmDevice=1; };
namespace WebCore {
struct Device { int device(){return 1;} };
struct DRMDeviceManager {
 enum class NodeType {Render};
 static DRMDeviceManager& singleton(){static DRMDeviceManager m;return m;}
 void initializeMainDevice(int){++initCalls;}
 std::unique_ptr<Device> mainGBMDevice(NodeType){return devicePresent?std::make_unique<Device>():nullptr;}
};
struct PlatformDisplay {
 int id; explicit PlatformDisplay(int id):id(id){}
 static void setSharedDisplay(std::unique_ptr<PlatformDisplay> p) {
 ++installs; displayID=p?p->id:-1;
 }
};
struct PlatformDisplayGBM {
 static std::unique_ptr<PlatformDisplay> create(int){++gbmCalls;return gbmSuccess?std::make_unique<PlatformDisplay>(1):nullptr;}
};
struct PlatformDisplaySurfaceless {
 static std::unique_ptr<PlatformDisplay> create(){++surfCalls;return surfSuccess?std::make_unique<PlatformDisplay>(2):nullptr;}
};
}
struct GPUProcess { void platformInitializeGPUProcess(GPUProcessCreationParameters&); };
'''
    suffix = r'''

int main(){
 unsigned passed=0,total=0;
 for(int n=0;n<8;n++){
 devicePresent=n&1;gbmSuccess=n&2;surfSuccess=n&4;
 initCalls=gbmCalls=surfCalls=installs=displayID=0;
 bool terminal=false;GPUProcess p;GPUProcessCreationParameters params;
 try{p.platformInitializeGPUProcess(params);}catch(Terminal&){terminal=true;}
 bool useGBM=USE_GBM&&devicePresent&&gbmSuccess;
 int want=useGBM?1:surfSuccess?2:0;
 bool pass=displayID==want&&installs==bool(want)&&terminal==!want
  &&initCalls==USE_GBM&&gbmCalls==(USE_GBM&&devicePresent)&&surfCalls==!useGBM;
 std::cout<<"gbm="<<USE_GBM<<" case="<<n<<" installed="<<displayID<<" terminal="<<terminal<<" "<<(pass?"PASS":"FAIL")<<"\n";
 passed+=pass;total++;
 }
 std::cout<<passed<<"/"<<total<<"\n";return passed==total?0:1;
}
'''
    cpp = work / "gpu-process-control.cpp"
    cpp.write_text(prefix + body + suffix)
    modes = []
    for mode in (0, 1):
        binary = work / f"gpu-process-{mode}"
        compile_result = command([env.get("CXX", "c++"), "-std=c++20", "-O0",
                                  f"-DUSE_GBM={mode}", cpp, "-o", binary],
                                 env=env, cwd=work)
        if compile_result.returncode:
            modes.append({"gbm": mode, "status": "fail", "exit": compile_result.returncode,
                          "output": compile_result.stdout + compile_result.stderr})
            continue
        run = command([binary], env=env, cwd=work, timeout=10)
        output = run.stdout + run.stderr
        modes.append({"gbm": mode,
                      "status": "pass" if run.returncode == 0 and re.search(r"(?m)^8/8$", output) else "fail",
                      "exit": run.returncode, "output": output})
    status = "pass" if all(m["status"] == "pass" for m in modes) else "fail"
    return {"name": "gpu-process-nullable-display", "status": status,
            "exit": 0 if status == "pass" else 1, "expected": "16/16",
            "body_sha256": hashlib.sha256(body.encode()).hexdigest(), "modes": modes,
            "output": "\n".join(m["output"] for m in modes)}


def verify(repo, candidate, archive, native=False, *, expected_tests=None, joined=False):
    require(sha(archive) == ARCHIVE_SHA, "wrong upstream archive SHA256")
    candidate = resolve(repo, candidate)
    expected_tests = expected_patcher_tests(candidate, expected_tests)
    harness_revision = resolve(repo, HARNESS_REV)
    require(harness_revision == HARNESS_REV, "wrong harness revision")
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    with tempfile.TemporaryDirectory(prefix="wpe-release-regression-") as tmp:
        work = Path(tmp)
        inputs = work / "inputs"
        harnesses = work / "harnesses"
        for path in (BOOTSTRAP, BOOTSTRAP_TEST, PROFILE, PRODUCER,
                     *(f"{PATCH_DIR}/{p}" for p in PATCHES)):
            materialize(repo, candidate, path, inputs / path)
        for name in HARNESS_FILES:
            materialize(repo, harness_revision, f"{HARNESS_DIR}/{name}", harnesses / name)
        if joined:
            require(sha(inputs / BOOTSTRAP) == JOINED_BOOTSTRAP_SHA,
                    "joined adapter requires the reviewed graphics producer bytes")
        patch_paths = [{source_path(p) for p in re.findall(
            r"^--- a/(Source/\S+)$", (inputs / PATCH_DIR / name).read_text(), re.M)}
            for name in PATCHES]
        require(all(patch_paths) and len(patch_paths[-1]) == 1, "unexpected profile patch layout")
        paths = bootstrap_paths(inputs / BOOTSTRAP)
        require(bool(paths), "no bootstrap source paths")
        wanted = set.union(paths, *patch_paths, {OPTIONS, GPU_PROCESS})
        base = work / "generated"
        extract_selected(archive, wanted, base)
        env = {k: v for k, v in os.environ.items()
               if k not in (*PROFILE_FLAGS, "PYTHONOPTIMIZE", "PYTHONPATH")}
        env.update(PYTHONDONTWRITEBYTECODE="1", TMPDIR=str(work))
        if native:
            # Do not accept a caller's arbitrary ICD override. The pinned
            # software harness itself validates this manifest and isolates /dev.
            env["MESA_EGL_ICD"] = "/usr/share/glvnd/egl_vendor.d/50_mesa.json"
        py = sys.executable
        tests = []
        unit = command([py, "-m", "unittest", "discover", "-s", inputs / "scripts",
                        "-p", Path(BOOTSTRAP_TEST).name], env=env, cwd=work)
        tests.append(patcher_unittest_result(unit, expected_tests))
        require("jitEnabledByDefault() { return isAddress64Bit(); }" in (base / OPTIONS).read_text(),
                "unexpected pristine runtime JIT default")
        # A late source drift must fail before any file is modified.
        drift = work / "drift"
        shutil.copytree(base, drift)
        drift_path = drift / sorted(paths)[-1]
        drift_path.write_text("deliberately incorrect source\n")
        drift_before = snapshot(drift)
        rejected = command([py, inputs / BOOTSTRAP, drift], env=env)
        require(rejected.returncode != 0 and snapshot(drift) == drift_before,
                "bootstrap source-drift negative control did not fail atomically")
        pristine = snapshot(base)
        require(checked([py, inputs / BOOTSTRAP, base], env=env) == "WPE_EGL_PATCH=APPLIED",
                "bootstrap did not report applied")
        generated = snapshot(base)
        require(generated != pristine, "bootstrap did not change source")
        require(checked([py, inputs / BOOTSTRAP, base], env=env) == "WPE_EGL_PATCH=ALREADY_APPLIED"
                and snapshot(base) == generated, "bootstrap reapplication changed bytes")
        profiles = run_profiles(inputs, base, patch_paths, work, env)
        gbm = harnesses / "test-release-gbm-negotiation.py"
        gbm_source = (harnesses / "test-gbm-platform-negotiation.py").read_text()
        gbm.write_text((joined_gbm_harness if joined else release_gbm_harness)(gbm_source))
        if joined:
            for filename, adapter in (
                ("test-egl-display.py", joined_display_harness),
                ("test-gstgl-wrapper.py", lambda text: joined_gstgl_harness(
                    text, (base / GL_CONTEXT).with_suffix(".h").read_text())),
            ):
                p = harnesses / filename
                p.write_text(adapter(p.read_text()))
        specs = [
            ("egl-config", "test-egl-config.py", [base / GL_CONTEXT], "10/10"),
            ("egl-display", "test-egl-display.py", [base], "6/6" if joined else "4/4"),
            ("wayland-direct", "test-wayland-feedback.py", [base], "9/9"),
            ("wayland-wire", "test-wayland-feedback.py", [base, "--wire"], "4/4"),
            ("extension-tokens", "test-extension-token-matching.py", [base], "14/14"),
            ("gbm-negotiation", gbm.name, [base, "--token-boundary"], "15/15"),
            ("gstgl-wrapper", "test-gstgl-wrapper.py", [base], "17/17" if joined else "16/16"),
        ]
        for name, file, args, expected in specs:
            tests.append(test_result(name, [py, harnesses / file, *args], expected, env=env, cwd=work))
        tests.append(gpu_process_control(base, work, env))
        if native:
            native_harness = harnesses / "test-gstgl-native-software.py"
            if joined:
                native_harness = harnesses / "test-gstgl-scope-replay.py"
                materialize(repo, JOINED_NATIVE_HARNESS_REV, JOINED_NATIVE_HARNESS, native_harness)
            for name, args in (("gstgl-native-direct", [base]), ("gstgl-native-epoxy", [base, "--epoxy"])):
                tests.append(test_result(name, [py, native_harness, *args],
                                         "3/3", env=env, cwd=work, native=True))
        else:
            tests.append({"name": "native-software", "status": "not_requested"})
        failed = any(t["status"] == "fail" for t in tests)
        skipped = any(t["status"] == "skip" for t in tests)
        return {
            "candidate": candidate, "archive_sha256": ARCHIVE_SHA,
            "harness_revision": harness_revision, "input_sha256": snapshot(inputs),
            "harness_sha256": snapshot(harnesses), "archive_members_checked": len(wanted),
            "bootstrap_source_drift_rejected": True, "bootstrap_idempotent": True,
            "generated_sha256": generated, "profiles": profiles, "tests": tests,
            "native_software_requested": native, "joined_adapter": joined,
            "qualification": "FAILED" if failed else "INCOMPLETE" if skipped else
                             "SOURCE_AND_SOFTWARE_CONTROLS_ONLY" if native else "SOURCE_CONTROLS_ONLY",
            "native_webkit_build": False, "armv7_runtime_qualified": False, "deployment_qualified": False,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    parser.add_argument("--candidate", required=True, help="Local Git commit or ref")
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--expected-patcher-tests", type=int,
                        help="Reviewed exact test count; required for unpinned candidates")
    parser.add_argument("--joined", action="store_true", help="Exact reviewed downstream graphics join contract")
    parser.add_argument("--native-software", action="store_true",
                        help="Also execute explicitly isolated Mesa/GstGL controls")
    args = parser.parse_args()
    try:
        result = verify(args.repo.resolve(), args.candidate, args.archive.resolve(),
                        args.native_software, expected_tests=args.expected_patcher_tests, joined=args.joined)
    except (ValueError, OSError, subprocess.SubprocessError, tarfile.TarError) as error:
        print(json.dumps({"qualification": "FAILED", "error": str(error)}, indent=2))
        return 1
    print(json.dumps(result, indent=2))
    return 1 if result["qualification"] == "FAILED" else 2 if result["qualification"] == "INCOMPLETE" else 0


if __name__ == "__main__":
    sys.exit(main())
