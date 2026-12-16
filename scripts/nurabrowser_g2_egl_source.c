/* Isolated GLES2 source-FBO oracle: no window/session mutation, no NEON. */
#define _POSIX_C_SOURCE 200809L
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static double seconds(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1000000000.0;
}

int main(int argc, char **argv) {
    const int black = argc > 1 && strcmp(argv[1], "--black") == 0;
    PFNEGLGETPLATFORMDISPLAYEXTPROC platform =
        (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    EGLDisplay display = EGL_NO_DISPLAY;
#ifdef EGL_PLATFORM_SURFACELESS_MESA
    if (platform) display = platform(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
#endif
    if (display == EGL_NO_DISPLAY) display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint major, minor, count;
    EGLConfig config;
    const EGLint attrs[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT, EGL_RED_SIZE, 8,
        EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE};
    const EGLint pbuf[] = {EGL_WIDTH, 64, EGL_HEIGHT, 64, EGL_NONE};
    const EGLint context_attrs[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
    if (!eglInitialize(display, &major, &minor) ||
        !eglChooseConfig(display, attrs, &config, 1, &count) || !count) {
        fprintf(stderr, "egl initialization/config failed: 0x%x\n", eglGetError());
        return 2;
    }
    eglBindAPI(EGL_OPENGL_ES_API);
    EGLSurface surface = eglCreatePbufferSurface(display, config, pbuf);
    EGLContext ctx = eglCreateContext(display, config, EGL_NO_CONTEXT, context_attrs);
    if (surface == EGL_NO_SURFACE || ctx == EGL_NO_CONTEXT ||
        !eglMakeCurrent(display, surface, surface, ctx)) {
        fprintf(stderr, "egl context failed: 0x%x\n", eglGetError());
        return 3;
    }
    const char *vendor = (const char *)glGetString(GL_VENDOR);
    const char *renderer = (const char *)glGetString(GL_RENDERER);
    fprintf(stderr, "EGL_VENDOR=%s GL_VENDOR=%s GL_RENDERER=%s\n",
        eglQueryString(display, EGL_VENDOR), vendor, renderer);
    /* Explicit offscreen source FBO, not the EGL window/default framebuffer. */
    GLuint fbo = 0, color = 0;
    glGenFramebuffers(1, &fbo);
    glGenRenderbuffers(1, &color);
    glBindRenderbuffer(GL_RENDERBUFFER, color);
    glRenderbufferStorage(GL_RENDERBUFFER, GL_RGBA4, 64, 64);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
        GL_RENDERBUFFER, color);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE) {
        fprintf(stderr, "source FBO incomplete\n");
        return 5;
    }
    unsigned char pixels[64 * 64 * 4];
    double start = seconds();
    for (int i = 0; i < 72; i++) {
        double target = start + i / 24.0;
        struct timespec delay;
        while (seconds() < target) {
            double remain = target - seconds();
            delay.tv_sec = 0;
            delay.tv_nsec = (long)(remain * 1e9);
            if (delay.tv_nsec > 0) nanosleep(&delay, NULL);
        }
        glViewport(0, 0, 64, 64);
        float red = black ? 0 : (i % 3 == 0 ? 1.0f : 0.0f);
        float green = black ? 0 : (i % 3 == 1 ? 1.0f : 0.0f);
        float blue = black ? 0 : (i % 3 == 2 ? 1.0f : 0.0f);
        glClearColor(red, green, blue, 1.0f);
        glClear(GL_COLOR_BUFFER_BIT);
        glFinish();
        glReadPixels(0, 0, 64, 64, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
        GLenum error = glGetError();
        int nonblack = 0;
        unsigned long hash = 2166136261UL;
        for (size_t j = 0; j < sizeof pixels; j += 4) {
            nonblack += pixels[j] || pixels[j + 1] || pixels[j + 2];
            for (int k = 0; k < 3; k++) hash = (hash ^ pixels[j + k]) * 16777619UL & 0xffffffffUL;
        }
        printf("{\"frame\":%d,\"monotonic_seconds\":%.9f,\"nonblack_pixels\":%d,\"fnv32\":\"%08lx\",\"gl_error\":%u}\n",
            i, seconds(), nonblack, hash, error);
        fflush(stdout);
        if (error) return 4;
    }
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glDeleteFramebuffers(1, &fbo);
    glDeleteRenderbuffers(1, &color);
    eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(display, ctx);
    eglDestroySurface(display, surface);
    eglTerminate(display);
    return 0;
}
