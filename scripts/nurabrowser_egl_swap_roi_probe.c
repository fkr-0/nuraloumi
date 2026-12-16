/* Test-only EGL window source oracle, not a WebKit/GstGL FBO attestation.
 * Preload only into an owned Wayland EGL client. Records pre-swap source ROI.
 */
#define _GNU_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

typedef void *EGLDisplay;
typedef void *EGLSurface;
typedef unsigned int EGLBoolean;
typedef unsigned int GLenum;
typedef int GLint;
typedef int GLsizei;
typedef unsigned char GLubyte;
#define EGL_WIDTH 0x3057
#define EGL_HEIGHT 0x3056
#define GL_RGBA 0x1908
#define GL_UNSIGNED_BYTE 0x1401
#define GL_RENDERER 0x1f01
#define GL_VENDOR 0x1f00
#define GL_FRAMEBUFFER_BINDING 0x8ca6
#define GL_NO_ERROR 0

static __thread int in_swap;
static unsigned long seq;

EGLBoolean eglSwapBuffers(EGLDisplay display, EGLSurface surface)
{
    typedef EGLBoolean (*swap_fn)(EGLDisplay, EGLSurface);
    typedef EGLBoolean (*query_fn)(EGLDisplay, EGLSurface, int, GLint *);
    typedef void (*read_fn)(GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, void *);
    typedef void (*integer_fn)(GLenum, GLint *);
    typedef const GLubyte *(*string_fn)(GLenum);
    typedef GLenum (*error_fn)(void);
    typedef void (*finish_fn)(void);
    static swap_fn real_swap;
    static query_fn query_surface;
    static read_fn read_pixels;
    static integer_fn get_integer;
    static string_fn get_string;
    static error_fn get_error;
    static finish_fn finish;
    if (!real_swap) real_swap = (swap_fn)dlsym(RTLD_NEXT, "eglSwapBuffers");
    if (!real_swap) return 0;
    if (in_swap++) { --in_swap; return real_swap(display, surface); }
    const char *path = getenv("NURA_SWAP_ROI_LOG");
    if (path && *path) {
        if (!query_surface) query_surface = (query_fn)dlsym(RTLD_NEXT, "eglQuerySurface");
        if (!read_pixels) read_pixels = (read_fn)dlsym(RTLD_NEXT, "glReadPixels");
        if (!get_integer) get_integer = (integer_fn)dlsym(RTLD_NEXT, "glGetIntegerv");
        if (!get_string) get_string = (string_fn)dlsym(RTLD_NEXT, "glGetString");
        if (!get_error) get_error = (error_fn)dlsym(RTLD_NEXT, "glGetError");
        if (!finish) finish = (finish_fn)dlsym(RTLD_NEXT, "glFinish");
        if (query_surface && read_pixels && get_integer && get_string && get_error && finish) {
            GLint width = 0, height = 0, fbo = -1;
            query_surface(display, surface, EGL_WIDTH, &width);
            query_surface(display, surface, EGL_HEIGHT, &height);
            get_integer(GL_FRAMEBUFFER_BINDING, &fbo);
            if (width >= 64 && height >= 64) {
                GLubyte pixels[64 * 64 * 4] = {0};
                finish();
                read_pixels((width - 64) / 2, (height - 64) / 2, 64, 64,
                            GL_RGBA, GL_UNSIGNED_BYTE, pixels);
                GLenum error = get_error();
                unsigned nonblack = 0;
                uint32_t hash = UINT32_C(2166136261);
                for (size_t i = 0; i < sizeof pixels; i += 4) {
                    nonblack += (pixels[i] | pixels[i + 1] | pixels[i + 2]) != 0;
                    for (int c = 0; c < 3; ++c) {
                        hash = (hash ^ pixels[i + c]) * UINT32_C(16777619);
                    }
                }
                struct timespec ts;
                clock_gettime(CLOCK_MONOTONIC, &ts);
                const char *renderer = (const char *)get_string(GL_RENDERER);
                const char *vendor = (const char *)get_string(GL_VENDOR);
                FILE *f = fopen(path, "a");
                if (f) {
                    fprintf(f, "{\"event\":\"egl_pre_swap_roi\",\"pid\":%ld,\"seq\":%lu,\"monotonic_ns\":%lld,\"width\":%d,\"height\":%d,\"fbo\":%d,\"nonblack\":%u,\"fnv32\":\"%08x\",\"gl_error\":%u,\"renderer\":\"%.100s\",\"vendor\":\"%.100s\"}\n",
                            (long)getpid(), ++seq,
                            (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec,
                            width, height, fbo, nonblack, hash, error,
                            renderer ? renderer : "", vendor ? vendor : "");
                    fclose(f);
                }
            }
        }
    }
    EGLBoolean ok = real_swap(display, surface);
    --in_swap;
    return ok;
}
