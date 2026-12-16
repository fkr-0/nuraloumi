// Real EGL/GstGLMemory integration control, not a physical-device receipt.
#include <epoxy/egl.h>
#include <epoxy/gl.h>
#include <gst/gl/egl/gstgldisplay_egl.h>
#include "NuraGstPresentationTrace.h"
#include <cassert>
#include <cstdio>

int main(int argc, char** argv)
{
    gst_init(&argc, &argv);
    auto display = eglGetDisplay(EGL_DEFAULT_DISPLAY);
    assert(display != EGL_NO_DISPLAY && eglInitialize(display, nullptr, nullptr));
    assert(eglBindAPI(EGL_OPENGL_ES_API));
    const EGLint attributes[] = { EGL_SURFACE_TYPE, EGL_PBUFFER_BIT, EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT,
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8, EGL_ALPHA_SIZE, 8, EGL_NONE };
    EGLConfig config;
    EGLint configs = 0;
    assert(eglChooseConfig(display, attributes, &config, 1, &configs) && configs == 1);
    const EGLint surfaceAttributes[] = { EGL_WIDTH, 8, EGL_HEIGHT, 8, EGL_NONE };
    const EGLint contextAttributes[] = { EGL_CONTEXT_CLIENT_VERSION, 2, EGL_NONE };
    auto surface = eglCreatePbufferSurface(display, config, surfaceAttributes);
    auto eglContext = eglCreateContext(display, config, EGL_NO_CONTEXT, contextAttributes);
    assert(surface != EGL_NO_SURFACE && eglContext != EGL_NO_CONTEXT);
    assert(eglMakeCurrent(display, surface, surface, eglContext));
    auto* glDisplay = gst_gl_display_egl_new_with_egl_display(display);
    assert(glDisplay);
    auto* context = gst_gl_context_new_wrapped(GST_GL_DISPLAY(glDisplay), reinterpret_cast<guintptr>(eglContext), GST_GL_PLATFORM_EGL, GST_GL_API_GLES2);
    assert(context && gst_gl_context_activate(context, TRUE));
    GError* error = nullptr;
    assert(gst_gl_context_fill_info(context, &error));
    auto& gl = *context->gl_vtable;
    GLuint textures[2], fbo;
    glGenTextures(2, textures);
    glGenFramebuffers(1, &fbo);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glPixelStorei(GL_PACK_ALIGNMENT, 8);
    GstVideoInfo info;
    gst_video_info_set_format(&info, GST_VIDEO_FORMAT_RGBA, 8, 8);
    auto* allocator = gst_gl_memory_allocator_get_default(context);
    assert(allocator);
    uint64_t previousHash = 0;
    for (unsigned index = 0; index < 2; ++index) {
        uint8_t bytes[8 * 8 * 4] { };
        for (size_t i = 0; i < sizeof(bytes); i += 4) {
            bytes[i] = index ? 100 : 0;
            bytes[i + 3] = 255;
        }
        glBindTexture(GL_TEXTURE_2D, textures[index]);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 8, 8, 0, GL_RGBA, GL_UNSIGNED_BYTE, bytes);
        auto pixels = NuraPresentation::readRGBA(gl, 0, textures[index], { 0, 0, 8, 8 }, 8, 8);
        assert(!strcmp(pixels.status, "ok") && pixels.count == 64 && pixels.nonzeroRGB == (index ? 64 : 0));
        assert(index == 0 || pixels.hash != previousHash);
        assert(strlen(pixels.sha256.data()) == 64 && pixels.fbo != 0);
        glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, textures[index], 0);
        NuraPresentation::DirectGL directGL;
        auto exported = NuraPresentation::readRGBA(directGL, fbo, 0, { 0, 0, 8, 8 }, 8, 8);
        assert(!strcmp(exported.status, "ok") && exported.sha256 == pixels.sha256);
        assert(exported.fbo == fbo);
        previousHash = pixels.hash;
        GLint binding = 0, pack = 0;
        glGetIntegerv(GL_FRAMEBUFFER_BINDING, &binding);
        glGetIntegerv(GL_PACK_ALIGNMENT, &pack);
        assert(binding == static_cast<GLint>(fbo) && pack == 8);
        auto* params = gst_gl_video_allocation_params_new_wrapped_texture(context, nullptr, &info, 0, nullptr,
            GST_GL_TEXTURE_TARGET_2D, GST_GL_RGBA, textures[index], nullptr, nullptr);
        assert(params);
        auto* memory = gst_gl_base_memory_alloc(GST_GL_BASE_MEMORY_ALLOCATOR(allocator), reinterpret_cast<GstGLAllocationParams*>(params));
        gst_gl_allocation_params_free(reinterpret_cast<GstGLAllocationParams*>(params));
        assert(memory);
        auto* buffer = gst_buffer_new();
        gst_buffer_append_memory(buffer, GST_MEMORY_CAST(memory));
        GST_BUFFER_PTS(buffer) = index * GST_SECOND;
        auto* caps = gst_video_info_to_caps(&info);
        gst_caps_set_features(caps, 0, gst_caps_features_new(GST_CAPS_FEATURE_MEMORY_GL_MEMORY, nullptr));
        auto* sample = gst_sample_new(buffer, caps, nullptr, nullptr);
        auto nonce = NuraPresentation::traceSample(sample);
        assert((nonce != 0) == NuraPresentation::enabled());
        gst_sample_unref(sample);
        gst_caps_unref(caps);
        gst_buffer_unref(buffer);
    }
    auto* bufferIdentity = G_OBJECT(g_object_new(G_TYPE_OBJECT, nullptr));
    assert(NuraPresentation::bufferFrame(bufferIdentity) == 0);
    assert(NuraPresentation::bufferFrame(bufferIdentity, true) == 1);
    NuraPresentation::recordCommit(bufferIdentity, 1001);
    assert(NuraPresentation::bufferCommit(bufferIdentity) == 1001);
    assert(NuraPresentation::bufferFrame(bufferIdentity, true) == 2);
    NuraPresentation::recordCommit(bufferIdentity, 1002);
    assert(NuraPresentation::bufferCommit(bufferIdentity) == 1002);
    g_object_unref(bufferIdentity);
    // Actual 4x4 storage with an 8x8 viewport reproduces the G1 regression.
    GLuint small;
    glGenTextures(1, &small);
    glBindTexture(GL_TEXTURE_2D, small);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA, 4, 4, 0, GL_RGBA, GL_UNSIGNED_BYTE, nullptr);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, small, 0);
    assert(glCheckFramebufferStatus(GL_FRAMEBUFFER) == GL_FRAMEBUFFER_COMPLETE);
    glViewport(0, 0, 8, 8);
    glClearColor(0, 0, 0, 1);
    glClear(GL_COLOR_BUFFER_BIT);
    NuraPresentation::DirectGL paintGL;
    auto outside = NuraPresentation::readPaintRGBA(paintGL, fbo, small, { 0, 0, 8, 8 }, 4, 4);
    assert(!strcmp(outside.status, "invalid_or_oversize_roi") && !outside.count && !outside.sha256[0]);
    auto unknown = NuraPresentation::readPaintRGBA(paintGL, fbo, small, { 0, 0, 4, 4 }, 0, 0);
    assert(!strcmp(unknown.status, "unknown_attachment_extent") && !unknown.count);
    auto wrong = NuraPresentation::readPaintRGBA(paintGL, fbo, textures[0], { 0, 0, 4, 4 }, 4, 4);
    assert(!strcmp(wrong.status, "unidentified_paint_target") && !wrong.count);
    auto valid = NuraPresentation::readPaintRGBA(paintGL, fbo, small, { 0, 0, 4, 4 }, 4, 4);
    assert(!strcmp(valid.status, "ok") && valid.count == 16 && !valid.nonzeroRGB);
    GLint binding = 0, pack = 0;
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &binding);
    glGetIntegerv(GL_PACK_ALIGNMENT, &pack);
    assert(binding == static_cast<GLint>(fbo) && pack == 8);
    glDeleteTextures(1, &small);
    std::puts("ROI_EXTENT_PASS undersized, unknown, mismatched attachment rejected; valid 4x4 black and state verified");
    auto invalid = NuraPresentation::readRGBA(gl, 0, textures[0], { 7, 0, 2, 8 }, 8, 8);
    assert(!strcmp(invalid.status, "invalid_or_oversize_roi"));
    std::puts("PASS real GLES2 texture: black/nonblack, changing hash, SHA256 and export FBO agree, framebuffer/pack restored, commit reuse, invalid ROI rejected");
    gst_object_unref(allocator);
    gst_gl_context_activate(context, FALSE);
    gst_object_unref(context);
    gst_object_unref(glDisplay);
    glDeleteTextures(2, textures);
    glDeleteFramebuffers(1, &fbo);
    eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);
    eglDestroyContext(display, eglContext);
    eglDestroySurface(display, surface);
    eglTerminate(display);
}
