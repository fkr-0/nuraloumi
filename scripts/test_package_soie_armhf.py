"""Packaging contract tests. Mocked qualification is NEVER release evidence."""
import copy
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

import package_soie_armhf as p

POLICY = p.json_load(p.CONTRACT.read_bytes())
ENGINE = POLICY["engine_path"]
OBS = dict(linked_armhf=True, no_neon_d32=True, ordinary_env_clear_launch=True,
           loader_closure=True, chrome_rpc_wayland=True, generic_x86_independence=True,
           wpe_default_unchanged=True, s1_s4_image_review=True,
           javascript=False, downloads=False, external_modules=False)


def node(name, package="libc6", needed=()):
    return dict(sha256="a"*64, package=package, version="2.41-1",
                architecture="armhf", resolved_path="/lib/arm-linux-gnueabihf/" + name,
                needed=list(needed))


def member(name, blob=b"x", mode=0o644, kind=tarfile.REGTYPE, uid=0):
    m = tarfile.TarInfo(name)
    m.mode, m.type, m.uid, m.size = mode, kind, uid, len(blob)
    return m, blob


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        for name in ("nurasoie-core", "nuraloumi-base.deb"):
            (self.root / name).write_bytes(name.encode())
        proofs = {}
        with tarfile.open(self.root / "target-evidence.tar", "w") as archive:
            for name in POLICY["required_proofs"]:
                m, b = member(name, ("TEST FIXTURE ONLY " + name).encode())
                archive.addfile(m, io.BytesIO(b))
                proofs[name] = p.digest(b)
        self.r = dict(schema="nuraloumi-soie-linked-target-v1", status="qualified",
                      profile=POLICY["profile"], source=POLICY["source"],
                      sealed=POLICY["sealed"], observations=copy.deepcopy(OBS),
                      version="0.1~rc1", base_version="0.1",
                      engine_sha256=p.filehash(self.root / "nurasoie-core"),
                      target_evidence_sha256=p.filehash(self.root / "target-evidence.tar"),
                      base_deb_sha256=p.filehash(self.root / "nuraloumi-base.deb"),
                      chrome_sha256=p.digest(b"chrome"), private={}, proofs=proofs, system_data={},
                      system={"libc.so.6": node("libc.so.6", needed=[p.LOADER]),
                              p.LOADER: node(p.LOADER)})

    def pin(self):
        path = self.root / "target-receipt.json"
        path.write_text(json.dumps(self.r))
        return p.filehash(path)

    def check_receipt(self):
        return p.receipt(POLICY, self.root, self.pin())

    def test_receipt_identity(self):
        self.assertEqual(self.check_receipt(), self.r)

    def test_pin_mandatory(self):
        self.pin()
        with self.assertRaisesRegex(p.Hold, "reviewed"):
            p.receipt(POLICY, self.root, None)

    def test_unqualified(self):
        self.r["status"] = "host-fixture"
        with self.assertRaisesRegex(p.Hold, "not qualified"):
            self.check_receipt()

    def test_host_observation(self):
        self.r["observations"]["linked_armhf"] = False
        with self.assertRaisesRegex(p.Hold, "observations"):
            self.check_receipt()

    def test_numeric_observation_rejected(self):
        self.r["observations"]["linked_armhf"] = 1
        with self.assertRaisesRegex(p.Hold, "observations"):
            self.check_receipt()

    def test_js_claim(self):
        self.r["observations"]["javascript"] = True
        with self.assertRaisesRegex(p.Hold, "observations"):
            self.check_receipt()

    def test_wrong_source(self):
        self.r["source"] = {**POLICY["source"], "s3": "0"*40}
        with self.assertRaisesRegex(p.Hold, "identity"):
            self.check_receipt()

    def test_wrong_profile(self):
        self.r["profile"] = "armv7-musl"
        with self.assertRaisesRegex(p.Hold, "identity"):
            self.check_receipt()

    def test_changed_receipt(self):
        pin = self.pin()
        (self.root / "target-receipt.json").write_text("{}")
        with self.assertRaisesRegex(p.Hold, "hash mismatch"):
            p.receipt(POLICY, self.root, pin)

    def test_changed_engine(self):
        (self.root / "nurasoie-core").write_bytes(b"host engine")
        with self.assertRaisesRegex(p.Hold, "hash mismatch"):
            self.check_receipt()

    def test_missing_proof(self):
        del self.r["proofs"]["ordinary-launch.log"]
        with self.assertRaisesRegex(p.Hold, "proof inventory"):
            self.check_receipt()

    def test_wrong_proof_hash(self):
        self.r["proofs"]["ordinary-launch.log"] = "0"*64
        with self.assertRaisesRegex(p.Hold, "proof hash mismatch"):
            self.check_receipt()

    def test_changed_evidence(self):
        (self.root / "target-evidence.tar").write_bytes(b"wrong")
        with self.assertRaisesRegex(p.Hold, "hash mismatch"):
            self.check_receipt()

    def test_changed_base(self):
        (self.root / "nuraloumi-base.deb").write_bytes(b"wrong")
        with self.assertRaisesRegex(p.Hold, "hash mismatch"):
            self.check_receipt()

    def test_symlink_input(self):
        path = self.root / "nurasoie-core"
        path.unlink()
        path.symlink_to(self.root / "target-evidence.tar")
        with self.assertRaisesRegex(p.Hold, "regular file"):
            self.check_receipt()

    def test_version_injection(self):
        self.r["version"] = "1\nDepends: evil"
        with self.assertRaisesRegex(p.Hold, "version"):
            self.check_receipt()

    def test_duplicate_json(self):
        with self.assertRaisesRegex(p.Hold, "duplicate"):
            p.json_load('{"status":"blocked","status":"qualified"}')

    def test_seal_negative(self):
        fake = b"sealed"
        sha = p.digest(fake)
        d = self.root / sha
        d.mkdir()
        (d / "a.tar").write_bytes(b"wrong")
        found, missing = p.pins({"sealed": {"source": [sha, "a.tar"]}}, self.root)
        self.assertFalse(found)
        self.assertIn("hash mismatch", missing[0])

    def test_tar_link_refused(self):
        archive = self.root / "links.tar"
        with tarfile.open(archive, "w") as t:
            m = tarfile.TarInfo("file")
            m.type = tarfile.SYMTYPE
            m.linkname = "/etc/passwd"
            t.addfile(m)
        with self.assertRaisesRegex(p.Hold, "unsafe"):
            p.tar_member(archive, "file")

    def test_tar_duplicate_refused(self):
        archive = self.root / "dupe.tar"
        with tarfile.open(archive, "w") as t:
            for name in ("file", "./file"):
                m, b = member(name)
                t.addfile(m, io.BytesIO(b))
        with self.assertRaisesRegex(p.Hold, "duplicate"):
            p.tar_member(archive, "file")

    def test_private_allowlist(self):
        self.r["private"] = {"../libwpe.so": "a"*64}
        with self.assertRaisesRegex(p.Hold, "allowlist"):
            p.payload(POLICY, self.r, self.root, {})

    def test_closure_positive_fixture(self):
        with patch.object(p, "audit_elf", return_value=(["libc.so.6"], [])):
            self.assertEqual(p.closure(POLICY, self.r, {ENGINE:b"fixture"}),
                             "libc6 (= 2.41-1), nuraloumi (= 0.1)")

    def test_runtime_data_dependency(self):
        self.r["system_data"]["/usr/share/fonts/truetype/font.ttf"] = {
            "architecture":"all", "package":"fonts-example", "version":"1.0", "sha256":"a"*64}
        with patch.object(p, "audit_elf", return_value=(["libc.so.6"], [])):
            self.assertIn("fonts-example (= 1.0)", p.closure(POLICY, self.r, {ENGINE:b"fixture"}))
        self.r["system_data"]["/usr/share/../etc/passwd"] = self.r["system_data"].pop(
            "/usr/share/fonts/truetype/font.ttf")
        with self.assertRaisesRegex(p.Hold, "runtime data path"):
            p.closure(POLICY, self.r, {ENGINE:b"fixture"})

    def test_missing_dependency(self):
        with patch.object(p, "audit_elf", return_value=(["libjson-glib-1.0.so.0"], [])):
            with self.assertRaisesRegex(p.Hold, "unresolved"):
                p.closure(POLICY, self.r, {ENGINE:b"fixture"})

    def test_stock_webp_rejected(self):
        self.r["system"]["libwebp.so.7"] = node("libwebp.so.7", "libwebp7")
        with self.assertRaisesRegex(p.Hold, "stock WebP"):
            p.closure(POLICY, self.r, {ENGINE:b"fixture"})

    def test_unreferenced_dependency(self):
        self.r["system"]["libfoo.so.1"] = node("libfoo.so.1", "libfoo1")
        with patch.object(p, "audit_elf", return_value=(["libc.so.6"], [])):
            with self.assertRaisesRegex(p.Hold, "unreferenced"):
                p.closure(POLICY, self.r, {ENGINE:b"fixture"})

    def test_system_path(self):
        self.r["system"]["libc.so.6"]["resolved_path"] = "/tmp/libc.so.6"
        with self.assertRaisesRegex(p.Hold, "unbounded system"):
            p.closure(POLICY, self.r, {ENGINE:b"fixture"})

    def test_wrong_system_arch(self):
        self.r["system"]["libc.so.6"]["architecture"] = "amd64"
        with self.assertRaisesRegex(p.Hold, "identity"):
            p.closure(POLICY, self.r, {ENGINE:b"fixture"})

    def test_private_search_path(self):
        name = "libsharpyuv.so.0"
        self.r["private"] = {name: "a"*64}
        data = {ENGINE: b"fixture", str(Path(ENGINE).parent / "lib" / name): b"fixture"}
        with patch.object(p, "audit_elf", return_value=([name], [])):
            with self.assertRaisesRegex(p.Hold, "cleared env"):
                p.closure(POLICY, self.r, data)

    def test_wrong_host_elf_actual(self):
        if not shutil.which("readelf") or os.uname().machine in ("armv7l", "armv8l"):
            self.skipTest("non-arm host readelf required")
        with self.assertRaisesRegex(p.Hold, "not Debian ARM"):
            p.audit_elf(Path(sys.executable).resolve(), True)

    def test_payload_archive_positive_fixture(self):
        archive = self.root / "runtime.tar"
        with tarfile.open(archive, "w") as t:
            for name in ("usr/share/licenses/soie/LICENSE", "usr/share/licenses/soie/AUTHORS",
                         "usr/share/licenses/nurasoie-webp/COPYING"):
                m, b = member(name)
                t.addfile(m, io.BytesIO(b))
        data = p.payload(POLICY, self.r, self.root, {"runtime":archive})
        self.assertIn(p.DOC + "/NuraLoumi-LICENSE", data)
        self.assertEqual(set(data), {ENGINE, *(p.DOC + "/" + x for x in
                         ("NuraLoumi-LICENSE", "copyright", "AUTHORS", "webp-COPYING"))})

    def test_candidate_metadata_and_paths(self):
        data = {ENGINE:b"fixture"}
        expected_control = p.candidate_control(POLICY, self.r, "deps")
        with patch.object(p, "fields", return_value=[POLICY["package"], "armhf", "0.1~rc1", "deps"]):
            with patch.object(p, "deb_tar", side_effect=lambda _, control=False:
                              iter([member("control", expected_control)] if control else [member(ENGINE, b"fixture", 0o755)])):
                p.audit_candidate(None, data, POLICY, self.r, "deps")
            for bad in (member(ENGINE, b"fixture", 0o777),
                        member(ENGINE, b"fixture", 0o755, uid=1000),
                        member(ENGINE, b"fixture", 0o755, kind=tarfile.SYMTYPE),
                        member("usr/bin/nuraloumi-browser", b"fixture", 0o755),
                        member("../evil", b"fixture", 0o755)):
                with patch.object(p, "deb_tar", return_value=iter([bad])):
                    with self.assertRaises(p.Hold):
                        p.audit_candidate(None, data, POLICY, self.r, "deps")
            with patch.object(p, "deb_tar", side_effect=lambda _, control=False:
                              iter([member("control", expected_control), member("postinst")] if control else
                                   [member(ENGINE, b"fixture", 0o755)])):
                with self.assertRaisesRegex(p.Hold, "hook"):
                    p.audit_candidate(None, data, POLICY, self.r, "deps")

    def test_control_extra_fields(self):
        data = {ENGINE:b"fixture"}
        control = p.candidate_control(POLICY, self.r, "deps") + b"Replaces: nuraloumi\n"
        with patch.object(p, "fields", return_value=[POLICY["package"], "armhf", "0.1~rc1", "deps"]):
            with patch.object(p, "deb_tar", side_effect=lambda _, control=False:
                              iter([member("control", p.candidate_control(POLICY, self.r, "deps")
                                           + b"Replaces: nuraloumi\n")] if control else
                                   [member(ENGINE, b"fixture", 0o755)])):
                with self.assertRaisesRegex(p.Hold, "control fields"):
                    p.audit_candidate(None, data, POLICY, self.r, "deps")

    def test_staging_rejects_traversal_before_writing(self):
        out = self.root / "no-output"
        with self.assertRaisesRegex(p.Hold, "out-of-scope"):
            p.build(out, {ENGINE:b"fixture", "../outside":b"bad"}, POLICY, self.r, "deps")
        self.assertFalse(out.exists())

    def test_base_collision(self):
        with patch.object(p, "fields", return_value=["nuraloumi", "armhf", "0.1"]):
            with patch.object(p, "deb_tar", return_value=iter([member(ENGINE)])):
                with self.assertRaisesRegex(p.Hold, "base owns"):
                    p.audit_base(None, self.r, POLICY)
            with patch.object(p, "deb_tar", return_value=iter([member("usr/libexec/nuraloumi",
                                                                     kind=tarfile.SYMTYPE)])):
                with self.assertRaisesRegex(p.Hold, "untrusted shared"):
                    p.audit_base(None, self.r, POLICY)

    @unittest.skipUnless(shutil.which("dpkg-deb"), "host dpkg-deb unavailable")
    def test_package_roundtrip_fixture(self):
        # Tests packaging only. The bytes are NOT an ARM engine.
        data = {ENGINE:b"fixture", p.DOC + "/candidate.json": b"fixture manifest"}
        a = p.build(self.root / "a", data, POLICY, self.r, "nuraloumi (= 0.1)")
        b = p.build(self.root / "b", data, POLICY, self.r, "nuraloumi (= 0.1)")
        self.assertEqual(a["sha256"], b["sha256"])
        with self.assertRaisesRegex(p.Hold, "already exists"):
            p.build(self.root / "a", data, POLICY, self.r, "nuraloumi (= 0.1)")

    def test_cli_hold_no_output(self):
        out = self.root / "output"
        cp = subprocess.run([sys.executable, str(Path(p.__file__)), "build",
                             "--store", str(self.root), "--inputs", str(self.root),
                             "--out", str(out)], capture_output=True, text=True)
        self.assertEqual(cp.returncode, 2, cp.stderr)
        self.assertEqual(json.loads(cp.stdout)["status"], "HOLD")
        self.assertFalse(out.exists())

    @unittest.skipUnless(os.environ.get("SOIE_TEST_STORE"), "optional genuine sealed input store")
    def test_genuine_sealed_elf(self):
        found, missing = p.pins(POLICY, Path(os.environ["SOIE_TEST_STORE"]))
        self.assertEqual(missing, [])
        for soname, filename in POLICY["private_libraries"].items():
            path = self.root / soname
            path.write_bytes(p.tar_member(found["runtime"], "usr/lib/nurasoie-d16/" + filename))
            # All have real target attributes; three have a non-relocatable RUNPATH.
            p.audit_armhf(path, False)
            if soname == "libsharpyuv.so.0":
                self.assertEqual(p.audit_elf(path, False)[0], ["libm.so.6", "libc.so.6"])
            else:
                with self.assertRaisesRegex(p.Hold, "unbounded loader search path"):
                    p.audit_elf(path, False)


if __name__ == "__main__":
    unittest.main()
