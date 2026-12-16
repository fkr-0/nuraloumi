/* Standalone, bounded real Grate GBM/DMABUF GLES2 render/export oracle.
 * No Wayland or production session mutation. Run only on the owner SL101.
 * Compares GL FBO readback with the identical exported DMA-BUF's CPU map.
 */
#define _GNU_SOURCE
#include <EGL/egl.h>
#include <EGL/eglext.h>
#include <GLES2/gl2.h>
#include <GLES2/gl2ext.h>
#include <gbm.h>
#include <linux/dma-buf.h>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

static void sample(const unsigned char *data, unsigned stride, unsigned bpp,
                   unsigned x0, unsigned y0, unsigned *nonblack, uint32_t *hash)
{
    *nonblack = 0;
    *hash = UINT32_C(2166136261);
    for (unsigned y = 0; y < 64; y++) {
        for (unsigned x = 0; x < 64; x++) {
            const unsigned char *p = data + (size_t)(y0+y) * stride + (x0+x) * bpp;
            *nonblack += (p[0] | p[1] | p[2]) != 0;
            for (unsigned c = 0; c < 3; c++)
                *hash = (*hash ^ p[c]) * UINT32_C(16777619);
        }
    }
}

int main(int argc, char **argv)
{
    unsigned width=64, height=64;
    if (argc > 1 && strcmp(argv[1], "--large") == 0) {
        width=1276; height=748;
    }
    int drm = open("/dev/dri/renderD128", O_RDWR | O_CLOEXEC);
    if (drm < 0) { perror("DRM render node"); return 2; }
    struct gbm_device *gbm = gbm_create_device(drm);
    if (!gbm) { fprintf(stderr, "gbm_create_device failed\n"); return 3; }
    PFNEGLGETPLATFORMDISPLAYEXTPROC get_display =
        (PFNEGLGETPLATFORMDISPLAYEXTPROC)eglGetProcAddress("eglGetPlatformDisplayEXT");
    EGLDisplay display = EGL_NO_DISPLAY;
    if (get_display) display = get_display(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, NULL);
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
        fprintf(stderr, "eglInitialize/eglChooseConfig: %#x\n", eglGetError());
        return 4;
    }
    eglBindAPI(EGL_OPENGL_ES_API);
    EGLSurface surface = eglCreatePbufferSurface(display, config, pbuf);
    EGLContext ctx = eglCreateContext(display, config, EGL_NO_CONTEXT, context_attrs);
    if (surface == EGL_NO_SURFACE || ctx == EGL_NO_CONTEXT ||
        !eglMakeCurrent(display, surface, surface, ctx)) {
        fprintf(stderr, "eglMakeCurrent: %#x\n", eglGetError());
        return 5;
    }
    printf("GL_VENDOR=%s GL_RENDERER=%s\n", glGetString(GL_VENDOR), glGetString(GL_RENDERER));
    PFNEGLCREATEIMAGEKHRPROC image_create =
        (PFNEGLCREATEIMAGEKHRPROC)eglGetProcAddress("eglCreateImageKHR");
    PFNEGLDESTROYIMAGEKHRPROC image_destroy =
        (PFNEGLDESTROYIMAGEKHRPROC)eglGetProcAddress("eglDestroyImageKHR");
    PFNGLEGLIMAGETARGETRENDERBUFFERSTORAGEOESPROC image_storage =
        (PFNGLEGLIMAGETARGETRENDERBUFFERSTORAGEOESPROC)
            eglGetProcAddress("glEGLImageTargetRenderbufferStorageOES");
    if (!image_create || !image_destroy || !image_storage) {
        fprintf(stderr, "EGLImage renderbuffer extension absent\n"); return 6;
    }
    const uint32_t formats[] = {GBM_FORMAT_ARGB8888, GBM_FORMAT_XRGB8888};
    for (unsigned test = 0; test < 2; test++) {
        uint32_t format = formats[test];
        struct gbm_bo *bo = gbm_bo_create(gbm, width, height, format,
                                          GBM_BO_USE_RENDERING | GBM_BO_USE_LINEAR);
        if (!bo) { printf("FORMAT=%#x GBM_CREATE=FAIL\n", format); continue; }
        int fd = gbm_bo_get_fd(bo);
        unsigned stride = gbm_bo_get_stride(bo);
        if (fd < 0) { printf("FORMAT=%#x EXPORT_FD=FAIL\n", format); gbm_bo_destroy(bo); continue; }
        const EGLint dma_attrs[] = {EGL_WIDTH, (EGLint)width, EGL_HEIGHT, (EGLint)height,
            EGL_LINUX_DRM_FOURCC_EXT, (EGLint)format,
            EGL_DMA_BUF_PLANE0_FD_EXT, fd,
            EGL_DMA_BUF_PLANE0_OFFSET_EXT, 0,
            EGL_DMA_BUF_PLANE0_PITCH_EXT, (EGLint)stride, EGL_NONE};
        EGLImageKHR image = image_create(display, EGL_NO_CONTEXT,
                                          EGL_LINUX_DMA_BUF_EXT, NULL, dma_attrs);
        if (image == EGL_NO_IMAGE_KHR) {
            printf("FORMAT=%#x IMAGE_CREATE=FAIL EGL_ERROR=%#x\n", format, eglGetError());
            close(fd); gbm_bo_destroy(bo); continue;
        }
        GLuint rb=0, fbo=0;
        glGenRenderbuffers(1, &rb);
        glBindRenderbuffer(GL_RENDERBUFFER, rb);
        image_storage(GL_RENDERBUFFER, image);
        glGenFramebuffers(1, &fbo);
        glBindFramebuffer(GL_FRAMEBUFFER, fbo);
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0,
                                  GL_RENDERBUFFER, rb);
        unsigned status = glCheckFramebufferStatus(GL_FRAMEBUFFER);
        unsigned gl_error = glGetError();
        unsigned gl_nonblack=0, cpu_nonblack=0;
        uint32_t gl_hash=0, cpu_hash=0;
        struct stat st = {0};
        fstat(fd, &st);
        int sync_rc=-2, map_errno=0;
        if (status == GL_FRAMEBUFFER_COMPLETE && !gl_error) {
            unsigned char pixels[64 * 64 * 4];
            glViewport(0,0,(GLsizei)width,(GLsizei)height);
            glClearColor(0.2f, 0.6f, 0.95f, 1.0f);
            glClear(GL_COLOR_BUFFER_BIT);
            glFinish();
            glReadPixels((GLint)(width-64)/2,(GLint)(height-64)/2,
                         64,64,GL_RGBA,GL_UNSIGNED_BYTE,pixels);
            gl_error = glGetError();
            sample(pixels,64*4,4,0,0,&gl_nonblack,&gl_hash);
            if (st.st_size >= (off_t)(stride * height)) {
                struct dma_buf_sync sync={.flags=DMA_BUF_SYNC_START|DMA_BUF_SYNC_READ};
                sync_rc=ioctl(fd,DMA_BUF_IOCTL_SYNC,&sync);
                void *mapped=mmap(NULL,(size_t)stride*height,PROT_READ,MAP_SHARED,fd,0);
                if (mapped != MAP_FAILED) {
                    sample(mapped,stride,4,(width-64)/2,(height-64)/2,
                           &cpu_nonblack,&cpu_hash);
                    munmap(mapped,(size_t)stride*height);
                } else map_errno=1;
                if (sync_rc==0) {
                    sync.flags=DMA_BUF_SYNC_END|DMA_BUF_SYNC_READ;
                    ioctl(fd,DMA_BUF_IOCTL_SYNC,&sync);
                }
            }
        }
        printf("FORMAT=%#x WIDTH=%u HEIGHT=%u STRIDE=%u SIZE=%lld FBO_STATUS=%#x GL_ERROR=%u GL_NONBLACK=%u GL_FNV=%08x SYNC_RC=%d MAP_ERR=%d DMA_NONBLACK=%u DMA_FNV=%08x\n",
               format, width, height, stride, (long long)st.st_size, status, gl_error, gl_nonblack,
               gl_hash, sync_rc, map_errno, cpu_nonblack, cpu_hash);
        glBindFramebuffer(GL_FRAMEBUFFER, 0);
        glDeleteFramebuffers(1, &fbo);
        glDeleteRenderbuffers(1, &rb);
        image_destroy(display, image);
        close(fd);
        gbm_bo_destroy(bo);
    }
    return 0;
}
