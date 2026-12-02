#!/usr/bin/env python3
"""Guarded WPE 2.54.2 EGL bootstrap patch for the ARMv7 media producer.

Run only against the SHA-pinned, extracted original source. A failed
surfaceless eglInitialize must not abort before another platform can be tried.
"""

import argparse
from pathlib import Path


SOURCE = Path("Source/WebCore/platform/graphics/egl/PlatformDisplaySurfaceless.cpp")
OLD = '''    if (!glDisplay) {
        WTFLogAlways("Could not create surfaceless EGL display: %s. Aborting...", GLContext::lastErrorString());
        CRASH();
    }
'''
GBM_FINAL_OLD = '''    return std::unique_ptr<PlatformDisplayGBM>(new PlatformDisplayGBM(glDisplay.releaseNonNull(), device));
'''
GBM_FINAL_NEW = '''    auto display = std::unique_ptr<PlatformDisplayGBM>(new PlatformDisplayGBM(glDisplay.releaseNonNull(), device));
    if (auto* context = display->sharingGLContext()) {
        GLContext::ScopedGLContextCurrent scopedCurrent(*context);
        // A GLContext pointer alone does not prove the GBM EGL binding.
        if (GLContext::current() == context
            && eglGetCurrentContext() == context->platformContext()
            && eglGetCurrentDisplay() == display->glDisplay().eglDisplay()) {
#if USE(LIBEPOXY)
            if (!display->glDisplay().isSoftwareRendered())
#endif
                return display;
        }
    }
    WTFLogAlways("GBM EGL display has no usable hardware GLES2 sharing context");
    return nullptr;
'''
GL_CONFIG_OLD = '''    EGLint count;
    if (!eglChooseConfig(display, attributeList, nullptr, 0, &count)) {
        RELEASE_LOG_INFO(Compositing, "Cannot get count of available EGL configurations: %s.", lastErrorString());
        return false;
    }

    EGLint numberConfigsReturned;
    Vector<EGLConfig> configs(count);
    if (!eglChooseConfig(display, attributeList, reinterpret_cast<EGLConfig*>(configs.mutableSpan().data()), count, &numberConfigsReturned) || !numberConfigsReturned) {
        RELEASE_LOG_INFO(Compositing, "Cannot get available EGL configurations: %s.", lastErrorString());
        return false;
    }

    auto index = configs.findIf([&](EGLConfig value) {
        EGLint redSize, greenSize, blueSize, alphaSize;
        eglGetConfigAttrib(display, value, EGL_RED_SIZE, &redSize);
        eglGetConfigAttrib(display, value, EGL_GREEN_SIZE, &greenSize);
        eglGetConfigAttrib(display, value, EGL_BLUE_SIZE, &blueSize);
        eglGetConfigAttrib(display, value, EGL_ALPHA_SIZE, &alphaSize);
        return redSize == rgbaSize[0] && greenSize == rgbaSize[1]
            && blueSize == rgbaSize[2] && alphaSize == rgbaSize[3];
    });
'''
GL_CONFIG_NEW = '''    EGLint count = 0;
    if (!eglChooseConfig(display, attributeList, nullptr, 0, &count) || count <= 0) {
        RELEASE_LOG_INFO(Compositing, "Cannot get count of available EGL configurations: %s.", lastErrorString());
        return false;
    }

    EGLint numberConfigsReturned = 0;
    Vector<EGLConfig> configs(count);
    if (!eglChooseConfig(display, attributeList, reinterpret_cast<EGLConfig*>(configs.mutableSpan().data()), count, &numberConfigsReturned) || numberConfigsReturned <= 0 || numberConfigsReturned > count) {
        RELEASE_LOG_INFO(Compositing, "Cannot get available EGL configurations: %s.", lastErrorString());
        return false;
    }
    // Only inspect configs actually returned by the driver; the count may change.
    configs.shrink(numberConfigsReturned);

    auto index = configs.findIf([&](EGLConfig value) {
        EGLint redSize = 0;
        EGLint greenSize = 0;
        EGLint blueSize = 0;
        EGLint alphaSize = 0;
        if (!eglGetConfigAttrib(display, value, EGL_RED_SIZE, &redSize)
            || !eglGetConfigAttrib(display, value, EGL_GREEN_SIZE, &greenSize)
            || !eglGetConfigAttrib(display, value, EGL_BLUE_SIZE, &blueSize)
            || !eglGetConfigAttrib(display, value, EGL_ALPHA_SIZE, &alphaSize))
            return false;
        return redSize == rgbaSize[0] && greenSize == rgbaSize[1]
            && blueSize == rgbaSize[2] && alphaSize == rgbaSize[3];
    });
'''
GL_DISPLAY_SOURCE = Path("Source/WebCore/platform/graphics/egl/GLDisplay.cpp")
GL_DISPLAY_OLD = '''    if (eglInitialize(eglDisplay, nullptr, nullptr) == EGL_FALSE)
        return nullptr;

    return adoptRef(new GLDisplay(eglDisplay));
}

GLDisplay::GLDisplay(EGLDisplay eglDisplay)
    : m_display(eglDisplay)
{
    EGLint majorVersion, minorVersion;
    eglInitialize(m_display, &majorVersion, &minorVersion);
    m_version.major = majorVersion;
    m_version.minor = minorVersion;

    const char* extensionsString = eglQueryString(m_display, EGL_EXTENSIONS);
    auto displayExtensions = StringView::fromLatin1(extensionsString).split(' ');
'''
GL_DISPLAY_NEW = '''    EGLint majorVersion = 0;
    EGLint minorVersion = 0;
    if (eglInitialize(eglDisplay, &majorVersion, &minorVersion) == EGL_FALSE)
        return nullptr;

    return adoptRef(new GLDisplay(eglDisplay, majorVersion, minorVersion));
}

GLDisplay::GLDisplay(EGLDisplay eglDisplay, int majorVersion, int minorVersion)
    : m_display(eglDisplay)
{
    m_version.major = majorVersion;
    m_version.minor = minorVersion;

    const char* extensionsString = eglQueryString(m_display, EGL_EXTENSIONS);
    auto displayExtensions = StringView::fromLatin1(extensionsString ? extensionsString : "").split(' ');
'''
GL_DISPLAY_HEADER_SOURCE = Path("Source/WebCore/platform/graphics/egl/GLDisplay.h")
GL_DISPLAY_HEADER_OLD = '''    explicit GLDisplay(EGLDisplay);
'''
GL_DISPLAY_HEADER_NEW = '''    GLDisplay(EGLDisplay, int majorVersion, int minorVersion);
'''
GL_SOFTWARE_NAME_OLD = '''            "llvmpipe"_s,
            "swrast"_s,
'''
GL_SOFTWARE_NAME_NEW = '''            "llvmpipe"_s,
            "softpipe"_s,
            "swrast"_s,
'''
GL_SOFTWARE_DEVICE_OLD = '''                if (eglQueryDeviceAttribEXT(eglDevice, EGL_DEVICE_TYPE_EXT, &deviceType))
                    return deviceType == EGL_DEVICE_TYPE_CPU_EXT;
'''
GL_SOFTWARE_DEVICE_NEW = '''                // A non-CPU device type does not prove this GL context is
                // hardware-rendered: it may still use a software fallback.
                if (eglQueryDeviceAttribEXT(eglDevice, EGL_DEVICE_TYPE_EXT, &deviceType)
                    && deviceType == EGL_DEVICE_TYPE_CPU_EXT)
                    return true;
'''
GL_SOFTWARE_CONTEXT_OLD = '''    if (const char* rendererName = reinterpret_cast<const char*>(glGetString(GL_RENDERER)))
        return containsSoftwareRendererName(CStringView::unsafeFromUTF8(rendererName));

    return false;
'''
GL_SOFTWARE_CONTEXT_NEW = '''    // glGetString describes the CURRENT context, which may belong to another
    // EGL display or no context at all. Never classify this display from it.
    if (eglGetCurrentDisplay() == m_display && eglGetCurrentContext() != EGL_NO_CONTEXT) {
        if (const char* rendererName = reinterpret_cast<const char*>(glGetString(GL_RENDERER)))
            return containsSoftwareRendererName(CStringView::unsafeFromUTF8(rendererName));
    }

    // Unknown renderer identity is not positive evidence of hardware GL.
    return true;
'''
WPE_WAYLAND_SOURCE = Path("Source/WebKit/WPEPlatform/wpe/wayland/WPEDisplayWayland.cpp")
WPE_WAYLAND_FEEDBACK_OLD = '''    [](void* data, struct zwp_linux_dmabuf_feedback_v1*, struct wl_array* device)
    {
        dev_t deviceID;
        memcpy(&deviceID, device->data, sizeof(dev_t));
'''
WPE_WAYLAND_FEEDBACK_NEW = '''    [](void* data, struct zwp_linux_dmabuf_feedback_v1*, struct wl_array* device)
    {
        // The protocol carries exactly one dev_t; reject malformed feedback
        // before reading outside the Wayland array or selecting a DRM device.
        if (!device || device->size != sizeof(dev_t) || !device->data)
            return;
        dev_t deviceID;
        memcpy(&deviceID, device->data, sizeof(dev_t));
'''
GST_PLATFORM_SOURCE = Path("Source/WebCore/platform/graphics/gstreamer/PlatformDisplayGStreamer.cpp")
GST_PLATFORM_OLD = '''    m_gstGLContext = adoptGRef(gst_gl_context_new_wrapped(gstDisplay, reinterpret_cast<guintptr>(context->platformContext()), GST_GL_PLATFORM_EGL, GST_GL_API_GLES2));
    {
        GLContext::ScopedGLContextCurrent scopedCurrent(*context);
        if (gst_gl_context_activate(m_gstGLContext.get(), TRUE)) {
            GUniqueOutPtr<GError> error;
            if (!gst_gl_context_fill_info(m_gstGLContext.get(), &error.outPtr()))
                GST_ERROR("Failed to fill in GStreamer context: %s", error->message);
            gst_gl_context_activate(m_gstGLContext.get(), FALSE);
        }
    }
    GST_DEBUG("Created GL context %" GST_PTR_FORMAT, m_gstGLContext.get());
    return m_gstGLContext.get();
'''
GST_PLATFORM_NEW = '''    if (!context->platformContext())
        return nullptr;

    // Activation of a wrapped context updates GStreamer thread-local state.
    // Do not replace an already active GStreamer context on this thread.
    if (gst_gl_context_get_current())
        return nullptr;

    GRefPtr<GstGLContext> wrapped;
    {
        GLContext::ScopedGLContextCurrent scopedCurrent(*context);
        if (eglGetCurrentContext() != context->platformContext() || eglGetCurrentDisplay() != eglDisplay()) {
            GST_ERROR("Could not make native EGL sharing context current");
            return nullptr;
        }

        wrapped = adoptGRef(gst_gl_context_new_wrapped(gstDisplay, reinterpret_cast<guintptr>(context->platformContext()), GST_GL_PLATFORM_EGL, GST_GL_API_GLES2));
        if (!wrapped || !gst_gl_context_activate(wrapped.get(), TRUE)) {
            GST_ERROR("Could not activate wrapped GStreamer EGL context");
            return nullptr;
        }

        GUniqueOutPtr<GError> error;
        bool valid = gst_gl_context_fill_info(wrapped.get(), &error.outPtr());
        bool deactivated = gst_gl_context_activate(wrapped.get(), FALSE);
        if (!valid) {
            GST_ERROR("Failed to fill in GStreamer context: %s", error.get() ? error->message : "no error detail");
            return nullptr;
        }
        if (!deactivated) {
            GST_ERROR("Could not deactivate wrapped GStreamer EGL context");
            return nullptr;
        }
    }

    m_gstGLContext = WTF::move(wrapped);
    GST_DEBUG("Created GL context %" GST_PTR_FORMAT, m_gstGLContext.get());
    return m_gstGLContext.get();
'''
GST_EGL_INCLUDE_OLD = '''#include "GLContext.h"
#include "GStreamerCommon.h"
#define GST_USE_UNSTABLE_API
'''
GST_EGL_INCLUDE_NEW = '''#include "GLContext.h"
#include "GStreamerCommon.h"
#if USE(LIBEPOXY)
#include <epoxy/egl.h>
#else
#include <EGL/egl.h>
#endif
#define GST_USE_UNSTABLE_API
'''
GL_CONTEXT_SOURCE = Path("Source/WebCore/platform/graphics/egl/GLContext.cpp")
GL_CONTEXT_OLD = '''#if USE(GBM)
    case Target::GBM:
#endif
    case Target::Surfaceless:
        // Do not fallback to pbuffers.
        RELEASE_LOG_INFO(Compositing, "Could not create EGL surfaceless context: %s.", lastErrorString());
        return nullptr;
    default:
        break;
    }

    RELEASE_LOG_INFO(Compositing, "Could not create platform context: %s. Using Pbuffer as fallback.", lastErrorString());
'''
GL_CONTEXT_NEW = '''#if USE(GBM)
    case Target::GBM:
        // Keep the GPU-backed GBM EGL display even on drivers that require
        // a Pbuffer surface for GLES2 contexts.
        break;
#endif
    case Target::Surfaceless:
        // The standalone surfaceless platform has no native surface fallback.
        RELEASE_LOG_INFO(Compositing, "Could not create EGL surfaceless context: %s.", lastErrorString());
        return nullptr;
    default:
        break;
    }

    RELEASE_LOG_INFO(Compositing, "Could not create platform context: %s. Using Pbuffer as fallback.", lastErrorString());
'''
DRM_NO_EGL_OLD = '''        auto eglDisplay = currentEGLDisplay();
        if (eglDisplay == EGL_NO_DISPLAY)
            return;

        if (auto device = eglDisplayDevice(eglDisplay)) {
'''
DRM_NO_EGL_NEW = '''        auto eglDisplay = currentEGLDisplay();
        // Failure to acquire the UI process EGL display must not prevent
        // independent DRM enumeration for the WebProcess GBM display.
        if (auto device = eglDisplay != EGL_NO_DISPLAY ? eglDisplayDevice(eglDisplay) : nullptr) {
'''
DRM_NULL_RENDER_OLD = '''                // If we can get the render node from EGL we should use that even if it's nullptr (which is the case
                // with software rasterization). Then, we try to get the primary node using EGL first and DRM as fallback..
                mainDevice->renderNode = WTF::move(*renderNode);
                if (!mainDevice->renderNode.isNull()) {
                    auto primaryNode = drmPrimaryNodeDevice(device);
                    if (primaryNode && !primaryNode->isNull())
                        mainDevice->primaryNode = WTF::move(*primaryNode);
                    else
                        mainDevice->primaryNode = drmPrimaryNodeDeviceForRenderNodeDevice(mainDevice->renderNode);
                }
                return;
'''
DRM_NULL_RENDER_NEW = '''                // A null render node may mean software rasterization OR a
                // primary-only DRM device. Retain a valid primary-node path.
                mainDevice->renderNode = WTF::move(*renderNode);
                auto primaryNode = drmPrimaryNodeDevice(device);
                if (primaryNode && !primaryNode->isNull())
                    mainDevice->primaryNode = WTF::move(*primaryNode);
                else if (!mainDevice->renderNode.isNull())
                    mainDevice->primaryNode = drmPrimaryNodeDeviceForRenderNodeDevice(mainDevice->renderNode);
                return;
'''

