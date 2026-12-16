/* Native Grate reproduction of WPE 2.54.2 RenderTargetTexture::create:
 * GL_RGBA glTexImage2D -> EGL_GL_TEXTURE_2D_KHR -> MESA DMA-BUF export.
 * The key A/B is exporting BEFORE vs AFTER framebuffer GL rendering.
 * Read-only control of an allocated DRM buffer; no Sway or release mutation.
 */
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <linux/dma-buf.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static unsigned count_nonblack(const uint8_t *p, size_t pitch, unsigned x0, unsigned y0)
{
    unsigned nonblack = 0;
    for (unsigned y = 0; y < 64; ++y)
        for (unsigned x = 0; x < 64; ++x) {
            const uint8_t *pixel = p + (size_t)(y0 + y) * pitch + (size_t)(x0 + x) * 4;
            nonblack += (pixel[0] | pixel[1] | pixel[2]) != 0;
        }
    return nonblack;
}

int main(int argc, char **argv)
{
    unsigned width = 1276, height = 748;
    int attach_depth = 1;
    const char *texture_mode = "rgba";
    GLenum internal_format = GL_RGBA, texture_format = GL_RGBA, texture_type = GL_UNSIGNED_BYTE;
    for (int i = 1; i < argc; ++i) {
        if (!strcmp(argv[i], "--small")) {
            width = 64;
            height = 64;
        } else if (!strcmp(argv[i], "--no-depth"))
            attach_depth = 0;
        else if (!strcmp(argv[i], "--rgba8")) {
            texture_mode = "rgba8";
            internal_format = GL_RGBA8_OES;
        } else if (!strcmp(argv[i], "--rgb")) {
            texture_mode = "rgb";
            internal_format = GL_RGB;
            texture_format = GL_RGB;
        } else if (!strcmp(argv[i], "--rgb565")) {
            texture_mode = "rgb565";
            internal_format = GL_RGB;
            texture_format = GL_RGB;
            texture_type = GL_UNSIGNED_SHORT_5_6_5;
        }
        else {
            fprintf(stderr, "Usage: %s [--small] [--no-depth] [--rgba8|--rgb|--rgb565]\n", argv[0]);
            return 1;
        }
    }
    PFNEGLGETPLATFORMDISPLAYEXTPROC get_platform =
        (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    EGLDisplay display = get_platform
        ? get_platform(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL)
        : eglGetDisplay(EGL_DEFAULT_DISPLAY);
    EGLint major = 0, minor = 0, n = 0;
    EGLConfig config;
    const EGLint cfg[] = {EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_NONE};
    const EGLint pbuf[] = {EGL_WIDTH, 64, EGL_HEIGHT, 64, EGL_NONE};
    const EGLint ctxattrs[] = {EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE};
    if (display == EGL_NO_DISPLAY || !eglInitialize(display, &major, &minor)
        || !eglChooseConfig(display, cfg, &config, 1, &n) || !n)
        { fprintf(stderr, "EGL display/config error=%#x\n", eglGetError()); return 2; }
    eglBindAPI(EGL_OPENGL_ES_API);
    EGLSurface surface = eglCreatePbufferSurface(display, config, pbuf);
    EGLContext context = eglCreateContext(display, config, EGL_NO_CONTEXT, ctxattrs);
    if (surface == EGL_NO_SURFACE || context == EGL_NO_CONTEXT
        || !eglMakeCurrent(display, surface, surface, context))
        { fprintf(stderr, "EGL current error=%#x\n", eglGetError()); return 3; }
    printf("VENDOR=%s RENDERER=%s EGL=%d.%d\n",
        glGetString(GL_VENDOR), glGetString(GL_RENDERER), major, minor);
    printf("OES_RGB8_RGBA8=%d TEXTURE_MODE=%s\n",
        strstr((const char *)glGetString(GL_EXTENSIONS), "GL_OES_rgb8_rgba8") != NULL, texture_mode);
    printf("MESA_EXPORT_EXT=%d\n",
        strstr(eglQueryString(display, EGL_EXTENSIONS), "EGL_MESA_image_dma_buf_export") != NULL);

    PFNEGLCREATEIMAGEKHRPROC create_image =
        (PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
    PFNEGLDESTROYIMAGEKHRPROC destroy_image =
        (PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR");
    PFNEGLEXPORTDMABUFIMAGEQUERYMESAPROC query_export =
        (PFNEGLEXPORTDMABUFIMAGEQUERYMESAPROC)eglGetProcAddress("eglExportDMABUFImageQueryMESA");
    PFNEGLEXPORTDMABUFIMAGEMESAPROC export_image =
        (PFNEGLEXPORTDMABUFIMAGEMESAPROC)eglGetProcAddress("eglExportDMABUFImageMESA");
    if (!create_image || !destroy_image || !query_export || !export_image) {
        fprintf(stderr, "Missing EGL MESA DMA-BUF texture export functions\n");
        return 4;
    }

    for (int mode = 0; mode < 2; ++mode) {
        const int export_before_render = mode == 0;
        GLuint texture = 0, fbo = 0, depth_stencil = 0;
        glGenTextures(1, &texture);
        glBindTexture(GL_TEXTURE_2D, texture);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexImage2D(GL_TEXTURE_2D, 0, internal_format, (GLsizei)width,
            (GLsizei)height, 0, texture_format, texture_type, NULL);
        glGenFramebuffers(1, &fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        if (attach_depth) {
            glGenRenderbuffers(1, &depth_stencil);
            glBindRenderbuffer(GL_RENDERBUFFER, depth_stencil);
            glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH24_STENCIL8_OES,
                (GLsizei)width, (GLsizei)height);
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT,
                GL_RENDERBUFFER, depth_stencil);
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_STENCIL_ATTACHMENT,
                GL_RENDERBUFFER, depth_stencil);
        }
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
            GL_TEXTURE_2D, texture, 0);
        GLuint status = glCheckFramebufferStatus(GL_FRAMEBUFFER);
        EGLImageKHR image = EGL_NO_IMAGE_KHR;
        int fd = -1, stride = 0, offset = 0;
        EGLint format = 0, planes = 0;
        EGLuint64KHR modifier = 0;
        int queried = 0, exported = 0;
        if (export_before_render) goto image_export;
render_texture:
        if (status == GL_FRAMEBUFFER_COMPLETE) {
            glViewport(0, 0, (GLsizei)width, (GLsizei)height);
            glClearColor(0.25f, 0.70f, 0.95f, 1.0f);
            glClear(GL_COLOR_BUFFER_BIT);
            glFinish();
        }
        if (!export_before_render && image == EGL_NO_IMAGE_KHR) goto image_export;
        goto report;
image_export:
        image = create_image(display, context, EGL_GL_TEXTURE_2D_KHR,
            (EGLClientBuffer)(uintptr_t)texture, NULL);
        if (image != EGL_NO_IMAGE_KHR) {
            queried = query_export(display, image, &format, &planes, &modifier);
            if (queried && planes == 1)
                exported = export_image(display, image, &fd, &stride, &offset);
        }
        if (export_before_render) goto render_texture;
report: ;
        uint8_t pixels[64 * 64 * 4] = {0};
        unsigned gl_nonblack = 0, dma_nonblack = 0;
        if (status == GL_FRAMEBUFFER_COMPLETE) {
            glReadPixels((GLint)(width - 64) / 2, (GLint)(height - 64) / 2,
                64, 64, GL_RGBA, GL_UNSIGNED_BYTE, pixels);
            gl_nonblack = count_nonblack(pixels, 64 * 4, 0, 0);
        }
        unsigned gl_error = glGetError();
        int sync_result = -2, map_error = 0;
        struct stat st = {0};
        if (fd >= 0 && fstat(fd, &st) == 0 && stride >= (int)width * 4 &&
            st.st_size >= (off_t)((size_t)stride * height)) {
            struct dma_buf_sync sync = { .flags = DMA_BUF_SYNC_START | DMA_BUF_SYNC_READ };
            sync_result = ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
            uint8_t *mapped = mmap(NULL, (size_t)stride * height, PROT_READ, MAP_SHARED, fd, 0);
            if (mapped != MAP_FAILED) {
                dma_nonblack = count_nonblack(mapped + offset, (size_t)stride,
                    (width - 64) / 2, (height - 64) / 2);
                munmap(mapped, (size_t)stride * height);
            } else map_error = 1;
            if (!sync_result) {
                sync.flags = DMA_BUF_SYNC_END | DMA_BUF_SYNC_READ;
                ioctl(fd, DMA_BUF_IOCTL_SYNC, &sync);
            }
        }
        printf("MODE=%s DIM=%ux%u DEPTH=%d FBO=%#x GL_ERROR=%u GL_NONBLACK=%u "
            "IMAGE=%d QUERY=%d EXPORT=%d FOURCC=%#x PLANES=%d MOD=%" PRIu64 " "
            "FD=%d STRIDE=%d OFFSET=%d SIZE=%lld SYNC=%d MAP_ERR=%d DMA_NONBLACK=%u\n",
            export_before_render ? "export-before-paint" : "export-after-paint",
            width, height, attach_depth, status, gl_error, gl_nonblack, image != EGL_NO_IMAGE_KHR,
            queried, exported, format, planes, (uint64_t)modifier, fd, stride,
            offset, (long long)st.st_size, sync_result, map_error, dma_nonblack);
        if (fd >= 0) close(fd);
        if (image != EGL_NO_IMAGE_KHR) destroy_image(display, image);
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
        glDeleteFramebuffers(1, &fbo);
        if (depth_stencil) glDeleteRenderbuffers(1, &depth_stencil);
        glDeleteTextures(1, &texture);
    }
    return 0;
}
