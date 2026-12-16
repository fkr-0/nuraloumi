#!/usr/bin/env python3
"""Native DOM acceptance driver. Run INSIDE an isolated software WPE container.

Pass a foreground launcher for the exact build, with a {url} argument.
The server and browser run in the same container with --network none.
--self-test validates the fixture, not a browser.
"""
import argparse
import functools
import http.server
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import urllib.request

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--mode", choices=["stock", "disabled", "candidate"], default="candidate")
parser.add_argument("--self-test", action="store_true")
parser.add_argument("--timeout", type=int, default=180)
parser.add_argument("launcher", nargs=argparse.REMAINDER)
args = parser.parse_args()
launcher = args.launcher
if launcher and launcher[0] == "--":
    launcher = launcher[1:]
if not args.self_test and not any("{url}" in part for part in launcher):
    parser.error("supply a foreground software WPE launcher with {url}")
here = Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    def ffmpeg(*output):
        subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error",
                        "-f", "lavfi", "-i", "testsrc2=size=160x90:rate=10",
                        "-t", "20", "-c:v", "libx264", "-threads", "1",
                        "-profile:v", "baseline", "-level:v", "3.0", "-preset", "ultrafast",
                        "-g", "10", "-keyint_min", "10", "-sc_threshold", "0",
                        *map(str, output)], check=True, timeout=60)
    ffmpeg("-f", "hls", "-hls_time", "1", "-hls_list_size", "0",
           "-hls_segment_filename", root / "seg%02d.ts", root / "vod.m3u8")
    ffmpeg("-movflags", "frag_keyframe+empty_moov+default_base_moof", root / "mse.mp4")
    assert len(list(root.glob("seg*.ts"))) == 20
    (root / "index.html").write_bytes((here / "browser-acceptance.html").read_bytes())
    finished = threading.Event()
    stage = 0
    reports = []
    lock = threading.Lock()
    class Handler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, fmt, *values):
            pass
        def do_GET(self):
            if self.path.split("?")[0] == "/live.m3u8":
                with lock:
                    current = stage
                start = current * 4
                end = start + 8
                lines = ["#EXTM3U", "#EXT-X-VERSION:3", "#EXT-X-TARGETDURATION:1",
                         f"#EXT-X-MEDIA-SEQUENCE:{start}"]
                for i in range(start, end):
                    lines.extend(["#EXTINF:1.000,", f"seg{i:02d}.ts"])
                if current == 2:
                    lines.append("#EXT-X-ENDLIST")
                body = ("\n".join(lines) + "\n").encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/vnd.apple.mpegurl")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)
            elif self.path == "/redirect.m3u8":
                self.send_response(302)
                self.send_header("Location", "/live.m3u8")
                self.end_headers()
            else:
                super().do_GET()
        def do_POST(self):
            global stage
            try:
                n = int(self.headers.get("Content-Length", "0"))
                if not 0 <= n <= 65536:
                    raise ValueError("body too large")
                data = json.loads(self.rfile.read(n))
                with lock:
                    if self.path == "/stage" and data in (0, 1, 2):
                        stage = data
                    elif self.path == "/report" and isinstance(data, dict):
                        reports.append(data)
                        print(json.dumps(data, sort_keys=True), flush=True)
                        finished.set()
                    else:
                        raise ValueError("invalid request")
                self.send_response(204)
                self.end_headers()
            except (ValueError, TypeError):
                self.send_error(400)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Handler, directory=td))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    proc = None
    try:
        if args.self_test:
            for i in range(3):
                with urllib.request.urlopen(urllib.request.Request(base + "/stage", data=str(i).encode(), method="POST")) as r:
                    assert r.status == 204
                with urllib.request.urlopen(base + "/live.m3u8") as r:
                    body = r.read().decode()
                    assert f"#EXT-X-MEDIA-SEQUENCE:{i*4}" in body
                    assert body.count("#EXTINF:") == 8
                    assert ("#EXT-X-ENDLIST" in body) == (i == 2)
            for path in ("/index.html", "/vod.m3u8", "/mse.mp4", "/seg00.ts", "/redirect.m3u8"):
                with urllib.request.urlopen(base + path) as r:
                    assert r.status == 200 and r.read()
            print("fixture self-test PASS (no browser executed)", flush=True)
        else:
            env = dict(os.environ, WEBKIT_GST_LIVE_SEEKABLE_RANGE="1" if args.mode == "candidate" else "0",
                       LIBGL_ALWAYS_SOFTWARE="1")
            url = base + "/index.html?mode=" + args.mode
            proc = subprocess.Popen([part.replace("{url}", url) for part in launcher], env=env)
            if not finished.wait(args.timeout):
                raise SystemExit("FAIL: no completed DOM report before deadline")
            report = reports[-1]
            if not report.get("complete") or report.get("mode") != args.mode:
                raise SystemExit("FAIL: incomplete or wrong-mode DOM report")
            if not report.get("pass"):
                raise SystemExit("FAIL: DOM acceptance")
    finally:
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        server.shutdown()
        server.server_close()
        thread.join()