DRM_MAIN_SOURCE = Path("Source/WebKit/UIProcess/glib/DRMMainDevice.cpp")
DRM_MAIN_OLD = '''        if (!(drmDevice->available_nodes & (1 << DRM_NODE_RENDER)))
            return true;

        device = { CString(drmDevice->nodes[DRM_NODE_PRIMARY]), CString(drmDevice->nodes[DRM_NODE_RENDER]) };
        return false;
'''
DRM_MAIN_NEW = '''        // Primary-only DRM devices can still provide a working GBM display.
        if (!(drmDevice->available_nodes & (1 << DRM_NODE_PRIMARY)))
            return true;

        CString primaryNode(drmDevice->nodes[DRM_NODE_PRIMARY]);
        CString renderNode;
        bool hasRenderNode = drmDevice->available_nodes & (1 << DRM_NODE_RENDER);
        if (hasRenderNode)
            renderNode = CString(drmDevice->nodes[DRM_NODE_RENDER]);
        device = { WTF::move(primaryNode), WTF::move(renderNode) };
        // Prefer a render node when one is present; retain primary-only as fallback.
        return !hasRenderNode;
'''
NEW = '''    if (!glDisplay) {
        WTFLogAlways("Surfaceless EGL display initialization failed: %s; returning to platform selection", GLContext::lastErrorString());
        return nullptr;
    }
'''

