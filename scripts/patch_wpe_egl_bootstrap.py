#!/usr/bin/env python3
"""Guarded WPE 2.54.2 EGL bootstrap patch for the ARMv7 media producer.

Run only against the SHA-pinned, extracted original source. A failed
surfaceless eglInitialize must not abort before another platform can be tried.
"""

import argparse
import hashlib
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
        if (context->platformContext() != EGL_NO_CONTEXT
            && display->glDisplay().eglDisplay() != EGL_NO_DISPLAY
            && GLContext::current() == context
            && eglGetCurrentContext() == context->platformContext()
            && eglGetCurrentDisplay() == display->glDisplay().eglDisplay()) {
#if USE(LIBEPOXY)
            // Device metadata can describe the GPU even when this particular
            // context renders in software. Require a current-context identity.
            const auto* renderer = reinterpret_cast<const char*>(glGetString(GL_RENDERER));
            if (!renderer || !*renderer || !std::strcmp(renderer, "unknown") || !std::strcmp(renderer, "Unknown"))
                WTFLogAlways("GBM EGL sharing context renderer identity is unknown");
            else if (std::strstr(renderer, "llvmpipe") || std::strstr(renderer, "softpipe")
                || std::strstr(renderer, "swrast") || std::strstr(renderer, "SwiftShader")
                || std::strstr(renderer, "Software Rasterizer") || display->glDisplay().isSoftwareRendered())
                WTFLogAlways("GBM EGL sharing context is software-rendered");
            else
                return display;
#else
            WTFLogAlways("GBM EGL sharing context renderer identity cannot be verified");
#endif
        } else
            WTFLogAlways("GBM EGL sharing context is not current on its native display");
    }
    // This candidate was never published. GLDisplay's destructor does not
    // terminate EGL; release the sharing context before terminating the display.
    // The DRMDeviceManager still owns the borrowed gbm_device.
    display->clearGLContexts();
    display->glDisplay().terminate();
    WTFLogAlways("GBM EGL display has no validated hardware sharing-context candidate; trying next platform");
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
GBM_EXTENSION_NEW = '''    // Reject even stale/native-unverified or ANGLE TLS bindings before owning EGL.
    if (eglGetCurrentContext() != EGL_NO_CONTEXT || GLContext::currentContext()) {
        WTFLogAlways("Cannot validate a GBM startup display with an existing GL context");
        return nullptr;
    }

    RefPtr<GLDisplay> glDisplay;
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
# DRM policy: exact release-source guards; unrelated bootstrap guards remain unchanged.
DRM_POLICY_REPLACEMENTS = (
    (Path("Source/WebCore/platform/graphics/gbm/DRMDevice.h"),
     r'''namespace WebCore {

struct DRMDevice {
    bool isNull() const
    {
        return primaryNode.isNull();
    }

    bool operator==(const DRMDevice&) const = default;

    CString primaryNode;
''',
     r'''namespace WebCore {

struct DRMDevice {
    bool isNull() const
    {
        return primaryNode.isNull() && renderNode.isNull();
    }

    bool operator==(const DRMDevice&) const = default;

    CString primaryNode;
'''),
    (Path("Source/WebCore/platform/graphics/gbm/GBMDevice.h"),
     r'''
namespace WebCore {

class GBMDevice final : public ThreadSafeRefCounted<GBMDevice, WTF::DestructionThread::Main> {
public:
    static RefPtr<GBMDevice> create(const CString&);
    ~GBMDevice();

    struct gbm_device* device() const { return m_device; }

private:
''',
     r'''
namespace WebCore {

class GBMDevice final : public ThreadSafeRefCounted<GBMDevice, WTF::DestructionThread::Main> {
public:
    enum class CreationFailure { None, MissingNode, PermissionDenied, Unsupported, Other };
    static RefPtr<GBMDevice> create(const CString&);
    static RefPtr<GBMDevice> create(const CString&, CreationFailure*);
    ~GBMDevice();

    struct gbm_device* device() const { return m_device; }

private:
'''),
    (Path("Source/WebCore/platform/graphics/gbm/GBMDevice.cpp"),
     r'''
#include "config.h"
#include "GBMDevice.h"

#if USE(GBM)
#include <fcntl.h>
#include <gbm.h>
#include <unistd.h>
#include <wtf/SafeStrerror.h>
#include <wtf/StdLibExtras.h>
''',
     r'''
#include "config.h"
#include "GBMDevice.h"

#if USE(GBM)
#include <cerrno>
#include <fcntl.h>
#include <gbm.h>
#include <unistd.h>
#include <wtf/SafeStrerror.h>
#include <wtf/StdLibExtras.h>
'''),
    (Path("Source/WebCore/platform/graphics/gbm/GBMDevice.cpp"),
     r'''
namespace WebCore {

RefPtr<GBMDevice> GBMDevice::create(const CString& filename)
{
    RELEASE_ASSERT(isMainThread());
    auto fd = UnixFileDescriptor { open(filename.data(), O_RDWR | O_CLOEXEC), UnixFileDescriptor::Adopt };
    if (!fd) {
        WTFLogAlways("Failed to open DRM node %s: %s", filename.data(), safeStrerror(errno).data());
        return nullptr;
    }
    auto* device = gbm_create_device(fd.value());
    if (!device) {
        WTFLogAlways("Failed to create GBM device for DRM node: %s: %s", filename.data(), safeStrerror(errno).data());
        return nullptr;
    }
    return adoptRef(*new GBMDevice(WTF::move(fd), device));
}

''',
     r'''
namespace WebCore {

RefPtr<GBMDevice> GBMDevice::create(const CString& filename)
{
    return create(filename, nullptr);
}

RefPtr<GBMDevice> GBMDevice::create(const CString& filename, CreationFailure* failure)
{
    RELEASE_ASSERT(isMainThread());
    auto setFailure = [failure](CreationFailure value) {
        if (failure)
            *failure = value;
    };
    setFailure(CreationFailure::None);
    if (filename.isNull()) {
        setFailure(CreationFailure::MissingNode);
        return nullptr;
    }

    int rawFD = open(filename.data(), O_RDWR | O_CLOEXEC);
    int openError = errno;
    auto fd = UnixFileDescriptor { rawFD, UnixFileDescriptor::Adopt };
    if (!fd) {
        if (openError == EACCES || openError == EPERM)
            setFailure(CreationFailure::PermissionDenied);
        else if (openError == ENOENT || openError == ENODEV || openError == ENXIO)
            setFailure(CreationFailure::MissingNode);
        else
            setFailure(CreationFailure::Other);
        WTFLogAlways("Failed to open DRM node %s: %s", filename.data(), safeStrerror(openError).data());
        return nullptr;
    }

    // GBM does not guarantee a useful errno on every failure. An unset or
    // ambiguous error is not evidence that trying a primary node is safe.
    errno = 0;
    auto* device = gbm_create_device(fd.value());
    int gbmError = errno;
    if (!device) {
        if (gbmError == EACCES || gbmError == EPERM)
            setFailure(CreationFailure::PermissionDenied);
        else if (gbmError == ENODEV || gbmError == ENXIO || gbmError == ENOSYS || gbmError == EOPNOTSUPP)
            setFailure(CreationFailure::Unsupported);
        else
            setFailure(CreationFailure::Other);
        WTFLogAlways("Failed to create GBM device for DRM node: %s: %s", filename.data(), safeStrerror(gbmError).data());
        return nullptr;
    }
    return adoptRef(*new GBMDevice(WTF::move(fd), device));
}

'''),
    (Path("Source/WebCore/platform/graphics/gbm/DRMDeviceManager.cpp"),
     r'''{
    RELEASE_ASSERT(m_mainDevice.isInitialized);
    if (m_mainDevice.device.isNull())
        return nullptr;

    if (nodeType == NodeType::Render) {
        if (m_mainDevice.gbmRenderNode)
            return *m_mainDevice.gbmRenderNode;

        if (!m_mainDevice.device.renderNode.isNull()) {
            m_mainDevice.gbmRenderNode = GBMDevice::create(m_mainDevice.device.renderNode);
            return *m_mainDevice.gbmRenderNode;
        }
        // Fallback to primary node.
    }

    if (!m_mainDevice.gbmPrimaryNode)
        m_mainDevice.gbmPrimaryNode = GBMDevice::create(m_mainDevice.device.primaryNode);
    return *m_mainDevice.gbmPrimaryNode;
}

RefPtr<GBMDevice> DRMDeviceManager::gbmDevice(const DRMDevice& device, NodeType nodeType) const
{
    RELEASE_ASSERT(m_mainDevice.isInitialized);
    if (device.primaryNode == m_mainDevice.device.primaryNode)
        return mainGBMDevice(nodeType);

    return GBMDevice::create(nodeType == NodeType::Render && !device.renderNode.isNull() ? device.renderNode : device.primaryNode);
}

} // namespace WebCore

''',
     r'''{
    RELEASE_ASSERT(m_mainDevice.isInitialized);
    if (m_mainDevice.device.isNull())
        return nullptr;

    if (nodeType == NodeType::Primary) {
        if (!m_mainDevice.gbmPrimaryNode)
            m_mainDevice.gbmPrimaryNode = GBMDevice::create(m_mainDevice.device.primaryNode);
        return *m_mainDevice.gbmPrimaryNode;
    }

    // Cache the resolved render request, including a failed request or a
    // successful same-device primary fallback. Never retry a denied node.
    if (m_mainDevice.gbmRenderNode)
        return *m_mainDevice.gbmRenderNode;

    GBMDevice::CreationFailure failure = GBMDevice::CreationFailure::MissingNode;
    RefPtr<GBMDevice> renderDevice;
    if (!m_mainDevice.device.renderNode.isNull())
        renderDevice = GBMDevice::create(m_mainDevice.device.renderNode, &failure);
    if (!renderDevice && !m_mainDevice.device.primaryNode.isNull()
        && (failure == GBMDevice::CreationFailure::MissingNode || failure == GBMDevice::CreationFailure::Unsupported))
        renderDevice = mainGBMDevice(NodeType::Primary);

    m_mainDevice.gbmRenderNode = renderDevice;
    return renderDevice;
}

RefPtr<GBMDevice> DRMDeviceManager::gbmDevice(const DRMDevice& device, NodeType nodeType) const
{
    RELEASE_ASSERT(m_mainDevice.isInitialized);
    if (device.isNull())
        return nullptr;
    if (device == m_mainDevice.device)
        return mainGBMDevice(nodeType);

    // One equal path does not make conflicting pairs the same GPU. In
    // particular two null primary paths must not alias render-only GPUs.
    const auto& main = m_mainDevice.device;
    bool samePrimary = !device.primaryNode.isNull() && device.primaryNode == main.primaryNode;
    bool sameRender = !device.renderNode.isNull() && device.renderNode == main.renderNode;
    if (samePrimary && !device.renderNode.isNull() && !main.renderNode.isNull() && !sameRender)
        return nullptr;
    if (sameRender && !device.primaryNode.isNull() && !main.primaryNode.isNull() && !samePrimary)
        return nullptr;

    // Keep alternate-device lookup uncached and do not widen a selected
    // alternate render-node failure to a primary-node open.
    return GBMDevice::create(nodeType == NodeType::Render && !device.renderNode.isNull() ? device.renderNode : device.primaryNode);
}

} // namespace WebCore

'''),
    (Path("Source/WebKit/UIProcess/glib/DRMMainDevice.cpp"),
     r'''#if USE(GBM)
#include <WebCore/DRMDevice.h>
#include <WebCore/GLContext.h>
#include <WebCore/PlatformDisplay.h>
#include <epoxy/egl.h>
#include <mutex>
#include <wtf/Function.h>
#include <wtf/NeverDestroyed.h>

#if PLATFORM(GTK)
''',
     r'''#if USE(GBM)
#include <WebCore/DRMDevice.h>
#include <WebCore/GLContext.h>
#include <WebCore/PlatformDisplay.h>
#include <epoxy/egl.h>
#include <glib.h>
#include <mutex>
#include <wtf/Function.h>
#include <wtf/NeverDestroyed.h>

#if PLATFORM(GTK)
'''),
    (Path("Source/WebKit/UIProcess/glib/DRMMainDevice.cpp"),
     r'''#include <xf86drm.h>
#endif

#ifndef EGL_DRM_RENDER_NODE_FILE_EXT
#define EGL_DRM_RENDER_NODE_FILE_EXT 0x3377
#endif

namespace WebKit {

#if USE(LIBDRM)
''',
     r'''#include <xf86drm.h>
#endif

#ifndef EGL_DRM_RENDER_NODE_FILE_EXT
#define EGL_DRM_RENDER_NODE_FILE_EXT 0x3377
#endif

// Epoxy 1.5.10 does not yet define the device-type constants.
#ifndef EGL_DEVICE_TYPE_EXT
#define EGL_DEVICE_TYPE_EXT 0x3590
#endif
#ifndef EGL_DEVICE_TYPE_CPU_EXT
#define EGL_DEVICE_TYPE_CPU_EXT 0x3594
#endif

namespace WebKit {

#if USE(LIBDRM)
'''),
    (Path("Source/WebKit/UIProcess/glib/DRMMainDevice.cpp"),
     r'''    drmFreeDevices(devices.data(), numDevices);
}
#endif

IGNORE_CLANG_WARNINGS_BEGIN("unsafe-buffer-usage")
static std::optional<std::pair<CString, CString>> drmFirstDeviceWithRenderNode()
{
#if USE(LIBDRM)
    std::optional<std::pair<CString, CString>> device;
    drmForeachDevice([&](drmDevice* drmDevice) {
        if (!(drmDevice->available_nodes & (1 << DRM_NODE_RENDER)))
            return true;

        device = { CString(drmDevice->nodes[DRM_NODE_PRIMARY]), CString(drmDevice->nodes[DRM_NODE_RENDER]) };
        return false;
    });
    return device;
#else
    return std::nullopt;
#endif
}
''',
     r'''    drmFreeDevices(devices.data(), numDevices);
}
#endif

IGNORE_CLANG_WARNINGS_BEGIN("unsafe-buffer-usage")
static std::optional<std::pair<CString, CString>> drmUniqueDevice()
{
#if USE(LIBDRM)
    std::optional<std::pair<CString, CString>> device;
    bool ambiguous = false;
    drmForeachDevice([&](drmDevice* drmDevice) {
        bool hasPrimaryNode = drmDevice->available_nodes & (1 << DRM_NODE_PRIMARY);
        bool hasRenderNode = drmDevice->available_nodes & (1 << DRM_NODE_RENDER);
        if (!hasPrimaryNode && !hasRenderNode)
            return true;

        CString primaryNode;
        CString renderNode;
        if (hasPrimaryNode)
            primaryNode = CString(drmDevice->nodes[DRM_NODE_PRIMARY]);
        if (hasRenderNode)
            renderNode = CString(drmDevice->nodes[DRM_NODE_RENDER]);
        // Without an explicit or EGL-selected device, there is no GPU
        // affinity to justify choosing one of multiple DRM devices.
        if (device) {
            ambiguous = true;
            return false;
        }
        device = { WTF::move(primaryNode), WTF::move(renderNode) };
        return true;
    });
    if (ambiguous)
        return std::nullopt;
    return device;
#else
    return std::nullopt;
#endif
}
'''),
    (Path("Source/WebKit/UIProcess/glib/DRMMainDevice.cpp"),
     r'''        if (!(device->available_nodes & (1 << DRM_NODE_RENDER)))
            return true;

        auto node = CString(device->nodes[DRM_NODE_RENDER]);
        if (node == renderNode) {
            primaryNode = CString(device->nodes[DRM_NODE_PRIMARY]);
            return false;
        }

        return true;
    });
''',
     r'''        if (!(device->available_nodes & (1 << DRM_NODE_RENDER)))
            return true;

        auto node = CString(device->nodes[DRM_NODE_RENDER]);
        if (node == renderNode) {
            if (device->available_nodes & (1 << DRM_NODE_PRIMARY))
                primaryNode = CString(device->nodes[DRM_NODE_PRIMARY]);
            return false;
        }

        return true;
    });
'''),
    (Path("Source/WebKit/UIProcess/glib/DRMMainDevice.cpp"),
     r'''            mainDevice->renderNode = CString(envDeviceFile);
            mainDevice->primaryNode = drmPrimaryNodeDeviceForRenderNodeDevice(mainDevice->renderNode);
            return;
        }

        auto eglDisplay = currentEGLDisplay();
        if (eglDisplay == EGL_NO_DISPLAY)
            return;

        if (auto device = eglDisplayDevice(eglDisplay)) {
            if (auto renderNode = drmRenderNodeDevice(device)) {
                // If we can get the render node from EGL we should use that even if it's nullptr (which is the case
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
            }

            // If EGL device doesn't support querying the render node, try with the primary node and then use DRM to
            // get the associated render node.
            if (auto primaryNode = drmPrimaryNodeDevice(device)) {
                mainDevice->primaryNode = WTF::move(*primaryNode);
                mainDevice->renderNode = drmRenderNodeDeviceFromPrimaryNodeDevice(mainDevice->primaryNode);
                return;
            }
        }

        // If EGL device is not supported fallback to use DRM to find the first device with a render node.
        if (auto device = drmFirstDeviceWithRenderNode()) {
            mainDevice->primaryNode = WTF::move(device->first);
            mainDevice->renderNode = WTF::move(device->second);
        }
    });
    return mainDevice.get();
''',
     r'''            mainDevice->renderNode = CString(envDeviceFile);
            mainDevice->primaryNode = drmPrimaryNodeDeviceForRenderNodeDevice(mainDevice->renderNode);
            return;
        }

        // A caller may explicitly request a software renderer. Do not select
        // an arbitrary DRM device as a substitute for that intent. Explicit
        // WPE transport/device selection above remains authoritative.
        const char* software = getenv("LIBGL_ALWAYS_SOFTWARE");
        if (software && (!g_ascii_strcasecmp(software, "1") || !g_ascii_strcasecmp(software, "true")
            || !g_ascii_strcasecmp(software, "yes") || !g_ascii_strcasecmp(software, "on") || !g_ascii_strcasecmp(software, "y")))
            return;

        auto eglDisplay = currentEGLDisplay();
        // No EGL display is not evidence of a software device. Independent
        // DRM enumeration remains available when no device was selected.
        if (auto device = eglDisplay != EGL_NO_DISPLAY ? eglDisplayDevice(eglDisplay) : nullptr) {
            auto* extensions = eglQueryDeviceStringEXT(device, EGL_EXTENSIONS);
            if (WebCore::GLContext::isExtensionSupported(extensions, "EGL_MESA_device_software"))
                return;
            if (WebCore::GLContext::isExtensionSupported(extensions, "EGL_EXT_device_type")) {
                EGLAttrib type;
                if (eglQueryDeviceAttribEXT(device, EGL_DEVICE_TYPE_EXT, &type) && type == EGL_DEVICE_TYPE_CPU_EXT)
                    return;
            }

            auto renderNode = drmRenderNodeDevice(device);
            auto primaryNode = drmPrimaryNodeDevice(device);
            if (renderNode && !renderNode->isNull()) {
                mainDevice->renderNode = WTF::move(*renderNode);
#if USE(LIBDRM)
                // Only accept the primary peer of this exact render node.
                // Conflicting EGL reports cannot authorize a different GPU.
                auto peer = drmPrimaryNodeDeviceForRenderNodeDevice(mainDevice->renderNode);
                if (!primaryNode || primaryNode->isNull() || *primaryNode == peer)
                    mainDevice->primaryNode = WTF::move(peer);
#else
                // Both paths come from the same EGLDeviceEXT in this build.
                if (primaryNode && !primaryNode->isNull())
                    mainDevice->primaryNode = WTF::move(*primaryNode);
#endif
                return;
            }
            if (primaryNode && !primaryNode->isNull()) {
                mainDevice->primaryNode = WTF::move(*primaryNode);
                mainDevice->renderNode = drmRenderNodeDeviceFromPrimaryNodeDevice(mainDevice->primaryNode);
                return;
            }
            // A supported query returning null is an explicit no-node
            // result, not a reason to switch to an unrelated GPU.
            if (renderNode || primaryNode)
                return;
        }

        // No selected EGL device: only an unambiguous DRM candidate is safe.
        if (auto device = drmUniqueDevice()) {
            mainDevice->primaryNode = WTF::move(device->first);
            mainDevice->renderNode = WTF::move(device->second);
        }
    });
    return mainDevice.get();
