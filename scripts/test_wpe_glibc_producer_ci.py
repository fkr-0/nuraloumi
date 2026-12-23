"""Contract for the Debian 13 armhf (glibc) WPE candidate producer: a twin of the musl producer."""

from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]
WORKFLOW = ROOT / ".github/workflows/nurabrowser-wpe-glibc-producer.yml"
BUILDER = ROOT / "scripts/ci-build-nurabrowser-wpe-glibc.sh"
MUSL = ROOT / "scripts/ci-build-nurabrowser-wpe-musl.sh"


class WpeGlibcProducerCiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workflow = WORKFLOW.read_text(encoding="utf-8")
        cls.builder = BUILDER.read_text(encoding="utf-8")
        cls.musl = MUSL.read_text(encoding="utf-8")

    def test_builder_is_valid_posix_shell_and_not_alpine(self):
        subprocess.run(["sh", "-n", str(BUILDER)], check=True)
        for banned in ("apk ", "apk\n", "musleabihf", "ALPINE", "PRIVATE intl"):
            self.assertNotIn(banned, self.builder)
        self.assertIn("armv7-unknown-linux-gnueabihf", self.builder)
        self.assertIn("dpkg-query", self.builder)

    def test_same_source_pin_patches_and_tegra2_flags_as_musl(self):
        for needle in (
            "f3284e19e47fcb5ac8c63c2e1c113dbd65b2423eb8a545f5b345707829004f56",
            "-mcpu=cortex-a9 -mfpu=vfpv3-d16 -mfloat-abi=hard -mno-unaligned-access",
            "wpe-source-profile.sh apply",
            "-DFORCE_32BIT=ON",
            "-DENABLE_BUBBLEWRAP_SANDBOX=ON",
            "CMAKE_SYSTEM_PROCESSOR:INTERNAL=armv7l",
            "device_deployment=FORBIDDEN",
            "runtime_qualification=UNQUALIFIED",
        ):
            self.assertIn(needle, self.builder)
            self.assertIn(needle, self.musl)

    def test_workflow_triggers_native_armv7_debian_unqualified(self):
        self.assertIn("workflow_dispatch:", self.workflow)
        self.assertNotIn("pull_request:", self.workflow)
        # push only on dedicated CI branches, never main or release branches
        self.assertIn("ci/wpe-glibc-configure-*", self.workflow)
        self.assertIn("ci/wpe-glibc-full-*", self.workflow)
        self.assertNotIn("- main", self.workflow)
        self.assertNotIn("release/", self.workflow)
        self.assertIn("runs-on: ubuntu-24.04-arm", self.workflow)
        self.assertIn("--platform linux/arm/v7", self.workflow)
        self.assertIn("debian:trixie", self.workflow)
        self.assertIn("ci-probe-armv7-native-compat.sh", self.workflow)
        self.assertIn("ci-fetch-nurabrowser-wpe-source.sh", self.workflow)
        self.assertIn("permissions:\n  contents: read", self.workflow)
        self.assertNotIn("alpine", self.workflow)
        self.assertIn("-v \"$PWD:/work:ro\"", self.workflow)


if __name__ == "__main__":
    unittest.main()