GBM_SOURCE = Path("Source/WebCore/platform/graphics/gbm/PlatformDisplayGBM.cpp")
GBM_OLD = '''    if (!glDisplay) {
        WTFLogAlways("Could not create GBM EGL display: %s. Aborting...", GLContext::lastErrorString());
        CRASH();
    }
'''
GBM_NEW = '''    if (!glDisplay) {
        WTFLogAlways("GBM EGL display initialization failed: %s; trying next platform", GLContext::lastErrorString());
        return nullptr;
    }
'''
GBM_EXTENSION_OLD = '''    if (!GLContext::isExtensionSupported(extensions, "EGL_KHR_platform_gbm"))
        return nullptr;

    RefPtr<GLDisplay> glDisplay;
    if (GLContext::isExtensionSupported(extensions, "EGL_EXT_platform_base"))
        glDisplay = GLDisplay::create(eglGetPlatformDisplayEXT(EGL_PLATFORM_GBM_KHR, device, nullptr));
    else if (GLContext::isExtensionSupported(extensions, "EGL_KHR_platform_base"))
        glDisplay = GLDisplay::create(eglGetPlatformDisplay(EGL_PLATFORM_GBM_KHR, device, nullptr));

'''
GBM_EXTENSION_NEW = '''    RefPtr<GLDisplay> glDisplay;
    if (GLContext::isExtensionSupported(extensions, "EGL_MESA_platform_gbm") && GLContext::isExtensionSupported(extensions, "EGL_EXT_platform_base")) {
        auto getPlatformDisplay = reinterpret_cast<PFNEGLGETPLATFORMDISPLAYEXTPROC>(eglGetProcAddress("eglGetPlatformDisplayEXT"));
        if (getPlatformDisplay)
            glDisplay = GLDisplay::create(getPlatformDisplay(EGL_PLATFORM_GBM_MESA, device, nullptr));
    } else if (GLContext::isExtensionSupported(extensions, "EGL_KHR_platform_gbm")) {
        // EGL_KHR_platform_gbm requires EGL 1.5. Resolve the core entry point without
        // relying on libepoxy to determine the version of a not-yet-current display.
        auto getPlatformDisplay = reinterpret_cast<PFNEGLGETPLATFORMDISPLAYPROC>(eglGetProcAddress("eglGetPlatformDisplay"));
        if (getPlatformDisplay)
            glDisplay = GLDisplay::create(getPlatformDisplay(EGL_PLATFORM_GBM_KHR, device, nullptr));
    } else
        return nullptr;

'''
WEBPROCESS_SOURCE = Path("Source/WebKit/WebProcess/glib/WebProcessGLib.cpp")
WEBPROCESS_OLD = '''                PlatformDisplay::setSharedDisplay(PlatformDisplayGBM::create(device->device()));
                return;
'''
WEBPROCESS_NEW = '''                if (auto display = PlatformDisplayGBM::create(device->device())) {
                    if (display->sharingGLContext()) {
                        PlatformDisplay::setSharedDisplay(WTF::move(display));
                        return;
                    }
                    WTFLogAlways("GBM EGL display has no GLES2 sharing context; trying next platform");
                }
'''
DRM_MANAGER_SOURCE = Path("Source/WebCore/platform/graphics/gbm/DRMDeviceManager.cpp")
DRM_MANAGER_OLD = '''        if (m_mainDevice.gbmRenderNode)
            return *m_mainDevice.gbmRenderNode;

        if (!m_mainDevice.device.renderNode.isNull()) {
            m_mainDevice.gbmRenderNode = GBMDevice::create(m_mainDevice.device.renderNode);
            return *m_mainDevice.gbmRenderNode;
        }
        // Fallback to primary node.
'''
DRM_MANAGER_NEW = '''        if (!m_mainDevice.device.renderNode.isNull()) {
            if (!m_mainDevice.gbmRenderNode)
                m_mainDevice.gbmRenderNode = GBMDevice::create(m_mainDevice.device.renderNode);
            if (*m_mainDevice.gbmRenderNode)
                return *m_mainDevice.gbmRenderNode;
        }
        // Render node may exist but be inaccessible or reject GBM creation.
        // Fall back to the primary node in those cases too.
'''


