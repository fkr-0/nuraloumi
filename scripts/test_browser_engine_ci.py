"""Fail-closed contracts for the NuraLoumi-owned ARMHF browser CI job."""
from pathlib import Path
import os
import subprocess
import unittest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = ROOT / ".github/workflows/nurabrowser-engine-armhf.yml"
BUILDER = ROOT / "scripts/ci-build-nurabrowser-engine.sh"
DOCKERFILE = ROOT / "components/nura-browser-engine/packaging/Dockerfile.ci-armhf"


class NativeBrowserEngineCi(unittest.TestCase):
    def test_workflow_has_pinned_input_integrity_and_ci_only_output(self):
        text = WORKFLOW.read_text()
        self.assertIn("sha256sum -c", text)
        self.assertIn("Dockerfile.ci-armhf", text)
        self.assertIn("nurabrowser-engine-armhf.tar", text)
        self.assertIn("CI_SOURCE_SHA", text)
        self.assertIn("--network none", text)
        self.assertIn("if-no-files-found: error", text)
        self.assertNotIn("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS", text)
        self.assertNotIn("ssh ", text)
        self.assertNotIn("scp ", text)

    def test_full_debian_dependency_closure_uses_signed_snapshot(self):
        text = DOCKERFILE.read_text()
        self.assertIn("FROM debian@sha256:873bf43b48d52ba792b98de93232153e59d4946b93cbd89d91cffef0df4ce823", text)
        pin = "http://snapshot.debian.org/archive/debian/20261104T212339Z"
        self.assertIn(f"s#http://deb.debian.org/debian#{pin}#g", text)
        self.assertIn("Check-Valid-Until: no", text)
        self.assertIn("Signed-By: /usr/share/keyrings/debian-archive-keyring.pgp", text)
        self.assertLess(text.index(pin), text.index("apt-get -o Acquire::Retries=3 update"))
        self.assertNotIn("--allow-unauthenticated", text)
        self.assertNotIn("trusted=yes", text)

    def test_ci_stage_is_internal_and_unqualified(self):
        text = BUILDER.read_text()
        self.assertIn("DESTDIR=/out/stage meson install", text)
        self.assertIn("libexec/nuraloumi/browser/nurabrowser-core", text)
        self.assertIn("dependency_instruction_closure=unqualified", text)
        self.assertIn("device_deployment=forbidden", text)
        self.assertNotIn("/usr/bin/,browse", text)
        self.assertNotIn("WEBKIT_DISABLE_SANDBOX_THIS_IS_DANGEROUS", text)

    def test_invalid_commit_fails_before_any_build_or_write(self):
        for value in ("", "abc", "Z" * 40, "0" * 39, "0" * 41):
            with self.subTest(source_sha=value):
                result = subprocess.run(
                    ["sh", str(BUILDER)],
                    cwd=ROOT,
                    env={**os.environ, "CI_SOURCE_SHA": value},
                    capture_output=True, text=True, timeout=5,
                )
                self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
