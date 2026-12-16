"""Fail-closed contract for the long-running ARMv7/musl WPE candidate job."""

from pathlib import Path
import hashlib
import io
import re
import shutil
import subprocess
import tarfile
import tempfile
import textwrap
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/nurabrowser-wpe-musl-producer.yml"
BUILDER = ROOT / "scripts/ci-build-nurabrowser-wpe-musl.sh"
CHECKPOINT = ROOT / "scripts/ci-wpe-checkpoint.sh"
FAKE_SHA = "a" * 40


class WpeMuslProducerCiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.builder = BUILDER.read_text(encoding="utf-8")

    def test_native_producer_requires_gpu_media_contract(self):
        # A successful video-disabled build is not a GPU-media artifact.
        self.assertIn("-e CI_WPE_MEDIA=", self.workflow)
        for flag in ("USE_GSTREAMER_GL", "USE_GSTREAMER", "USE_GBM", "USE_LIBDRM", "ENABLE_VIDEO"):
            self.assertIn(f"$feature:BOOL=ON", self.builder)
            self.assertIn(flag, self.builder)
        self.assertIn('python3 /work/scripts/patch_wpe_egl_bootstrap.py', self.builder)

    def test_webcodecs_caps_gate_runs_before_build(self):
        gate = 'python3 /work/scripts/test_webcodecs_gstreamer_dimensions.py /out/src/wpewebkit-2.54.2 --require-armv7'
        self.assertIn(gate, self.builder)
        self.assertLess(self.builder.index('wpe-source-profile.sh apply'), self.builder.index(gate))
        self.assertLess(self.builder.index(gate), self.builder.index('cmake --build /out/build/webkit'))
        self.assertIn('scripts/test_webcodecs_gstreamer_dimensions.py', self.workflow)
        self.assertIn('scripts/webcodecs-gstreamer-dimensions-test.cpp', self.workflow)

    def test_tegra2_baseline_jit_and_source_patches(self):
        self.assertIn('-DENABLE_JIT="$target_jit" -DENABLE_DFG_JIT=OFF', self.builder)
        self.assertIn("-mcpu=cortex-a9 -mfpu=vfpv3-d16", self.builder)
        self.assertIn('ENABLE_JIT:BOOL=$target_jit', self.builder)
        self.assertIn("grep -Fx 'ENABLE_DFG_JIT:BOOL=OFF'", self.builder)
        lane_a = self.builder.index("python3 /work/scripts/patch_wpe_egl_bootstrap.py")
        apply = self.builder.index("sh /work/scripts/wpe-source-profile.sh apply")
        self.assertLess(lane_a, apply)
        self.assertNotIn("*.patch", self.builder)
        self.assertIn('profile_sha256=$profile_sha256', self.builder)
        self.assertIn('cmp /out/SOURCE-PROFILE.txt /out/SOURCE-PROFILE.applied', self.builder)
        self.assertIn('SOURCE-PROFILE.txt', self.workflow)
        patch = ROOT / "patches/wpewebkit-2.54.2/0003-jsc-reenable-armv7-baseline-jit.patch"
        self.assertNotIn("jitEnabledByDefault()", patch.read_text())

    def test_profile_matrix_and_fail_closed(self):
        import itertools
        import os
        names = ("CI_WPE_DEPTH_PATCH", "CI_WPE_LIVE_PATCH", "CI_WPE_BASELINE_JIT")
        patches = sorted((ROOT / "patches/wpewebkit-2.54.2").glob("000[123]-*.patch"))
        self.assertEqual(len(patches), 3)
        diagnostic = ROOT / "patches/wpewebkit-2.54.2/0004-texturemapper-repaint-discriminator.patch"
        diag_line = "patch=" + diagnostic.name + " " + hashlib.sha256(diagnostic.read_bytes()).hexdigest()
        caps = ROOT / "patches/wpewebkit-2.54.2/0009-webcodecs-gstreamer-typed-dimensions.patch"
        caps_line = "patch=" + caps.name + " " + hashlib.sha256(caps.read_bytes()).hexdigest()
        def plan(options, root=ROOT):
            env = {k:v for k,v in os.environ.items() if k not in names}
            env.update(options)
            return subprocess.run(
                ["sh", str(ROOT / "scripts/wpe-source-profile.sh"), "plan", str(root)],
                env=env, capture_output=True, text=True, timeout=5,
            )
        self.assertEqual(plan({}).stdout, plan(dict(zip(names, "100"))).stdout)
        profiles = set()
        for bits in itertools.product("01", repeat=3):
            result = plan(dict(zip(names, bits)))
            self.assertEqual(result.returncode, 0, result.stderr)
            expected = [
                "patch=" + p.name + " " + hashlib.sha256(p.read_bytes()).hexdigest()
                for p, bit in zip(patches, bits) if bit == "1"
            ]
            self.assertEqual([x for x in result.stdout.splitlines() if x.startswith("patch=")], expected + [diag_line, caps_line])
            self.assertIn("cmake_jit=" + ("ON" if bits[2] == "1" else "OFF"), result.stdout)
            self.assertIn("runtime_jit_default=OFF", result.stdout)
            profiles.add(result.stdout)
        self.assertEqual(len(profiles), 8)
        for name in names:
            self.assertNotEqual(plan({name: "yes"}).returncode, 0)
            self.assertNotEqual(plan({name: ""}).returncode, 0)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / "patches/wpewebkit-2.54.2"
            dest.mkdir(parents=True)
            shutil.copyfile(patches[0], dest / patches[0].name)
            shutil.copyfile(diagnostic, dest / diagnostic.name)
            shutil.copyfile(caps, dest / caps.name)
            (dest / "9999-unselected.patch").write_text("not a real patch")
            self.assertEqual(plan({}, root).stdout, plan({}).stdout)
            self.assertNotEqual(plan({names[2]: "1"}, root).returncode, 0)

    def test_media_followup_profile_requires_presentation_and_preserves_defaults(self):
        import os
        flags = ("CI_WPE_DEPTH_PATCH", "CI_WPE_LIVE_PATCH", "CI_WPE_BASELINE_JIT",
                 "CI_WPE_PRESENTATION_TRACE", "CI_WPE_MEDIA_FOLLOWUP_TRACE")
        def plan(presentation, followup):
            env = {k: v for k, v in os.environ.items() if k not in flags}
            env.update(dict(zip(flags, ("1", "0", "0", presentation, followup))))
            return subprocess.run(["sh", str(ROOT / "scripts/wpe-source-profile.sh"),
                                   "plan", str(ROOT)], env=env, capture_output=True, text=True)
        for presentation, followup, expected in (("0", "0", [1, 4, 9]),
                                                  ("1", "0", [1, 4, 5, 8, 9]),
                                                  ("1", "1", [1, 4, 5, 6, 7, 8, 9])):
            result = plan(presentation, followup)
            self.assertEqual(result.returncode, 0, result.stderr)
            actual = [int(line[6:10]) for line in result.stdout.splitlines()
                      if line.startswith("patch=")]
            self.assertEqual(actual, expected)
        for presentation, followup in (("0", "1"), ("1", "invalid"), ("1", "")):
            self.assertNotEqual(plan(presentation, followup).returncode, 0)
        self.assertIn("inputs.media_followup_trace", self.workflow)
        self.assertIn("-e CI_WPE_MEDIA_FOLLOWUP_TRACE=", self.workflow)
        self.assertIn("ea286221f96f08ad70f18733188b713f753814a44da21ee7e3abe3cdfc01e7d7",
                      plan("1", "1").stdout)

    def test_build_is_bounded_and_preserves_failure_status(self):
        for part in (
            "timeout-minutes: 360",
            "timeout --signal=TERM --kill-after=120s 270m",
            "statuses=(",
            "PIPESTATUS[@]",
            "builder_rc=",
            "log_rc=",
            "Docker-CID.txt",
            "docker rm --force",
            "BUILD-LOG.txt",
            "BUILD-STATUS.txt",
            "qualification=UNQUALIFIED",
            "if test \"$builder_rc\" -ne 0 || test \"$log_rc\" -ne 0",
        ):
            self.assertIn(part, self.workflow)

    def test_arm64_kernel_must_not_be_mistaken_for_armv7_userspace(self):
        # The native AArch32 container inherits the host kernel's aarch64 uname.
        # WPE 2.54.2 WebKitCommon explicitly supports FORCE_32BIT on Arm64.
        for part in (
            "-DFORCE_32BIT=ON -DUSE_MIMALLOC=ON -DUSE_SYSTEM_MALLOC=OFF",
            "CMAKE_SYSTEM_PROCESSOR:INTERNAL=armv7l",
            "USE_MIMALLOC:BOOL=ON",
            "USE_SYSTEM_MALLOC:BOOL=OFF",
            "WPE CMake did not select the ARMv7 target processor",
            "WPE CMake did not select the ARMv7 mimalloc backend",
            "cmake --build /out/build/webkit --target WPEPlatformHeadless --parallel 2",
        ):
            self.assertIn(part, self.builder)
        # Reject the old configuration before spending time on Ninja.
        self.assertLess(
            self.builder.index("CMAKE_SYSTEM_PROCESSOR:INTERNAL=armv7l"),
            self.builder.index("cmake --build /out/build/webkit"),
        )
        self.assertLess(
            self.builder.index("--target WPEPlatformHeadless --parallel 2"),
            self.builder.index("cmake --build /out/build/webkit --parallel 2"),
        )

    def test_gpu_media_defaults_in_real_cmake_invocation(self):
        invocation = self.builder.split("cmake -S /out/src/wpewebkit-2.54.2", 1)[1].split("\n# Fail before", 1)[0]
        for feature, variable in (("ENABLE_VIDEO", "media_video"), ("ENABLE_WEB_AUDIO", "media_audio"),
                                  ("USE_GSTREAMER", "media_gstreamer"), ("USE_GSTREAMER_GL", "media_gstreamer"),
                                  ("USE_GBM", "target_gbm"), ("USE_LIBDRM", "target_libdrm")):
            self.assertIn(f'-D{feature}="$' + variable + '"', invocation)
        self.assertIn("no-video build requires CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC=1", self.builder)
        self.assertIn("patch_wpe_egl_bootstrap.py", self.builder)
        self.assertIn("media_missing=gstgl_context_frame_advance", self.builder)

    def test_mode_preflight_defaults_and_fail_closed(self):
        import os
        gate = self.builder.split('case "${CI_WPE_RESUME-0}"', 1)[1].split("# Validate independent profile options", 1)[0]
        gate = 'case "${CI_WPE_RESUME-0}"' + gate
        flags = ("CI_WPE_MEDIA", "CI_WPE_GPU_GBM", "CI_WPE_RESUME", "CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC")
        with tempfile.TemporaryDirectory() as tmp:
            gate = gate.replace("/out/", tmp + "/")
            def check(**options):
                env = {k:v for k,v in os.environ.items() if k not in flags}
                env.update(options)
                return subprocess.run(["sh", "-ec", gate + '\nprintf "%s %s %s %s %s\\n" "$media_video" "$media_audio" "$media_gstreamer" "$target_gbm" "$target_libdrm"'],
                                      env=env, capture_output=True, text=True, timeout=5)
            self.assertEqual(check().stdout.strip(), "ON ON ON OFF OFF")
            self.assertEqual(check(CI_WPE_GPU_GBM="1").stdout.strip(), "ON ON ON ON ON")
            self.assertEqual(check(CI_WPE_MEDIA="0", CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC="1").stdout.strip(), "OFF OFF OFF OFF OFF")
            self.assertNotEqual(check(CI_WPE_MEDIA="0").returncode, 0)
            self.assertNotEqual(check(CI_WPE_RESUME="1").returncode, 0)
            self.assertNotEqual(check(CI_WPE_MEDIA="0", CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC="1",
                                      CI_WPE_GPU_GBM="1", CI_WPE_RESUME="1").returncode, 0)
            for flag in flags:
                for value in ("", "yes", "2"):
                    self.assertNotEqual(check(**{flag: value}).returncode, 0, (flag, value))
            (Path(tmp) / "build" / "webkit").mkdir(parents=True)
            self.assertNotEqual(check().returncode, 0)

    def test_gpu_cache_gate_falsifies_disabled_or_missing_features(self):
        for features in ("ENABLE_VIDEO ENABLE_WEB_AUDIO USE_GSTREAMER USE_GSTREAMER_GL", "USE_GBM USE_LIBDRM"):
            gate = re.search(r'(for feature in ' + features + r'; do\n.*?\n  done)', self.builder, re.S)
            self.assertIsNotNone(gate)
            with tempfile.TemporaryDirectory() as tmp:
                path = Path(tmp) / "CMakeCache.txt"
                def check(entries):
                    path.write_text("\n".join(f"{key}:BOOL={value}" for key, value in entries.items()) + "\n")
                    return subprocess.run(["sh", "-c", gate.group(1).replace("/out/build/webkit/CMakeCache.txt", str(path))],
                                          capture_output=True, text=True, timeout=5)
                good = dict.fromkeys(features.split(), "ON")
                self.assertEqual(check(good).returncode, 0)
                for feature in good:
                    self.assertNotEqual(check(dict(good, **{feature: "OFF"})).returncode, 0, feature)
                    missing = dict(good)
                    del missing[feature]
                    self.assertNotEqual(check(missing).returncode, 0, feature)

    def test_required_gst_factories_are_probed_before_build(self):
        probe = self.builder.split("for factory in glupload glcolorconvert", 1)[1].split("\ndone", 1)[0]
        self.assertIn("gst-inspect-1.0", probe)
        self.assertIn("exit 2", probe)
        self.assertLess(self.builder.index("missing GStreamer factory"), self.builder.index("cmake --build /out/build/webkit"))
        archive_line = next(line for line in self.builder.splitlines() if line.startswith('tar -C /out -cf "/out/$archive"'))
        self.assertIn("GSTREAMER-VERSION.txt GSTREAMER-FACTORIES.txt", archive_line)

    def test_timeout_interval_is_accepted_by_coreutils(self):
        result = subprocess.run(
            ["timeout", "--signal=TERM", "--kill-after=120s", "270m", "true"],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_real_arm64_host_executes_armv7_directly(self):
        job = self.workflow.split("  native-armv7-musl-wpe-candidate:", 1)[1]
        self.assertIn("runs-on: ubuntu-24.04-arm", job)
        self.assertIn("bash scripts/ci-probe-armv7-native-compat.sh", job)
        self.assertIn("docker run --rm --cidfile", job)
        self.assertIn("--platform linux/arm/v7", job)
        self.assertNotIn("setup-qemu-action", job)
        self.assertNotIn("qemu-arm-static", job)

    def test_media_default_and_explicit_nonpromotable_opt_out(self):
        declaration = self.workflow.split("      media_enabled:", 1)[1].split("      allow_no_video_diagnostic:", 1)[0]
        self.assertIn("default: true", declaration)
        optout = self.workflow.split("      allow_no_video_diagnostic:", 1)[1].split("      gpu_gbm_enabled:", 1)[0]
        self.assertIn("default: false", optout)
        self.assertIn("|| inputs.media_enabled", self.workflow)
        self.assertIn("-e CI_WPE_ALLOW_NO_VIDEO_DIAGNOSTIC=", self.workflow)
        self.assertIn("!inputs.media_enabled && !inputs.allow_no_video_diagnostic", self.workflow)
        self.assertIn("Media-enabled WPE requires a fresh build", self.workflow)
        self.assertIn("media builds require a fresh isolated /out", self.builder)
        self.assertIn("promotion=FORBIDDEN", self.builder)
        self.assertIn("archive=nurabrowser-wpe-musl-no-video-diagnostic-only.tar", self.builder)
        self.assertIn("archive=nurabrowser-wpe-musl-candidate.tar", self.builder)
        self.assertIn("media_build_requested=${CI_WPE_MEDIA-1}", self.builder)

    def test_opt_in_gbm_renderpath_requires_libdrm_and_fresh_candidate(self):
        # Actual Grate hardware does not support WPE's default GLES2 texture
        # FBO (0x8cdd). The separately qualified GBM EGLImage renderbuffer
        # requires both upstream USE_GBM and its USE_LIBDRM dependency.
        job = self.workflow.split("  native-armv7-musl-wpe-candidate:", 1)[1]
        self.assertIn("      gpu_gbm_enabled:", self.workflow)
        declaration = self.workflow.split(
            "      gpu_gbm_enabled:", 1
        )[1].split("      resume_run_id:", 1)[0]
        self.assertIn("        default: false", declaration)
        self.assertIn(
            "-e CI_WPE_GPU_GBM=\"${{ github.event_name == 'workflow_dispatch' && inputs.gpu_gbm_enabled && '1' || '0' }}\"",
            job,
        )
        self.assertIn("GPU_GBM_ENABLED:", job)
        self.assertIn("GBM renderpath requires a fresh build", job)
        for value in (
            "invalid GPU GBM mode",
            "GBM renderpath candidate requires a fresh isolated /out",
            "target_gbm=ON",
            "target_libdrm=ON",
            "target_gbm=OFF",
            "target_libdrm=OFF",
            "-DUSE_GBM=\"$target_gbm\" -DUSE_LIBDRM=\"$target_libdrm\"",
            "for feature in USE_GBM USE_LIBDRM",
            "gpu_gbm_build_requested=${CI_WPE_GPU_GBM-0}",
            'if os.environ.get("CI_WPE_GPU_GBM", "0") != "1":',
        ):
            self.assertIn(value, self.builder)
        self.assertIn("device_deployment=FORBIDDEN", self.builder)

    def test_build_shell_syntax_parses_without_docker(self):
        part = self.workflow.split(
            "      - name: Build native Alpine 3.22 ARMv7 candidate", 1
        )[1].split("      - name: Retain WPE musl Ninja diagnostics", 1)[0]
        run = textwrap.dedent(part.split("        run: |\n", 1)[1])
        checked = subprocess.run(
            ["bash", "-n"], input=run, capture_output=True,
            text=True, timeout=5,
        )
        self.assertEqual(checked.returncode, 0, checked.stderr)

    def test_diagnostics_survive_failure_but_candidate_is_success_only(self):
        diagnostic = self.workflow.split(
            "      - name: Retain WPE musl Ninja diagnostics", 1
        )[1].split("      - name: Upload unqualified build evidence", 1)[0]
        self.assertIn("if: " + chr(36) + "{{ always() }}", diagnostic)
        self.assertIn("BUILD-LOG.txt", diagnostic)
        self.assertIn("BUILD-STATUS.txt", diagnostic)
        candidate = self.workflow.split(
            "      - name: Upload unqualified build evidence", 1
        )[1]
        self.assertIn("if: " + chr(36) + "{{ success() }}", candidate)
        self.assertIn("runtime_qualification=UNQUALIFIED", self.workflow)

    def test_never_pretends_candidate_is_deployable(self):
        for part in (
            "runtime_qualification=UNQUALIFIED",
            "device_deployment=FORBIDDEN",
            "missing=transitive_elf_dlopen_sandbox_real_pixels",
        ):
            self.assertIn(part, self.builder)
        self.assertNotIn("runtime_qualification=PASS", self.builder)

    def test_resume_requires_exact_source_and_unqualified_state(self):
        for part in (
            "inputs.resume_run_id",
            "inputs.resume_archive_sha256",
            'run.get("path") == ".github/workflows/nurabrowser-wpe-musl-producer.yml"',
            'run.get("head_sha") == os.environ["GITHUB_SHA"]',
            'run.get("conclusion") == "failure"',
            "run-id: ${{ inputs.resume_run_id }}",
            "target/wpe-resume-download/build-state.tar.zst",
            "bash scripts/ci-wpe-checkpoint.sh restore",
            "compression-level: 0",
        ):
            self.assertIn(part, self.workflow)
        for part in (
            "source_sha=$CI_SOURCE_SHA",
            "builder_sha256=$builder_sha256",
            "packages_sha256=$packages_sha256",
            "WPE_RESTORED_NINJA=VERIFIED",
        ):
            self.assertIn(part, self.builder)

    def test_checkpoint_shell_syntax(self):
        for path in (BUILDER, CHECKPOINT):
            run = subprocess.run(
                ["sh" if path == BUILDER else "bash", "-n", str(path)],
                capture_output=True, text=True, timeout=5,
            )
            self.assertEqual(run.returncode, 0, run.stderr)

    @unittest.skipUnless(shutil.which("zstd"), "zstd required for archive smoke")
    def test_checkpoint_round_trip_and_rejects_wrong_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "build-output"
            restored = Path(tmp) / "restored"
            archive = Path(tmp) / "build-state.tar.zst"
            (root / "src/wpewebkit-2.54.2").mkdir(parents=True)
            (root / "build/webkit").mkdir(parents=True)
            (root / "src/wpewebkit-2.54.2/CMakeLists.txt").write_text("project(WPE)\n")
            (root / "build/webkit/build.ninja").write_text("rule cc\n")
            (root / "BUILD-PROVENANCE.txt").write_text(
                f"source_sha={FAKE_SHA}\nbuilder_sha256={'b' * 64}\n"
                f"packages_sha256={'c' * 64}\nqualification=UNQUALIFIED\n"
            )
            result = subprocess.run(
                ["bash", str(CHECKPOINT), "create", str(root), str(archive)],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            rejected = subprocess.run(
                ["bash", str(CHECKPOINT), "restore", str(archive),
                 str(restored), "0" * 64, FAKE_SHA],
                capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(rejected.returncode, 0)
            self.assertFalse(restored.exists())
            result = subprocess.run(
                ["bash", str(CHECKPOINT), "restore", str(archive),
                 str(restored), digest, FAKE_SHA],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(
                (restored / "build/webkit/build.ninja").read_bytes(),
                (root / "build/webkit/build.ninja").read_bytes(),
            )
            repeat = subprocess.run(
                ["bash", str(CHECKPOINT), "restore", str(archive),
                 str(restored), digest, FAKE_SHA],
                capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(repeat.returncode, 0)

    @unittest.skipUnless(shutil.which("zstd"), "zstd required for archive smoke")
    def test_checkpoint_rejects_traversal_member(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "in.tar"
            archive = Path(tmp) / "in.tar.zst"
            with tarfile.open(raw, "w") as tar:
                info = tarfile.TarInfo("src/../../escape")
                payload = b"malicious"
                info.size = len(payload)
                tar.addfile(info, io.BytesIO(payload))
            subprocess.run(
                ["zstd", "-q", "-1", "-o", str(archive), str(raw)],
                check=True, capture_output=True, timeout=15,
            )
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            destination = Path(tmp) / "dest"
            result = subprocess.run(
                ["bash", str(CHECKPOINT), "restore", str(archive),
                 str(destination), digest, FAKE_SHA],
                capture_output=True, text=True, timeout=15,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((Path(tmp) / "escape").exists())


if __name__ == "__main__":
    unittest.main()
