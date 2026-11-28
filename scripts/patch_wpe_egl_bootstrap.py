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
WEBPROCESS_SOURCE = Path("Source/WebKit/WebProcess/glib/WebProcessGLib.cpp")
WEBPROCESS_OLD = '''                PlatformDisplay::setSharedDisplay(PlatformDisplayGBM::create(device->device()));
                return;
'''
WEBPROCESS_NEW = '''                if (auto display = PlatformDisplayGBM::create(device->device())) {
                    PlatformDisplay::setSharedDisplay(WTF::move(display));
                    return;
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


def apply(root: Path) -> bool:
    replacements = {}
    for source, old, new in ((SOURCE, OLD, NEW),
                             (GBM_SOURCE, GBM_OLD, GBM_NEW),
                             (WEBPROCESS_SOURCE, WEBPROCESS_OLD, WEBPROCESS_NEW),
                             (DRM_MANAGER_SOURCE, DRM_MANAGER_OLD, DRM_MANAGER_NEW),
                             (DRM_MAIN_SOURCE, DRM_MAIN_OLD, DRM_MAIN_NEW),
                             (DRM_MAIN_SOURCE, DRM_NO_EGL_OLD, DRM_NO_EGL_NEW)):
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
