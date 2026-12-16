/* Opt-in EGL swap-boundary probe. This is NOT proof of WPE/GstGL source FBO
 * ownership: only swap calls observed within the preloaded process are logged.
 * Compile: cc -shared -fPIC -O2 -Wall -Wextra -o swap-probe.so
 *          scripts/nurabrowser_wpe_swap_probe.c -ldl -pthread
 * Usage: NURA_SWAP_PROBE_LOG=/private/run/swap.jsonl LD_PRELOAD=./swap-probe.so ...
 * Do not preload into Sway or the active production session.
 */
#define _POSIX_C_SOURCE 200809L
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <pthread.h>
typedef void *EGLDisplay;
typedef void *EGLSurface;
typedef unsigned int EGLBoolean;
typedef unsigned int GLenum;
typedef int GLint;
typedef int GLsizei;
typedef unsigned char GLubyte;
typedef unsigned int GLuint;
#define GL_RGBA 0x1908
#define GL_UNSIGNED_BYTE 0x1401
#define GL_RENDERER 0x1F01
#define GL_VENDOR 0x1F00
#define GL_FRAMEBUFFER_BINDING 0x8CA6
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static unsigned long sequence;
static __thread int in_hook;
static void *resolve(const char *symbol) { return dlsym(RTLD_NEXT, symbol); }
EGLBoolean eglSwapBuffers(EGLDisplay display, EGLSurface surface)
{
    typedef EGLBoolean (*swap_fn)(EGLDisplay, EGLSurface);
    typedef void (*read_fn)(GLint, GLint, GLsizei, GLsizei, GLenum, GLenum, void *);
    typedef const GLubyte *(*string_fn)(GLenum);
    typedef void (*integer_fn)(GLenum, GLint *);
    static swap_fn real_swap;
    static read_fn read_pixels;
    static string_fn gl_string;
    static integer_fn gl_integer;
    if (!real_swap) real_swap = (swap_fn)resolve("eglSwapBuffers");
    if (!real_swap) return 0;
    if (in_hook++) { --in_hook; return real_swap(display, surface); }
    const char *path = getenv("NURA_SWAP_PROBE_LOG");
    if (path && *path) {
        if (!read_pixels) read_pixels = (read_fn)resolve("glReadPixels");
        if (!gl_string) gl_string = (string_fn)resolve("glGetString");
        if (!gl_integer) gl_integer = (integer_fn)resolve("glGetIntegerv");
        if (read_pixels && gl_string && gl_integer) {
            unsigned char pixel[4] = {0};
            GLint fbo = -1;
            gl_integer(GL_FRAMEBUFFER_BINDING, &fbo);
            read_pixels(0, 0, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel);
            struct timespec ts;
            clock_gettime(CLOCK_MONOTONIC, &ts);
            const char *renderer = (const char *)gl_string(GL_RENDERER);
            const char *vendor = (const char *)gl_string(GL_VENDOR);
            pthread_mutex_lock(&lock);
            FILE *file = fopen(path, "a");
            if (file) {
                fprintf(file, "{\"event\":\"eglSwapBuffers_pre\",\"pid\":%ld,\"seq\":%lu,\"monotonic_ns\":%lld,\"surface\":\"%p\",\"fbo\":%d,\"rgba\":[%u,%u,%u,%u],\"renderer\":\"%.100s\",\"vendor\":\"%.100s\"}\n",
                    (long)getpid(), ++sequence,
                    (long long)ts.tv_sec * 1000000000LL + ts.tv_nsec,
                    surface, fbo, pixel[0], pixel[1], pixel[2], pixel[3],
                    renderer ? renderer : "", vendor ? vendor : "");
                fclose(file);
            }
            pthread_mutex_unlock(&lock);
        }
    }
    EGLBoolean result = real_swap(display, surface);
    --in_hook;
    return result;
}
