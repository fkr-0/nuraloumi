#!/usr/bin/env python3
"""Compile and execute the *applied WebKit helper* with real GStreamer.

Run inside the producer's target-ABI Docker environment after source patching.
No device, browser, media playback, network, or external test input is needed.
"""
import argparse
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path, help='patched WebKit source directory')
    parser.add_argument('--require-armv7', action='store_true')
    args = parser.parse_args()
    source = (args.source / 'Source/WebCore/platform/graphics/gstreamer/VideoDecoderGStreamer.cpp').read_text()
    helper = re.findall(r'^static bool setVideoDecoderDimensions\([^\n]+\)\n\{\n.*?^\}', source, re.M | re.S)
    if len(helper) != 1 or source.count('if (!setVideoDecoderDimensions(m_inputCaps.get(), config.width, config.height))') != 1:
        raise SystemExit('missing or disconnected typed caps helper')
    if 'G_TYPE_INT, config.width' in source or 'G_TYPE_INT, config.height' in source:
        raise SystemExit('unsafe untyped dimension argument remains')
    test = Path(__file__).with_name('webcodecs-gstreamer-dimensions-test.cpp').read_text()
    flags = shlex.split(subprocess.check_output(['pkg-config', '--cflags', '--libs', 'gstreamer-1.0'], text=True, timeout=15))
    cxx = shlex.split(os.environ.get('CXX', 'c++'))
    with tempfile.TemporaryDirectory(prefix='webcodecs-dimensions-') as td:
        p = Path(td)
        (p / 'helper.inc').write_text(helper[0] + '\n')
        (p / 'test.cpp').write_text(test)
        opts = ['-std=c++20', '-Wall', '-Wextra', '-Werror'] + shlex.split(os.environ.get('CXXFLAGS', ''))
        if args.require_armv7:
            opts.append('-DNURA_REQUIRE_ARMV7=1')
        subprocess.run(cxx + opts + [str(p / 'test.cpp'), '-o', str(p / 'test')] + flags, check=True, timeout=120)
        subprocess.run([str(p / 'test')], env={**os.environ, 'G_DEBUG': 'fatal-criticals'}, check=True, timeout=20)


if __name__ == '__main__':
    main()
