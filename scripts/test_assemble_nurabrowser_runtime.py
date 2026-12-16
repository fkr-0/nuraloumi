"""Offline fixtures only; neither target has a qualified ARM runtime here."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

import yaml

from scripts import assemble_nurabrowser_runtime as producer
from scripts import verify_nurabrowser_runtime as consumer
from scripts import nurabrowser_runtime_archive as transport
from scripts import admit_nurabrowser_qualification as admission

ROOT = Path(__file__).resolve().parents[1]
SHA = "a" * 40


class AssemblyContract(unittest.TestCase):
    def test_profile_inventory_binding_both_abis(self):
        for target, abi in consumer.TARGETS.items():
            for profile in ("browser-only", "sl101-media"):
                with self.subTest(target=target, profile=profile), tempfile.TemporaryDirectory() as tmp:
                    tree = Path(tmp)
                    files = []
                    for role, name in (("engine", "nurabrowser-core"), ("webprocess", "libexec/WPEWebProcess"),
                                       ("networkprocess", "libexec/WPENetworkProcess"), ("library", "lib/libWPEWebKit-2.0.so.1")):
                        files.append({"role": role, "path": name,
                                      "sha256": hashlib.sha256(name.encode()).hexdigest()})
                    values = {"schema": "nuraloumi-wpe-producer-capabilities-v1", "source_sha": SHA,
                              "target": target, "producer_profile": profile}
                    for entry in files:
                        key = "webkit_sha256" if entry["role"] == "library" else entry["role"] + "_sha256"
                        values[key] = entry["sha256"]
                    if abi == "musl":
                        values["upstream"] = "2.54.2"
                        for key in ("cmake_media", "cmake_gbm", "ENABLE_VIDEO", "ENABLE_WEB_AUDIO",
                                    "USE_GSTREAMER", "USE_GSTREAMER_GL", "USE_GBM", "USE_LIBDRM"):
                            values[key] = "ON" if profile == "sl101-media" else "OFF"
                    else:
                        values["upstream"] = "2.54.0-2"
                        for key in ("linked_gstreamer", "linked_gstgl", "linked_gbm", "linked_libdrm"):
                            values[key] = "ON"
                        values["factory_inventory"] = "UNOBSERVED_CROSS_SDK"
                    inventory = tree / "producer-capabilities.txt"
                    raw = "".join(f"{k}={v}\n" for k, v in values.items())
                    inventory.write_text(raw)
                    files.append({"role": "resource", "path": inventory.name,
                                  "sha256": producer.digest(inventory)})
                    manifest = {"files": files, "source_sha": SHA, "target": target, "abi": abi}
                    expected = tree / "expected"
                    expected.write_text(raw)
                    consumer.verify_producer_inventory(tree, manifest, expected)
                    if abi == "musl" and profile == "sl101-media":
                        no_gbm = dict(values, cmake_gbm="OFF", USE_GBM="OFF", USE_LIBDRM="OFF")
                        inventory.write_text("".join(f"{k}={v}\n" for k, v in no_gbm.items()))
                        consumer.verify_producer_inventory(tree, manifest)
                        inventory.write_text("".join(f"{k}={v}\n" for k, v in dict(no_gbm, USE_LIBDRM="ON").items()))
                        with self.assertRaisesRegex(ValueError, "USE_LIBDRM"):
                            consumer.verify_producer_inventory(tree, manifest)
                        inventory.write_text(raw)
                    expected.write_text(raw.replace(profile, "sl101-media" if profile == "browser-only" else "browser-only"))
                    with self.assertRaisesRegex(ValueError, "inventory mismatch"):
                        consumer.verify_producer_inventory(tree, manifest, expected)
                    inventory.write_text(raw.replace(values["webkit_sha256"], "0" * 64))
                    with self.assertRaisesRegex(ValueError, "ELF identity mismatch"):
                        consumer.verify_producer_inventory(tree, manifest)
                    inventory.write_text(raw)
                    with self.assertRaisesRegex(ValueError, "missing receipt-bound"):
                        consumer.verify_producer_inventory(tree, dict(manifest, files=files[:-1]), expected)

    def exercise(self, target):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tree, out = root / "tree", root / "qualified"
            tree.mkdir()
            abi = consumer.TARGETS[target]
            loader = "ld-musl-armhf.so.1" if abi == "musl" else "ld-linux-armhf.so.3"
            roles = {
                "nurabrowser-core": "engine",
                "libexec/WPEWebProcess": "webprocess",
                "libexec/WPENetworkProcess": "networkprocess",
                "bin/bwrap": "bwrap",
                "bin/xdg-dbus-proxy": "xdg-dbus-proxy",
                "lib/" + loader: "loader",
                "lib/libWPE.so": "library",
                "lib/modules/render.so": "module",
                "share/data": "resource",
            }
            entries = []
            for name, role in roles.items():
                p = tree / name
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(("OFFLINE FIXTURE " + name).encode())
                if role in consumer.EXECUTABLE_ROLES:
                    p.chmod(0o755)
                entries.append({"path": name, "role": role, "sha256": producer.digest(p)})
            engine = root / "producer-engine"
            engine.write_bytes((tree / "nurabrowser-core").read_bytes())
            log = root / "sandbox.log"
            log.write_bytes(b"OFFLINE FIXTURE; NOT A SANDBOX OBSERVATION")
            receipt_file = root / "receipt.json"
            receipt = {"schema": consumer.RECEIPT_SCHEMA, "kind": "fixture",
                       "source_sha": SHA, "producer_revision": SHA,
                       "target": target, "abi": abi, "files": entries,
                       "qualification": dict.fromkeys(consumer.QUALIFICATIONS, "PASS"),
                       "sandbox_startup": {"sandbox_enabled": True, "webprocess_started": True,
                                           "log_sha256": producer.digest(log)}}

            def assemble(*, fixture=True, pin=None):
                return producer.assemble(tree, engine, receipt_file,
                                         pin or producer.digest(receipt_file), log, out,
                                         SHA, target, inspector=lambda *_: None,
                                         allow_fixture=fixture)

            def save():
                receipt_file.write_text(json.dumps(receipt))

            save()
            with self.assertRaisesRegex(ValueError, "fixture or unobserved"):
                assemble(fixture=False)
            with self.assertRaisesRegex(ValueError, "SHA256 mismatch"):
                assemble(pin="0" * 64)
            self.assertFalse(out.exists())
            receipt["source_sha"] = "b" * 40
            save()
            with self.assertRaisesRegex(ValueError, "receipt source mismatch"):
                assemble()
            receipt["source_sha"] = SHA
            receipt["abi"] = "wrong"
            save()
            with self.assertRaisesRegex(ValueError, "receipt target ABI mismatch"):
                assemble()
            receipt["abi"] = abi
            save()
            with self.assertRaisesRegex(ValueError, "missing sandbox qualification receipt"):
                producer.assemble(tree, engine, root / "absent.json", "0" * 64, log,
                                  out, SHA, target)
            binary = tree / "lib/libWPE.so"
            original = binary.read_bytes()
            binary.write_bytes(original + b" altered")
            with self.assertRaisesRegex(ValueError, "browser SHA256 mismatch"):
                assemble()
            binary.write_bytes(original)
            engine.write_bytes(b"other engine")
            with self.assertRaisesRegex(ValueError, "differs from freshly built"):
                assemble()
            engine.write_bytes((tree / "nurabrowser-core").read_bytes())
            log.write_bytes(b"wrong log")
            with self.assertRaisesRegex(ValueError, "sandbox startup log SHA256 mismatch"):
                assemble()
            log.write_bytes(b"OFFLINE FIXTURE; NOT A SANDBOX OBSERVATION")
            self.assertFalse(out.exists())
            assemble()
            self.assertTrue((out / "runtime.json").is_file())
            self.assertEqual(consumer.verify(out, SHA, target, SHA,
                             inspector=lambda *_: None, allow_fixture=True)["abi"], abi)
            with self.assertRaisesRegex(ValueError, "fixture or unobserved"):
                consumer.verify(out, SHA, target, SHA, inspector=lambda *_: None)

            artifact, extracted = root / "artifact", root / "downloaded"
            transport.pack(out, artifact)
            pin = transport.file_hash(artifact / "runtime.json")
            with self.assertRaisesRegex(ValueError, "fixture or unobserved"):
                transport.unpack(artifact, extracted, pin, SHA, target)
            transport.unpack(artifact, extracted, pin, SHA, target, allow_fixture=True)
            self.assertTrue((extracted / "nurabrowser-core").stat().st_mode & 0o111)
            consumer.verify(extracted, SHA, target, SHA,
                            inspector=lambda *_: None, allow_fixture=True)

            # Exercise the actual consumer CLI, no stub or fixture escape flag.
            def cli(expected, source=SHA, triple=target):
                result = subprocess.run(
                    [sys.executable, str(ROOT / "scripts/verify_nurabrowser_runtime.py"),
                     str(extracted), "--source-sha", source, "--target", triple,
                     "--producer-revision", source], capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn(expected, result.stderr)

            cli("fixture or unobserved")
            cli("wrong browser source", source="b" * 40)
            other = next(t for t in consumer.TARGETS if t != target)
            cli("wrong browser target ABI", triple=other)
            altered = extracted / "lib/libWPE.so"
            before = altered.read_bytes()
            altered.write_bytes(before + b" altered")
            cli("browser SHA256 mismatch")
            altered.write_bytes(before)
            manifest_path = extracted / "runtime.json"
            original_manifest = manifest_path.read_bytes()
            document = json.loads(original_manifest)
            del document["qualification_receipt"]
            manifest_path.write_text(json.dumps(document))
            cli("missing sandbox qualification receipt")
            manifest_path.unlink()
            cli("missing runtime.json")

            # The real producer archive CLI must also reject the labelled fixture.
            result = subprocess.run(
                [sys.executable, str(ROOT / "scripts/assemble_nurabrowser_runtime.py"),
                 "--tree-archive", str(artifact / "runtime.tar"), "--engine", str(engine),
                 "--receipt", str(receipt_file), "--receipt-sha256", producer.digest(receipt_file),
                 "--sandbox-log", str(log), "--out", str(root / "real-qualified"),
                 "--source-sha", SHA, "--target", target],
                capture_output=True, text=True, timeout=30)
            self.assertEqual(result.returncode, 1)
            self.assertIn("fixture or unobserved", result.stderr)
            self.assertFalse((root / "real-qualified").exists())

    def test_glibc_fixture(self):
        self.exercise("armv7-unknown-linux-gnueabihf")

    def test_musl_fixture(self):
        self.exercise("armv7-unknown-linux-musleabihf")


class AdmissionAndWorkflowContract(unittest.TestCase):
    def test_exact_run_admission_and_falsifiers(self):
        workflow = ".github/workflows/independent-qualification-fixture.yml"
        run = {"id": 123, "head_repository": {"full_name": "fixture/repo"},
               "head_sha": SHA, "path": workflow, "event": "workflow_dispatch",
               "status": "completed", "conclusion": "success"}
        admission.admit(run, "123", "fixture/repo", workflow, SHA)
        for key, value, reason in (
            ("id", 321, "identity mismatch"),
            ("head_repository", {"full_name": "fixture/fork"}, "not from this repository"),
            ("head_sha", "b" * 40, "source mismatch"),
            ("path", ".github/workflows/other.yml", "not authorized"),
            ("conclusion", "failure", "not a successful"),
        ):
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, reason):
                admission.admit({**run, key: value}, "123", "fixture/repo", workflow, SHA)
        for path in admission.NOT_ISSUERS:
            with self.assertRaisesRegex(ValueError, "no independent"):
                admission.admit({**run, "path": path}, "123", "fixture/repo", path, SHA)

    def test_no_receipt_path_executes_workflow_admission_offline(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "output"
            env = dict(os.environ, GITHUB_OUTPUT=str(output), QUALIFICATION_RUN_ID="",
                       QUALIFICATION_RECEIPT_SHA256="", QUALIFICATION_WORKFLOW="")
            args = ["bash", "scripts/ci-admit-nurabrowser-qualification.sh"]
            result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0)
            self.assertIn("no same-source sandbox qualification receipt selected", result.stdout)
            self.assertEqual(output.read_text(), "ready=0\n")
            env.update(QUALIFICATION_RUN_ID="123", QUALIFICATION_RECEIPT_SHA256="a" * 64)
            result = subprocess.run(args, cwd=ROOT, env=env, capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 1)
            self.assertIn("no independent qualification workflow authorized", result.stderr)

    def test_archive_rejects_unlisted_link_and_unsafe_modes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name, kind, mode, reason in (
                ("../escape", tarfile.REGTYPE, 0o644, "unlisted"),
                ("payload", tarfile.SYMTYPE, 0o644, "unsafe"),
                ("payload", tarfile.REGTYPE, 0o4755, "unsafe"),
            ):
                with self.subTest(name=name, kind=kind, mode=mode):
                    bundle = root / "test.tar"
                    with tarfile.open(bundle, "w") as tar:
                        info = tarfile.TarInfo(name)
                        info.type, info.mode = kind, mode
                        info.linkname = "../escape"
                        tar.addfile(info, io.BytesIO(b""))
                    dest = root / ("dest-" + str(mode) + str(kind) + name.replace("/", "-"))
                    dest.mkdir()
                    with self.assertRaisesRegex(ValueError, reason):
                        transport.extract_exact(bundle, dest, {"payload": hashlib.sha256(b"").hexdigest()})

    def test_parsed_producer_consumer_workflow_agreement(self):
        workflows = ROOT / ".github/workflows"
        for producer_name, producer_job, consumer_name, consumer_job, target, artifact in (
            ("nurabrowser-engine-armhf.yml", "private-wpe-engine",
             "sl101-debian-armhf.yml", "debian-armhf", "armv7-unknown-linux-gnueabihf",
             "nurabrowser-armhf-qualified-${{ github.sha }}"),
            ("nurabrowser-wpe-musl-producer.yml", "native-armv7-musl-wpe-candidate",
             "sl101-musl-armv7.yml", "alpine-armv7-musl", "armv7-unknown-linux-musleabihf",
             "nurabrowser-wpe-musl-qualified-${{ github.sha }}"),
        ):
            with self.subTest(target=target):
                p = yaml.load((workflows / producer_name).read_text(), Loader=yaml.BaseLoader)
                c = yaml.load((workflows / consumer_name).read_text(), Loader=yaml.BaseLoader)
                steps = p["jobs"][producer_job]["steps"]
                upload = next(s for s in steps if s.get("name") == "Upload receipt-bound qualified runtime")
                unqualified = next(s for s in steps if s.get("uses", "").startswith("actions/upload-artifact")
                                   and ("unqualified" in s.get("name", "") or
                                        "not release qualified" in s.get("name", "")))
                self.assertLess(steps.index(unqualified), steps.index(upload))
                self.assertEqual(upload["with"]["name"], artifact)
                self.assertIn("steps.assemble.outputs.ready == '1'", upload["if"])
                self.assertIn("workflow_dispatch", upload["if"])
                self.assertIn("runtime.json", upload["with"]["path"])
                self.assertIn("runtime.tar", upload["with"]["path"])
                assembly = next(s for s in steps if s.get("id") == "assemble")
                self.assertIn(target, assembly["run"])
                self.assertIn("steps.qualification.outputs.ready == '1'", assembly["if"])
                self.assertIn("assemble_nurabrowser_runtime.py", assembly["run"])
                self.assertIn("nurabrowser_runtime_archive.py pack", assembly["run"])
                gate = next(s for s in steps if s.get("id") == "qualification")
                self.assertEqual(gate["run"], "bash scripts/ci-admit-nurabrowser-qualification.sh")
                self.assertIn("vars.NURABROWSER_QUALIFICATION_WORKFLOW", gate["env"]["QUALIFICATION_WORKFLOW"])
                self.assertEqual(p["permissions"]["actions"], "read")
                self.assertEqual(c["permissions"]["actions"], "read")
                cjob = c["jobs"][consumer_job]
                self.assertEqual(cjob["env"]["TARGET"], target)
                downloads = [s for s in cjob["steps"] if s.get("uses", "").startswith("actions/download-artifact")]
                selected = next(s for s in downloads if s["with"].get("name") == artifact)
                self.assertEqual(selected["with"]["path"], "target/browser-producer-archive")
                verify_step = next(s for s in cjob["steps"] if
                                   "verify_nurabrowser_runtime.py target/browser-producer-download" in s.get("run", ""))
                self.assertIn("nurabrowser_runtime_archive.py unpack", verify_step["run"])
                self.assertIn("--manifest-sha256", verify_step["run"])


if __name__ == "__main__":
    unittest.main()
