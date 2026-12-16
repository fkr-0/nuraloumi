#!/usr/bin/env python3
"""Actual-source cross-lane startup guard and native/TLS identity control.

Compile inside the replay's isolated Docker container only. The GLContext
current() body and the factory's admission branch are copied verbatim; EGL
and wrapper identity are synthetic. This does not open a real EGL display.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1]) / "Source/WebCore/platform/graphics"
context = (root / "egl/GLContext.cpp").read_text()
factory = (root / "gbm/PlatformDisplayGBM.cpp").read_text()


def body(text, token):
    i = text.index(token)
    start = text.index("{", i)
    depth = 1
    for end in range(start + 1, len(text)):
        depth += (text[end] == "{") - (text[end] == "}")
        if not depth:
            return text[i:end + 1]
    raise ValueError(token)


current = body(context, "GLContext* GLContext::current()")
guard = body(factory, "if (eglGetCurrentContext() != EGL_NO_CONTEXT || ")
prefix = r'''
#include <iostream>
#include <memory>
#include <string>
using EGLContext = void*;
using EGLDisplay = void*;
constexpr EGLContext EGL_NO_CONTEXT = nullptr;
constexpr EGLDisplay EGL_NO_DISPLAY = nullptr;
static EGLContext nativeContext = nullptr;
static EGLDisplay nativeDisplay = nullptr;
EGLContext eglGetCurrentContext() { return nativeContext; }
EGLDisplay eglGetCurrentDisplay() { return nativeDisplay; }
#define WTFLogAlways(...) ((void)0)
struct GLContextWrapper {
    enum class Type { Native, Angle };
    virtual Type type() const = 0;
    static GLContextWrapper* tracked;
    static GLContextWrapper* currentContext() { return tracked; }
};
GLContextWrapper* GLContextWrapper::tracked = nullptr;
struct GLDisplay {
    EGLDisplay handle;
    EGLDisplay eglDisplay() const { return handle; }
};
struct GLContext : GLContextWrapper {
    std::shared_ptr<GLDisplay> m_display;
    EGLContext m_context;
    Type type() const override { return Type::Native; }
    static GLContext* current();
};
struct Angle : GLContextWrapper {
    Type type() const override { return Type::Angle; }
};
'''
suffix = r'''
int main() {
    int passed = 0, total = 0;
    GLContext native;
    native.m_context = reinterpret_cast<void*>(1);
    native.m_display = std::make_shared<GLDisplay>(GLDisplay{reinterpret_cast<void*>(2)});
    Angle angle;
    auto check = [&](const char* name, GLContextWrapper* tracker, EGLContext c, EGLDisplay d,
                     bool admit, bool expectNative) {
        GLContextWrapper::tracked = tracker;
        nativeContext = c;
        nativeDisplay = d;
        const bool ok = bool(startupAdmission()) == admit
            && bool(GLContext::current()) == expectNative
            && GLContextWrapper::tracked == tracker
            && nativeContext == c && nativeDisplay == d;
        std::cout << name << " " << (ok ? "PASS" : "FAIL") << "\n";
        ++total; passed += ok;
    };
    check("cold", nullptr, nullptr, nullptr, true, false);
    check("external-native", nullptr, native.m_context, native.m_display->handle, false, false);
    check("valid-native-tracker", &native, native.m_context, native.m_display->handle, false, true);
    check("stale-native-tracker", &native, nullptr, nullptr, false, false);
    check("logical-angle-tracker", &angle, nullptr, nullptr, false, false);
    std::cout << passed << "/" << total << " cross-lane startup cases passed\n";
    return passed != total;
}
'''
with tempfile.TemporaryDirectory(prefix="wpe-join-guard-") as tmp:
    source = Path(tmp) / "probe.cpp"
    executable = Path(tmp) / "probe"
    source.write_text(prefix + current + "\nvoid* startupAdmission() {\n" + guard
                      + "\nreturn reinterpret_cast<void*>(1);\n}\n" + suffix)
    subprocess.run([os.environ.get("CXX", "c++"), "-std=c++20", "-O0", str(source),
                    "-o", str(executable)], check=True, timeout=60)
    sys.exit(subprocess.run([str(executable)], timeout=5).returncode)
