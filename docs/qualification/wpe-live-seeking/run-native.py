#!/usr/bin/env python3
"""Docker-only real GStreamer playbin experiment, loopback-only fixture."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
import re
from pathlib import Path
import subprocess
import tempfile
import threading
import time

here = Path(__file__).resolve().parent
def run(args, **kw):
    return subprocess.run(args, check=True, timeout=120, **kw)
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    flags = subprocess.check_output(["pkg-config", "--cflags", "--libs", "gstreamer-1.0"], text=True).split()
    run(["cc", "-Wall", "-Wextra", "-Werror", str(here / "probe.c"), "-o", str(root / "probe"), *flags])
    # Small, deterministic 1-second keyframe segments; no input download.
    run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-t", "12", "-c:v", "libx264",
         "-threads", "1", "-preset", "ultrafast", "-g", "10", "-keyint_min", "10", "-sc_threshold", "0",
         "-c:a", "aac", "-f", "hls", "-hls_time", "1", "-hls_list_size", "0",
         "-hls_segment_filename", str(root / "seg%02d.ts"), str(root / "vod.m3u8")])
    playlist = (root / "vod.m3u8").read_text()
    assert "#EXT-X-ENDLIST" in playlist
    segments = sorted(root.glob("seg*.ts"))
    assert len(segments) == 12, segments
    first = None
    class Handler(SimpleHTTPRequestHandler):
        def do_GET(self):
            global first
            if self.path == "/live.m3u8":
                now = time.monotonic()
                if first is None:
                    first = now
                stage = min(3, int((now - first) // 4))
                start = stage * 2
                end = 6 + stage * 2
                lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:1",
                         f"#EXT-X-MEDIA-SEQUENCE:{start}"]
                for i in range(start, end):
                    lines += ["#EXTINF:1.000,", segments[i].name]
                if stage == 3:
                    lines += ["#EXT-X-ENDLIST"]
                body = ("\n".join(lines) + "\n").encode()
                print(f"fixture stage={stage} segments={start}:{end} endlist={stage == 3}", flush=True)
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.apple.mpegurl")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            else:
                super().do_GET()
        def log_message(self, fmt, *args):
            pass
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Handler, directory=td))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    base = f"http://127.0.0.1:{server.server_port}"
    failures = []
    try:
        for name, uri, duration in (("live-sliding", base + "/live.m3u8", "23"),
                                    ("finite-vod", base + "/vod.m3u8", "6"),
                                    ("nonseekable", "nonseekable", "5")):
            print("CASE", name, flush=True)
            result = subprocess.run([str(root / "probe"), uri, duration], text=True, capture_output=True, timeout=int(duration) + 12)
            print(result.stdout, end="", flush=True)
            print(result.stderr, end="", flush=True)
            if result.returncode:
                failures.append((name, result.returncode))
            if name == "finite-vod" and "classification=finite" not in result.stdout:
                failures.append((name, "missing finite duration"))
            if name == "nonseekable" and "classification=live-window" in result.stdout:
                failures.append((name, "false live window"))
            if name == "live-sliding":
                windows = {tuple(map(int, x)) for x in re.findall(r"start_ns=(\d+) stop_ns=(\d+) classification=live-window", result.stdout)}
                if len(windows) < 2 or "bus=EOS" not in result.stdout:
                    failures.append((name, "missing sliding windows or EOS"))
            if os.environ.get("NURA_PROBE_SEEK_CORRELATION") and name != "nonseekable":
                accepted = re.search(r"seek seqnum=(\d+) accepted=1", result.stdout)
                if not accepted:
                    failures.append((name, "seek not accepted"))
                else:
                    seq = accepted.group(1)
                    for sink in ("audio", "video"):
                        for event in ("SEGMENT", "BUFFER"):
                            if f"sink={sink} {event} seqnum={seq}" not in result.stdout:
                                failures.append((name, f"missing correlated {sink} {event}"))
                    if not re.search(r"seek-correlation summary seqnum=" + seq + r" async_after=[1-9]\d* matched=\d+", result.stdout):
                        failures.append((name, "missing pipeline ASYNC_DONE observation"))
    finally:
        server.shutdown()
        server.server_close()
        t.join()
    print("control failures:", failures, flush=True)
    raise SystemExit(bool(failures))
