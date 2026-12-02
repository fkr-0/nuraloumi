#!/usr/bin/env python3
"""Fail-closed source guards for the WPE 2.54.2 EGL display fix."""

import tempfile
import unittest
from pathlib import Path

from patch_wpe_egl_bootstrap import (NEW, OLD, SOURCE, GBM_SOURCE, GBM_OLD,
                                     GBM_NEW, GBM_EXTENSION_OLD, GBM_EXTENSION_NEW,
                                     WEBPROCESS_SOURCE, WEBPROCESS_OLD,
                                     WEBPROCESS_NEW, DRM_MANAGER_SOURCE,
                                     DRM_MANAGER_OLD, DRM_MANAGER_NEW,
                                     DRM_MAIN_SOURCE, DRM_MAIN_OLD,
                                     DRM_MAIN_NEW, DRM_NO_EGL_OLD,
                                     DRM_NO_EGL_NEW, DRM_NULL_RENDER_OLD,
                                     DRM_NULL_RENDER_NEW, GL_CONTEXT_SOURCE,
                                     GL_CONTEXT_OLD, GL_CONTEXT_NEW, GST_PLATFORM_SOURCE,
                                     GST_PLATFORM_OLD, GST_PLATFORM_NEW,
                                     GST_EGL_INCLUDE_OLD, GST_EGL_INCLUDE_NEW,
                                     GL_DISPLAY_SOURCE, GL_DISPLAY_OLD, GL_DISPLAY_NEW,
                                     GL_DISPLAY_HEADER_SOURCE, GL_DISPLAY_HEADER_OLD,
                                     GL_DISPLAY_HEADER_NEW, GL_CONFIG_OLD,
                                     GL_CONFIG_NEW, GL_SOFTWARE_NAME_OLD,
                                     GL_SOFTWARE_NAME_NEW, GL_SOFTWARE_DEVICE_OLD,
                                     GL_SOFTWARE_DEVICE_NEW, GL_SOFTWARE_CONTEXT_OLD,
                                     GL_SOFTWARE_CONTEXT_NEW, WPE_WAYLAND_SOURCE,
                                     WPE_WAYLAND_FEEDBACK_OLD,
                                     WPE_WAYLAND_FEEDBACK_NEW, GBM_FINAL_OLD,
                                     GBM_FINAL_NEW, GPU_PROCESS_SOURCE, GPU_PROCESS_OLD,
                                     GPU_PROCESS_NEW, EXTENSION_TOKEN_OLD,
                                     EXTENSION_TOKEN_NEW, apply)


class EGLBootstrapTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.source = self.root / SOURCE
        self.source.parent.mkdir(parents=True)
        for source, content in ((GBM_SOURCE, GBM_OLD + GBM_EXTENSION_OLD + GBM_FINAL_OLD),
                                (WEBPROCESS_SOURCE, WEBPROCESS_OLD),
                                (GPU_PROCESS_SOURCE, GPU_PROCESS_OLD),
                                (DRM_MANAGER_SOURCE, DRM_MANAGER_OLD),
                                (GL_CONTEXT_SOURCE, GL_CONTEXT_OLD + GL_CONFIG_OLD + EXTENSION_TOKEN_OLD),
                                (GL_DISPLAY_SOURCE, GL_DISPLAY_OLD + GL_SOFTWARE_NAME_OLD + GL_SOFTWARE_DEVICE_OLD + GL_SOFTWARE_CONTEXT_OLD),
                                (GL_DISPLAY_HEADER_SOURCE, GL_DISPLAY_HEADER_OLD),
                                (WPE_WAYLAND_SOURCE, WPE_WAYLAND_FEEDBACK_OLD),
                                (GST_PLATFORM_SOURCE, GST_EGL_INCLUDE_OLD + GST_PLATFORM_OLD),
                                (DRM_MAIN_SOURCE, DRM_MAIN_OLD + DRM_NO_EGL_OLD + DRM_NULL_RENDER_OLD)):
            path = self.root / source
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)

    def test_original_crashing_source_is_repaired_and_idempotent(self):
        self.source.write_text("start\n" + OLD + "end\n")
        self.assertTrue(apply(self.root))
        self.assertIn(NEW, self.source.read_text())
        self.assertNotIn("CRASH();", self.source.read_text())
        self.assertFalse(apply(self.root))

    def test_wrong_platform_source_is_rejected_without_mutation(self):
        self.source.write_text("eglGetPlatformDisplayEXT(EGL_PLATFORM_WAYLAND_EXT, 0, nullptr);\n")
        before = self.source.read_bytes()
        with self.assertRaisesRegex(ValueError, "unexpected WPE"):
            apply(self.root)
        self.assertEqual(self.source.read_bytes(), before)

    def test_ambiguous_source_is_rejected(self):
        self.source.write_text(OLD + OLD)
        with self.assertRaisesRegex(ValueError, "unexpected WPE"):
            apply(self.root)

    def test_gbm_failure_and_webprocess_fallback_are_guarded(self):
        self.source.write_text(OLD)
        gbm = self.root / GBM_SOURCE
        webprocess = self.root / WEBPROCESS_SOURCE
        apply(self.root)
        self.assertIn(GBM_NEW, gbm.read_text())
        self.assertIn(WEBPROCESS_NEW, webprocess.read_text())
        self.assertIn("if (display->sharingGLContext())", webprocess.read_text())
        self.assertIn(GBM_FINAL_NEW, gbm.read_text())
        self.assertIn("GLContext::ScopedGLContextCurrent scopedCurrent", gbm.read_text())
        self.assertIn("!display->glDisplay().isSoftwareRendered()", gbm.read_text())
        self.assertIn("eglGetCurrentDisplay() == display->glDisplay().eglDisplay()", gbm.read_text())
        self.assertIn("eglGetCurrentContext() == context->platformContext()", gbm.read_text())

    def test_failed_render_node_tries_primary_node(self):
        self.source.write_text(OLD)
        manager = self.root / DRM_MANAGER_SOURCE
        apply(self.root)
        patched = manager.read_text()
        self.assertIn(DRM_MANAGER_NEW, patched)
        self.assertIn("if (*m_mainDevice.gbmRenderNode)", patched)
        self.assertNotIn("return *m_mainDevice.gbmRenderNode;\n        }\n        // Fallback", patched)

    def test_primary_only_drm_device_is_not_discarded(self):
        self.source.write_text(OLD)
        primary = self.root / DRM_MAIN_SOURCE
        apply(self.root)
        self.assertIn(DRM_MAIN_NEW, primary.read_text())
        self.assertIn("return !hasRenderNode;", primary.read_text())
        self.assertNotIn(DRM_MAIN_OLD, primary.read_text())

    def test_missing_ui_egl_display_still_enumerates_drm(self):
        self.source.write_text(OLD)
        primary = self.root / DRM_MAIN_SOURCE
        apply(self.root)
        self.assertIn(DRM_NO_EGL_NEW, primary.read_text())
        self.assertNotIn(DRM_NO_EGL_OLD, primary.read_text())

    def test_primary_only_egl_device_preserves_primary_node(self):
        self.source.write_text(OLD)
        primary = self.root / DRM_MAIN_SOURCE
        self.assertIn("if (!mainDevice->renderNode.isNull()) {", primary.read_text())
        apply(self.root)
        self.assertIn(DRM_NULL_RENDER_NEW, primary.read_text())
        self.assertNotIn(DRM_NULL_RENDER_OLD, primary.read_text())
        self.assertIn("else if (!mainDevice->renderNode.isNull())", primary.read_text())

    def test_gbm_egl_context_can_use_gpu_pbuffer_fallback(self):
        self.source.write_text(OLD)
        context = self.root / GL_CONTEXT_SOURCE
        self.assertIn(GL_CONTEXT_OLD, context.read_text())
        apply(self.root)
        text = context.read_text()
        self.assertIn(GL_CONTEXT_NEW, text)
        self.assertIn("case Target::GBM:\n        // Keep the GPU-backed", text)
        self.assertIn("case Target::Surfaceless:\n        // The standalone surfaceless", text)

    def test_mesa_only_gbm_platform_extension_is_supported(self):
        self.source.write_text(OLD)
        gbm = self.root / GBM_SOURCE
        self.assertIn(GBM_EXTENSION_OLD, gbm.read_text())
        apply(self.root)
        self.assertIn(GBM_EXTENSION_NEW, gbm.read_text())
        self.assertNotIn(GBM_EXTENSION_OLD, gbm.read_text())
        self.assertIn('eglGetProcAddress("eglGetPlatformDisplayEXT")', gbm.read_text())
        self.assertIn('eglGetProcAddress("eglGetPlatformDisplay")', gbm.read_text())
        self.assertNotIn('"EGL_KHR_platform_base"', gbm.read_text())

    def test_invalid_wrapped_gstreamer_context_is_not_published(self):
        self.source.write_text(OLD)
        gst = self.root / GST_PLATFORM_SOURCE
        self.assertIn("m_gstGLContext = adoptGRef(", gst.read_text())
        apply(self.root)
        patched = gst.read_text()
        self.assertIn(GST_PLATFORM_NEW, patched)
        self.assertIn(GST_EGL_INCLUDE_NEW, patched)
        self.assertIn("eglGetCurrentContext() != context->platformContext()", patched)
        self.assertIn("eglGetCurrentDisplay() != eglDisplay()", patched)
        self.assertIn("gst_gl_context_get_current()", patched)
        self.assertIn("if (!deactivated)", patched)
        self.assertIn("#if USE(LIBEPOXY)", patched)
        self.assertIn('error.get() ? error->message : "no error detail"', patched)
        self.assertNotIn(GST_PLATFORM_OLD, patched)

    def test_egl_display_is_initialized_once_with_checked_version(self):
        self.source.write_text(OLD)
        display = self.root / GL_DISPLAY_SOURCE
        header = self.root / GL_DISPLAY_HEADER_SOURCE
        self.assertEqual(display.read_text().count("eglInitialize("), 2)
        apply(self.root)
        self.assertIn(GL_DISPLAY_NEW, display.read_text())
        self.assertIn(GL_DISPLAY_HEADER_NEW, header.read_text())
        self.assertEqual(display.read_text().count("eglInitialize("), 1)
        self.assertNotIn(GL_DISPLAY_OLD, display.read_text())

    def test_egl_config_selection_ignores_unreturned_configs_and_invalid_attributes(self):
        self.source.write_text(OLD)
        context = self.root / GL_CONTEXT_SOURCE
        self.assertIn(GL_CONFIG_OLD, context.read_text())
        apply(self.root)
        patched = context.read_text()
        self.assertIn(GL_CONFIG_NEW, patched)
        self.assertIn("count <= 0", patched)
        self.assertIn("numberConfigsReturned <= 0 || numberConfigsReturned > count", patched)
        self.assertIn("configs.shrink(numberConfigsReturned);", patched)
        self.assertIn("if (!eglGetConfigAttrib(display, value, EGL_RED_SIZE", patched)

    def test_softpipe_is_detected_as_software_renderer(self):
        self.source.write_text(OLD)
        display = self.root / GL_DISPLAY_SOURCE
        self.assertNotIn('"softpipe"_s', display.read_text())
        apply(self.root)
        self.assertIn(GL_SOFTWARE_NAME_NEW, display.read_text())

    def test_non_cpu_egl_device_does_not_hide_software_gl_renderer(self):
        self.source.write_text(OLD)
        display = self.root / GL_DISPLAY_SOURCE
        self.assertIn(GL_SOFTWARE_DEVICE_OLD, display.read_text())
        apply(self.root)
        self.assertIn(GL_SOFTWARE_DEVICE_NEW, display.read_text())
        self.assertNotIn(GL_SOFTWARE_DEVICE_OLD, display.read_text())

    def test_gl_renderer_name_is_not_read_from_foreign_egl_context(self):
        self.source.write_text(OLD)
        display = self.root / GL_DISPLAY_SOURCE
        self.assertIn(GL_SOFTWARE_CONTEXT_OLD, display.read_text())
        apply(self.root)
        self.assertIn(GL_SOFTWARE_CONTEXT_NEW, display.read_text())
        self.assertNotIn(GL_SOFTWARE_CONTEXT_OLD, display.read_text())
        # Falsifying negative: missing/foreign current context must not be
        # accepted as a positively identified GPU renderer.
        self.assertIn("Unknown renderer identity is not positive evidence", display.read_text())
        self.assertTrue(GL_SOFTWARE_CONTEXT_NEW.rstrip().endswith("return true;"))

    def test_malformed_wayland_dmabuf_feedback_is_rejected(self):
        self.source.write_text(OLD)
        wayland = self.root / WPE_WAYLAND_SOURCE
        self.assertIn(WPE_WAYLAND_FEEDBACK_OLD, wayland.read_text())
        apply(self.root)
        self.assertIn(WPE_WAYLAND_FEEDBACK_NEW, wayland.read_text())
        self.assertNotIn(WPE_WAYLAND_FEEDBACK_OLD, wayland.read_text())
        self.assertIn('|| !device->data', wayland.read_text())

    def test_gpu_process_never_installs_null_display(self):
        self.source.write_text(OLD)
        self.assertTrue(apply(self.root))
        gpu = (self.root / GPU_PROCESS_SOURCE).read_text()
        self.assertIn(GPU_PROCESS_NEW, gpu)
        self.assertNotIn(GPU_PROCESS_OLD, gpu)
        self.assertFalse(apply(self.root))

    def test_extension_matching_checks_both_token_boundaries(self):
        self.source.write_text(OLD)
        self.assertTrue(apply(self.root))
        context = (self.root / GL_CONTEXT_SOURCE).read_text()
        self.assertIn(EXTENSION_TOKEN_NEW, context)
        self.assertNotIn(EXTENSION_TOKEN_OLD, context)

    def test_new_gpu_process_source_drift_does_not_partially_patch(self):
        self.source.write_text(OLD)
        (self.root / GPU_PROCESS_SOURCE).write_text("unexpected source")
        before = {p: p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        with self.assertRaisesRegex(ValueError, "unexpected WPE"):
            apply(self.root)
        self.assertEqual(before, {p: p.read_bytes() for p in before})

    def test_gbm_source_drift_leaves_all_files_untouched(self):
        self.source.write_text(OLD)
        gbm = self.root / GBM_SOURCE
        gbm.write_text("unexpected GBM implementation")
        webprocess = self.root / WEBPROCESS_SOURCE
        before = (self.source.read_bytes(), gbm.read_bytes(), webprocess.read_bytes())
        with self.assertRaisesRegex(ValueError, "unexpected WPE"):
            apply(self.root)
        self.assertEqual(before, (self.source.read_bytes(), gbm.read_bytes(), webprocess.read_bytes()))


if __name__ == "__main__":
    unittest.main()
