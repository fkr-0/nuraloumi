#!/usr/bin/env python3
"""Command-wiring regression only; no compiler, build or target execution."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

BUILD = Path(__file__).with_name("build.sh").resolve()


class BuildContract(unittest.TestCase):
    def test_selected_compiler_and_dependency_preflight(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            tools = root / "bin"
            tools.mkdir()
            trace = root / "trace"
            xml = root / "xdg.xml"
            xml.touch()
            for name, body in {
                "pkg-config": '''[ "${MISSING_METADATA:-0}" = 0 ] || exit 1
case "$1" in
  --exists) exit 1 ;;
  --cflags) printf '%s\\n' '-I/target/include' ;;
  --libs) printf '%s\\n' '-L/target/lib -ljson-glib-1.0' ;;
  *) exit 2 ;;
esac
''',
                "make": 'printf "make %s\\n" "$*" >> "$TRACE"\n',
                "target-cc": 'printf "cc %s\\n" "$*" >> "$TRACE"\n',
                "wayland-scanner": 'printf "scanner %s\\n" "$*" >> "$TRACE"\n',
            }.items():
                p = tools / name
                p.write_text("#!/bin/sh\nset -eu\n" + body)
                p.chmod(0o700)
            env = dict(PATH=f"{tools}:/usr/bin:/bin", HOME=tmp,
                       CC="target-cc", TRACE=str(trace),
                       SOIE_SRC=str(root / "src"), SOIE_SURFACE=str(root / "surface"),
                       OUT=str(root / "out"), XDG_SHELL_XML=str(xml),
                       CFLAGS="-march=armv7-a -mfpu=vfpv3-d16 -mfloat-abi=hard")
            bad = subprocess.run(["sh", BUILD], env=dict(env, MISSING_METADATA="1"))
            self.assertNotEqual(bad.returncode, 0)
            self.assertFalse(trace.exists())
            self.assertFalse((root / "out").exists())
            subprocess.run(["sh", BUILD], env=env, check=True)
            lines = trace.read_text().splitlines()
            self.assertEqual(len(lines), 4, lines)
            self.assertIn("CC=target-cc", lines[2])
            self.assertTrue(lines[2].startswith("make "))
            self.assertTrue(lines[3].startswith("cc "))
            self.assertIn("-mfpu=vfpv3-d16", lines[3])
            self.assertIn("-I/target/include", lines[3])
            self.assertIn("-L/target/lib -ljson-glib-1.0", lines[3])


if __name__ == "__main__":
    unittest.main()