GPU_PROCESS_SOURCE = Path("Source/WebKit/GPUProcess/glib/GPUProcessGLib.cpp")
GPU_PROCESS_OLD = '''        WebCore::PlatformDisplay::setSharedDisplay(WebCore::PlatformDisplayGBM::create(device->device()));
        return;
'''
GPU_PROCESS_NEW = '''        if (auto display = WebCore::PlatformDisplayGBM::create(device->device())) {
            WebCore::PlatformDisplay::setSharedDisplay(WTF::move(display));
            return;
        }
'''
EXTENSION_TOKEN_OLD = r'''        if (extensionListPtr[extensionLen] == ' ' || extensionListPtr[extensionLen] == '\0')
'''
EXTENSION_TOKEN_NEW = r'''        if ((extensionListPtr == extensionList || extensionListPtr[-1] == ' ') && (extensionListPtr[extensionLen] == ' ' || extensionListPtr[extensionLen] == '\0'))
'''


def apply(root: Path) -> bool:
    replacements = {}
    for source, old, new in ((SOURCE, OLD, NEW),
                             (GBM_SOURCE, GBM_OLD, GBM_NEW),
                             (GBM_SOURCE, GBM_EXTENSION_OLD, GBM_EXTENSION_NEW),
                             (GBM_SOURCE, GBM_FINAL_OLD, GBM_FINAL_NEW),
                             (WEBPROCESS_SOURCE, WEBPROCESS_OLD, WEBPROCESS_NEW),
                             (GPU_PROCESS_SOURCE, GPU_PROCESS_OLD, GPU_PROCESS_NEW),
                             (DRM_MANAGER_SOURCE, DRM_MANAGER_OLD, DRM_MANAGER_NEW),
                             (GL_CONTEXT_SOURCE, GL_CONTEXT_OLD, GL_CONTEXT_NEW),
                             (GL_CONTEXT_SOURCE, GL_CONFIG_OLD, GL_CONFIG_NEW),
                             (GL_CONTEXT_SOURCE, EXTENSION_TOKEN_OLD, EXTENSION_TOKEN_NEW),
                             (GL_DISPLAY_SOURCE, GL_DISPLAY_OLD, GL_DISPLAY_NEW),
                             (GL_DISPLAY_SOURCE, GL_SOFTWARE_NAME_OLD, GL_SOFTWARE_NAME_NEW),
                             (GL_DISPLAY_SOURCE, GL_SOFTWARE_DEVICE_OLD, GL_SOFTWARE_DEVICE_NEW),
                             (GL_DISPLAY_SOURCE, GL_SOFTWARE_CONTEXT_OLD, GL_SOFTWARE_CONTEXT_NEW),
                             (GL_DISPLAY_HEADER_SOURCE, GL_DISPLAY_HEADER_OLD, GL_DISPLAY_HEADER_NEW),
                             (WPE_WAYLAND_SOURCE, WPE_WAYLAND_FEEDBACK_OLD, WPE_WAYLAND_FEEDBACK_NEW),
                             (GST_PLATFORM_SOURCE, GST_EGL_INCLUDE_OLD, GST_EGL_INCLUDE_NEW),
                             (GST_PLATFORM_SOURCE, GST_PLATFORM_OLD, GST_PLATFORM_NEW),
                             (DRM_MAIN_SOURCE, DRM_MAIN_OLD, DRM_MAIN_NEW),
                             (DRM_MAIN_SOURCE, DRM_NO_EGL_OLD, DRM_NO_EGL_NEW),
                             (DRM_MAIN_SOURCE, DRM_NULL_RENDER_OLD, DRM_NULL_RENDER_NEW)):
        path = root / source
        content = replacements.get(path)
        if content is None:
            content = path.read_text()
        if new in content:
            if old in content:
                raise ValueError(f"mixed EGL bootstrap patch state: {source}")
            continue
        if content.count(old) != 1:
            raise ValueError(f"unexpected WPE 2.54.2 EGL source: {source}")
        replacements[path] = content.replace(old, new, 1)
    # Validate every source before writing any file.
    for path, content in replacements.items():
        path.write_text(content)
    return bool(replacements)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source_root", type=Path)
    args = parser.parse_args()
    print("WPE_EGL_PATCH=" + ("APPLIED" if apply(args.source_root) else "ALREADY_APPLIED"))
