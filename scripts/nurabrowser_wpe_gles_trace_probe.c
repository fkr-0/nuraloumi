/* Private, opt-in GLES2 command and framebuffer ROI discriminator.
 * This sees a GL call only when a process actually loads this interposer;
 * no correlation with the media GstGL FBO is implied by a generic call.
 */
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <GLES2/gl2.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

static __thread int busy;
static int events;
static int samples;

static void emit(const char *operation, int sample) {
    if (busy || !getenv("NURA_GLES_TRACE_LOG")) return;
    busy = 1;
    int seq = __sync_add_and_fetch(&events, 1);
    if (seq > 96) { busy = 0; return; }
    EGLContext ctx = eglGetCurrentContext();
    GLint fbo = -1;
    GLint vp[4] = {0, 0, 0, 0};
    const char *renderer = "";
    int nonblack = -1;
    uint32_t hash = 2166136261U;
    if (ctx != EGL_NO_CONTEXT) {
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &fbo);
        glGetIntegerv(GL_VIEWPORT, vp);
        const GLubyte *r = glGetString(GL_RENDERER);
        if (r) renderer = (const char *)r;
        int sn = __sync_fetch_and_add(&samples, sample != 0);
        if (sample && sn < 12 && vp[2] >= 64 && vp[3] >= 64) {
            GLubyte pixels[64 * 64 * 4];
            GLint x = vp[0] + (vp[2] - 64) / 2;
            GLint y = vp[1] + (vp[3] - 64) / 2;
            /* An extra readback is intentional and permitted only in
             * disposable private diagnostic runs. */
            glReadPixels(x, y, 64, 64, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
            nonblack = 0;
            for (size_t i = 0; i < sizeof(pixels); i += 4) {
                for (int j = 0; j < 4; ++j) {
                    hash ^= pixels[i + (size_t)j];
                    hash *= 16777619U;
                }
                if (pixels[i] || pixels[i + 1] || pixels[i + 2]) ++nonblack;
            }
        }
    }
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    char line[400];
    int len = snprintf(line, sizeof(line),
        "{\"pid\":%ld,\"seq\":%d,\"ns\":%lld,\"op\":\"%s\","
        "\"ctx\":%d,\"fbo\":%d,\"viewport\":[%d,%d,%d,%d],"
        "\"renderer\":\"%.48s\",\"nonblack\":%d,\"hash\":%u}\n",
        (long)getpid(), seq, (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec,
        operation, ctx != EGL_NO_CONTEXT, fbo, vp[0], vp[1], vp[2], vp[3],
        renderer, nonblack, hash);
    if (len > 0 && (size_t)len < sizeof(line)) {
        int fd = open(getenv("NURA_GLES_TRACE_LOG"), O_WRONLY | O_CREAT | O_APPEND | O_CLOEXEC, 0600);
        if (fd >= 0) { (void)write(fd, line, (size_t)len); close(fd); }
    }
    busy = 0;
}

void glClear(GLbitfield mask) {
    typedef void (*fn)(GLbitfield);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "glClear");
    if (real) real(mask);
    emit("clear", 0);
}

void glDrawArrays(GLenum mode, GLint first, GLsizei count) {
    typedef void (*fn)(GLenum, GLint, GLsizei);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "glDrawArrays");
    if (real) real(mode, first, count);
    emit("draw_arrays", 1);
}

void glDrawElements(GLenum mode, GLsizei count, GLenum type, const void *indices) {
    typedef void (*fn)(GLenum, GLsizei, GLenum, const void *);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "glDrawElements");
    if (real) real(mode, count, type, indices);
    emit("draw_elements", 1);
}

void glFlush(void) {
    typedef void (*fn)(void);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "glFlush");
    if (real) real();
    emit("flush", 1);
}

void glFinish(void) {
    typedef void (*fn)(void);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "glFinish");
    if (real) real();
    emit("finish", 1);
}

EGLBoolean eglMakeCurrent(EGLDisplay display, EGLSurface draw, EGLSurface read, EGLContext ctx) {
    typedef EGLBoolean (*fn)(EGLDisplay, EGLSurface, EGLSurface, EGLContext);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "eglMakeCurrent");
    EGLBoolean result = real ? real(display, draw, read, ctx) : EGL_FALSE;
    if (result && ctx != EGL_NO_CONTEXT) emit("make_current", 0);
    return result;
}

__eglMustCastToProperFunctionPointerType eglGetProcAddress(const char *name) {
    typedef __eglMustCastToProperFunctionPointerType (*fn)(const char *);
    static fn real;
    if (!real) real = (fn)dlsym(RTLD_NEXT, "eglGetProcAddress");
    if (name) {
        if (!strcmp(name, "glClear")) return (__eglMustCastToProperFunctionPointerType)glClear;
        if (!strcmp(name, "glDrawArrays")) return (__eglMustCastToProperFunctionPointerType)glDrawArrays;
        if (!strcmp(name, "glDrawElements")) return (__eglMustCastToProperFunctionPointerType)glDrawElements;
        if (!strcmp(name, "glFlush")) return (__eglMustCastToProperFunctionPointerType)glFlush;
        if (!strcmp(name, "glFinish")) return (__eglMustCastToProperFunctionPointerType)glFinish;
    }
    return real ? real(name) : NULL;
}