'''),
    (Path("Source/WebKit/WebProcess/WebPage/CoordinatedGraphics/AcceleratedSurface.cpp"),
     r'''        WTFLogAlways("Failed to create GBM buffer of size %dx%d: no valid format found", size.width(), size.height());
        return nullptr;
    }

    auto gbmDevice = bufferFormat.gbmDevice;
    if (!gbmDevice) {
        gbmDevice = DRMDeviceManager::singleton().mainGBMDevice(bufferFormat.usage == RendererBufferFormat::Usage::Scanout ?
            DRMDeviceManager::NodeType::Primary : DRMDeviceManager::NodeType::Render);
    }
    if (!gbmDevice) {
        WTFLogAlways("Failed to create GBM buffer of size %dx%d: no GBM device found", size.width(), size.height());
''',
     r'''        WTFLogAlways("Failed to create GBM buffer of size %dx%d: no valid format found", size.width(), size.height());
        return nullptr;
    }

    auto gbmDevice = bufferFormat.gbmDevice;
    // An explicitly selected tranche device that failed creation must not
    // silently use the main GPU (including after a permission denial).
    if (!gbmDevice && bufferFormat.drmDevice.isNull()) {
        gbmDevice = DRMDeviceManager::singleton().mainGBMDevice(bufferFormat.usage == RendererBufferFormat::Usage::Scanout ?
            DRMDeviceManager::NodeType::Primary : DRMDeviceManager::NodeType::Render);
    }
    if (!gbmDevice) {
        WTFLogAlways("Failed to create GBM buffer of size %dx%d: no GBM device found", size.width(), size.height());
'''),
    (Path("Source/WebKit/WebProcess/WebPage/CoordinatedGraphics/AcceleratedSurface.h"),
     r'''        BufferFormat& operator=(BufferFormat&& other)
        {
            usage = std::exchange(other.usage, RendererBufferFormat::Usage::Rendering);
            fourcc = std::exchange(other.fourcc, 0);
#if USE(GBM)
            modifiers = WTF::move(other.modifiers);
            gbmDevice = WTF::move(other.gbmDevice);
#endif
            return *this;
        }
''',
     r'''        BufferFormat& operator=(BufferFormat&& other)
        {
            usage = std::exchange(other.usage, RendererBufferFormat::Usage::Rendering);
            fourcc = std::exchange(other.fourcc, 0);
#if USE(GBM)
            drmDevice = WTF::move(other.drmDevice);
            modifiers = WTF::move(other.modifiers);
            gbmDevice = WTF::move(other.gbmDevice);
#endif
            return *this;
        }
'''),
)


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


GBM_INCLUDES_OLD = '#include <epoxy/egl.h>\n#include <gbm.h>\n'
GBM_INCLUDES_NEW = '#include <epoxy/egl.h>\n#include <epoxy/gl.h>\n#include <cstring>\n#include <gbm.h>\n'
SURFACELESS_ENTRYPOINT_OLD = '    if (GLContext::isExtensionSupported(extensions, "EGL_EXT_platform_base"))\n        glDisplay = GLDisplay::create(eglGetPlatformDisplayEXT(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr));\n    else if (GLContext::isExtensionSupported(extensions, "EGL_KHR_platform_base"))\n        glDisplay = GLDisplay::create(eglGetPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr));\n'
SURFACELESS_ENTRYPOINT_NEW = '    if (GLContext::isExtensionSupported(extensions, "EGL_EXT_platform_base")) {\n        auto getPlatformDisplay = reinterpret_cast<PFNEGLGETPLATFORMDISPLAYEXTPROC>(eglGetProcAddress("eglGetPlatformDisplayEXT"));\n        if (getPlatformDisplay)\n            glDisplay = GLDisplay::create(getPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr));\n    } else if (GLContext::isExtensionSupported(extensions, "EGL_KHR_platform_base")) {\n        auto getPlatformDisplay = reinterpret_cast<PFNEGLGETPLATFORMDISPLAYPROC>(eglGetProcAddress("eglGetPlatformDisplay"));\n        if (getPlatformDisplay)\n            glDisplay = GLDisplay::create(getPlatformDisplay(EGL_PLATFORM_SURFACELESS_MESA, EGL_DEFAULT_DISPLAY, nullptr));\n    }\n'


# Reviewed pbuffer series ceb7be48b4de469416ea9e513ccffb79490ab404.
# Each edit uses line offsets into the exact generated preimage, with both
# whole-file identities pinned. All files are staged before any write.
BINDING_LIFETIME_EDITS = [(Path("Source/WebCore/platform/graphics/egl/GLContext.cpp"),
  '85cdc0f24947d16cc8c3eac275192d3e5140948bb1827cfd2e8011a19475106d',
  'd6b5f1d6b2af69b04db5ee8cae4cf5c7658e349f0eeec08979f212c01edf7e98',
  [(434,
    441,
    '        ScopedGLContextCurrent scopedCurrent(*this);\n'
    '        if (scopedCurrent.didMakeCurrent() && !enableDebugLogging()) {\n'),
   (446, 449, ''),
   (466,
    467,
    '                // A failed makeCurrent, or a switch to another context, leaves\n'
    '                // the other binding intact. Do not unbind a context we do not own.\n'
    '                if (eglGetCurrentDisplay() == eglDisplay && eglGetCurrentContext() == m_context)\n'
    '                    eglMakeCurrent(eglDisplay, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);\n'),
   (534,
    535,
    '    auto display = m_display.get();\n'
    '    if (!display || display->eglDisplay() == EGL_NO_DISPLAY)\n'
    '        return false;\n'
    '\n'
    '    // Wrapper bookkeeping can be stale when external EGL code changes the\n'
    '    // current binding, including changing only the read or draw surface.\n'
    '    if (isCurrent() && current() == this && eglGetCurrentSurface(EGL_DRAW) == m_surface && '
    'eglGetCurrentSurface(EGL_READ) == m_surface)\n'),
   (537, 541, ''),
   (542,
    542,
    '    if (context && context->type() == GLContextWrapper::Type::Native && !current()) {\n'
    '        context->didUnmakeContextCurrent();\n'
    '        context = nullptr;\n'
    '    }\n'
    '\n'
    '    // ANGLE has separate EGL bookkeeping and must be explicitly deactivated.\n'),
   (543, 545, '    if (isSwitchingFromANGLE && !context->unmakeCurrentImpl())\n        return false;\n'),
   (546, 548, '    if (eglMakeCurrent(display->eglDisplay(), m_surface, m_surface, m_context)) {\n'),
   (552,
    555,
    '    // A failed native activation must not leave a failed ANGLE restoration\n'
    '    // advertised as current in the wrapper.\n'
    '    if (isSwitchingFromANGLE && !context->makeCurrentImpl())\n'
    '        context->didUnmakeContextCurrent();\n'),
   (565,
    566,
    '    if (!display || display->eglDisplay() == EGL_NO_DISPLAY)\n'
    '        return false;\n'
    '\n'
    '    if (eglGetCurrentDisplay() != display->eglDisplay() || eglGetCurrentContext() != m_context) {\n'
    '        didUnmakeContextCurrent();\n'
    '        return true;\n'
    '    }\n'
    '\n'
    '    if (eglMakeCurrent(display->eglDisplay(), EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT)) {\n'),
   (576,
    579,
    '    if (!context || context->type() != GLContextWrapper::Type::Native)\n'
    '        return nullptr;\n'
    '\n'
    '    auto* nativeContext = static_cast<GLContext*>(context);\n'
    '    auto display = nativeContext->m_display.get();\n'
    '    if (!display || display->eglDisplay() == EGL_NO_DISPLAY || eglGetCurrentDisplay() != '
    'display->eglDisplay() || eglGetCurrentContext() != nativeContext->m_context)\n'
    '        return nullptr;\n'
    '\n'
    '    return nativeContext;\n'),
   (662,
    662,
    'GLContext::ScopedContextState::ScopedContextState()\n'
    '    : wrapper(GLContextWrapper::currentContext())\n'
    '    , display(eglGetCurrentDisplay())\n'
    '    , context(eglGetCurrentContext())\n'
    '    , readSurface(eglGetCurrentSurface(EGL_READ))\n'
    '    , drawSurface(eglGetCurrentSurface(EGL_DRAW))\n'
    '{\n'
    '    if (wrapper && wrapper->type() == GLContextWrapper::Type::Native && !GLContext::current())\n'
    '        wrapper = nullptr;\n'
    '}\n'
    '\n'
    'void GLContext::ScopedContextState::restore(GLContext& active)\n'
    '{\n'
    '    if (wrapper && wrapper->type() == GLContextWrapper::Type::Angle) {\n'
    '        if (!active.unmakeContextCurrent())\n'
    '            return;\n'
    '        if (wrapper->makeCurrentImpl())\n'
    '            wrapper->didMakeContextCurrent();\n'
    '        else\n'
    '            RELEASE_LOG_INFO(Compositing, "Cannot restore previous ANGLE context.");\n'
    '        return;\n'
    '    }\n'
    '\n'
    '    if (context == EGL_NO_CONTEXT) {\n'
    '        active.unmakeContextCurrent();\n'
    '        return;\n'
    '    }\n'
    '\n'
    '    // Preserve the exact binding, rather than normalizing the read and draw\n'
    "    // surfaces through the native wrapper's ordinary makeCurrent method.\n"
    '    if (!eglMakeCurrent(display, drawSurface, readSurface, context)) {\n'
    '        RELEASE_LOG_INFO(Compositing, "Cannot restore previous EGL context: %s.", lastErrorString());\n'
    '        return;\n'
    '    }\n'
    '\n'
    '    if (wrapper)\n'
    '        wrapper->didMakeContextCurrent();\n'
    '    else if (auto* tracked = GLContextWrapper::currentContext())\n'
    '        tracked->didUnmakeContextCurrent();\n'
    '}\n'
    '\n'),
   (664, 664, '    , m_didMakeCurrent(m_context->makeContextCurrent())\n'),
   (665, 676, ''),
   (680,
    680,
    '    if (m_didMakeCurrent)\n'
    '        m_previous.restore(*m_context);\n'
    '    // Destroy only after restoring the old binding. The context destructor\n'
    '    // must not unbind another context (including the restored one).\n'),
   (681, 686, ''),
   (690, 690, '    , m_didMakeCurrent(m_context.makeContextCurrent())\n'),
   (691, 702, ''),
   (706, 715, '    if (m_didMakeCurrent)\n        m_previous.restore(m_context);\n')]),
 (Path("Source/WebCore/platform/graphics/egl/GLContext.h"),
  'dd64e7d8f175ab11506210ce13df25e9ea8a74a3d9e9f50ea25a207ffdb25f71',
  '768467fc019a31b8624ca4d93294b82e0e960b57b748595b8966f5b5f77ea61a',
  [(110,
    110,
    'private:\n'
    '    struct ScopedContextState {\n'
    '        ScopedContextState();\n'
    '        void restore(GLContext&);\n'
    '        GLContextWrapper* wrapper;\n'
    '        EGLDisplay display;\n'
    '        EGLContext context;\n'
    '        EGLSurface readSurface;\n'
    '        EGLSurface drawSurface;\n'
    '    };\n'
    '\n'
    'public:\n'),
   (116, 123, '        ScopedContextState m_previous;\n'),
   (124, 124, '        bool m_didMakeCurrent;\n'),
   (131, 131, '        bool didMakeCurrent() const { return m_didMakeCurrent; }\n'),
   (132, 139, '        ScopedContextState m_previous;\n'),
   (140, 140, '        bool m_didMakeCurrent;\n')]),
 (Path("Source/WebCore/platform/graphics/egl/GLDisplay.cpp"),
  '4292d52d67d77720ddaf3d494ecd4c4f1582a980d924e79d0eb55bf1c2ef7add',
  'ca72067738165531e1346104a7aa39731ba47b7d45ba98fbaf42a3101cabd5d0',
  [(125,
    126,
    '    if (eglGetCurrentDisplay() == display)\n'
    '        eglMakeCurrent(display, EGL_NO_SURFACE, EGL_NO_SURFACE, EGL_NO_CONTEXT);\n')])]


def plan_bootstrap(root: Path) -> dict[Path, str]:
    replacements = {}
    for source, old, new in ((SOURCE, OLD, NEW),
                             (SOURCE, SURFACELESS_ENTRYPOINT_OLD, SURFACELESS_ENTRYPOINT_NEW),
                             (GBM_SOURCE, GBM_INCLUDES_OLD, GBM_INCLUDES_NEW),
                             (GBM_SOURCE, GBM_OLD, GBM_NEW),
                             (GBM_SOURCE, GBM_EXTENSION_OLD, GBM_EXTENSION_NEW),
                             (GBM_SOURCE, GBM_FINAL_OLD, GBM_FINAL_NEW),
                             (WEBPROCESS_SOURCE, WEBPROCESS_OLD, WEBPROCESS_NEW),
                             (GPU_PROCESS_SOURCE, GPU_PROCESS_OLD, GPU_PROCESS_NEW),
                             *DRM_POLICY_REPLACEMENTS,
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
                             (GST_PLATFORM_SOURCE, GST_PLATFORM_OLD, GST_PLATFORM_NEW)):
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
    return replacements


def plan_binding_lifetime(root: Path, replacements: dict[Path, str]) -> None:
    for source, before_hash, after_hash, edits in BINDING_LIFETIME_EDITS:
        path = root / source
        content = replacements[path] if path in replacements else path.read_text()
        digest = hashlib.sha256(content.encode()).hexdigest()
        if digest == after_hash:
            continue
        if digest != before_hash:
            raise ValueError(f"unexpected WPE 2.54.2 binding lifetime source: {source}")
        lines = content.splitlines(keepends=True)
        for start, end, replacement in reversed(edits):
            lines[start:end] = [replacement]
        candidate = "".join(lines)
        if hashlib.sha256(candidate.encode()).hexdigest() != after_hash:
            raise ValueError(f"incorrect WPE 2.54.2 binding lifetime postimage: {source}")
        replacements[path] = candidate


def apply(root: Path) -> bool:
    replacements = plan_bootstrap(root)
    plan_binding_lifetime(root, replacements)
    # Validate every source and lifetime postimage before writing any file.
    for path, content in replacements.items():
        path.write_text(content)
    return bool(replacements)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source_root", type=Path)
    args = parser.parse_args()
    print("WPE_EGL_PATCH=" + ("APPLIED" if apply(args.source_root) else "ALREADY_APPLIED"))
