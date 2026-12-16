#!/usr/bin/env python3
"""Compare real app-adapter JS0/JS1 in a network-none disposable Docker SDK.

Only generated ordinary loopback fixtures; no remote sites or downloaded JS.
The test records feature presence separately from behavioral assertions.
"""
import argparse
import http.server
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import threading
import time
from html.parser import HTMLParser
from urllib.parse import parse_qs, urlsplit

from test_rpc import wait

HTML = b"""<!doctype html><html><head><title>C1 static</title>
<link rel="stylesheet" href="/style.css"></head><body>
<h1 id="headline">Ordinary page</h1>
<form action="/submitted" method="get" id="form">
<input name="q" value="initial"><button>Go</button></form>
<div style="height:1800px">Long ordinary page</div>
<noscript>JS0 reference</noscript><script src="/fixture.js"></script>
</body></html>"""

SCRIPT = b"""
(function () {
  var out = {};
  var names = ["fetch", "XMLHttpRequest", "URL", "URLSearchParams",
      "MutationObserver", "IntersectionObserver", "ResizeObserver",
      "customElements", "localStorage", "sessionStorage", "history",
      "Worker", "ServiceWorker", "WebSocket", "MediaSource",
      "ReadableStream", "AbortController", "requestAnimationFrame"];
  names.forEach(function (name) { out[name] = typeof globalThis[name]; });
  function result(name, fn) {
      try { out[name] = String(fn()); } catch(e) { out[name] = "error:" + e.name; }
  }
  result("dom", function () {
      var h = document.querySelector("#headline");
      h.textContent = "changed";
      var span = document.createElement("span");
      span.id = "new"; h.appendChild(span);
      return document.getElementById("new") === span &&
          h.textContent === "changed";
  });
  result("css", function () {
      return getComputedStyle(document.getElementById("headline")).color;
  });
  result("form", function () {
      var input = document.querySelector("input");
      input.value = "ordinary";
      return new FormData(document.getElementById("form")).get("q") === "ordinary";
  });
  result("scroll", function () {
      window.scrollTo(0, 300);
      return window.scrollY > 0;
  });
  function finish() {
      location.href = "/result?" + Object.keys(out).map(function(k) {
          return encodeURIComponent(k) + "=" + encodeURIComponent(out[k]);
      }).join("&");
  }
  try {
      fetch("/api").then(function(r) { return r.text(); }).then(function(t) {
          out.fetch_result = String(t === "ordinary-response"); finish();
      }, function() { out.fetch_result = "rejected"; finish(); });
  } catch(e) { out.fetch_result = "error:" + e.name; finish(); }
})();
"""

FORM = b"""<!doctype html><title>C1 form</title>
<form action="/submitted" method="get" id="f"><input name="q" value="ordinary"></form>
<script>document.getElementById("f").submit();</script>"""

# Exact retained data-v fragments, not an actual site or media execution.
# Only inert div markup is admitted; URLs inside JSON remain data.
class RetainedFragment(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.payload = None

    def handle_starttag(self, tag, attrs):
        assert tag == "div" and self.payload is None, (tag, attrs)
        data = dict(attrs)
        assert set(data) == {"class", "data-v-type", "data-v"}, set(data)
        assert data["data-v-type"] == "MediaPlayer"
        self.payload = json.loads(data["data-v"])

    def handle_endtag(self, tag):
        assert tag == "div", tag

    def handle_data(self, data):
        assert not data.strip(), data


REPRESENTATIVE_SCRIPT = b"""
<script>
var result = {};
try {
    var player = document.querySelector('[data-v-type="MediaPlayer"]');
    var data = JSON.parse(player.getAttribute("data-v"));
    var media = [];
    data.mc.streams.forEach(function(s) {
        s.media.forEach(function(m) { media.push(m.mimeType); });
    });
    result.playerType = data.playerType;
    result.media = media.join(",");
} catch(e) { result.error = e.name; }
try {
    var video = document.createElement("video");
    ["play", "canPlayType", "requestVideoFrameCallback",
     "getVideoPlaybackQuality"].forEach(function(n) { result[n] = typeof video[n]; });
    result.hls = video.canPlayType("application/vnd.apple.mpegurl");
    result.mp4 = video.canPlayType("video/mp4");
} catch(e) { result.videoError = e.name; }
location.href = "/representative-result?" + Object.keys(result).map(function(k) {
    return encodeURIComponent(k) + "=" + encodeURIComponent(result[k]);
}).join("&");
</script>
"""


class Fixture(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        data = {
            "/": (HTML, "text/html"),
            "/style.css": (b"#headline { color: rgb(12, 34, 56); }", "text/css"),
            "/fixture.js": (SCRIPT, "application/javascript"),
            "/api": (b"ordinary-response", "text/plain"),
            "/result": (b"<!doctype html><title>C1 result</title><p>Result</p>", "text/html"),
            "/form": (FORM, "text/html"),
            "/submitted": (b"<!doctype html><title>C1 submitted</title><p>Submitted</p>", "text/html"),
            "/representative-result": (b"<!doctype html><title>C1 representative result</title>", "text/html"),
        }
        data.update(self.server.representative)
        self.server.requests.append(self.path)
        body, content_type = data.get(path, (b"not found", "text/plain"))
        self.send_response(200 if path in data else 404)
        self.send_header("Content-Type", content_type + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def run(binary, js1, representative=()):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    server.requests = []
    server.representative = {}
    expected = []
    for i, file in enumerate(representative):
        fragment = file.read_bytes()
        parser = RetainedFragment()
        parser.feed(fragment.decode("utf-8"))
        parser.close()
        assert parser.payload is not None, file
        payload = parser.payload
        media = [m["mimeType"] for stream in payload["mc"]["streams"]
                 for m in stream["media"]]
        expected.append((file.name, payload["playerType"], ",".join(media)))
        page = b"<!doctype html><title>C1 retained</title>" + fragment
        server.representative[f"/retained-{i}"] = (
            page + REPRESENTATIVE_SCRIPT, "text/html")
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f"http://127.0.0.1:{server.server_port}"
    failures = []
    try:
        with tempfile.TemporaryDirectory(prefix="c1-soie-") as directory:
            path = Path(directory) / "nura-soie.sock"
            env = dict(os.environ, XDG_RUNTIME_DIR=directory)
            flag = "--headless-js1-test" if js1 else "--headless-test"
            if js1:
                for args in ([], ["--headless-test"]):
                    refused = subprocess.run([binary, *args], env=env, timeout=5)
                    assert refused.returncode == 2 and not path.exists()
            else:
                refused = subprocess.run([binary, "--headless-js1-test"], env=env, timeout=5)
                assert refused.returncode == 2 and not path.exists()
            proc = subprocess.Popen([binary, flag], env=env)
            try:
                def rpc(command, argument=None):
                    data = {"command": command}
                    if argument is not None:
                        data["argument"] = argument
                    with socket.socket(socket.AF_UNIX) as conn:
                        conn.settimeout(3)
                        conn.connect(str(path))
                        conn.sendall(json.dumps(data).encode() + b"\n")
                        with conn.makefile("rb") as stream:
                            reply = json.loads(stream.readline(8192))
                    assert reply["ok"], reply
                    return reply["result"]

                def settled(title):
                    def ready():
                        s = rpc("uri")
                        return s if s["title"] == title and not s["is_loading"] else False
                    return wait(ready, 20)

                wait(lambda: rpc("uri")["initial_load"] == "finished", 15)
                caps = rpc("capabilities")
                assert caps["javascript"] is js1
                assert caps["process_sandbox"] is False
                assert caps["downloads"] is False
                start = time.monotonic()
                rpc("open", base + "/")
                if not js1:
                    settled("C1 static")
                    assert not any(urlsplit(x).path in ("/fixture.js", "/api", "/result")
                                   for x in server.requests)
                    print(json.dumps({"profile": "JS0", "requests": server.requests,
                                      "load_ms": round((time.monotonic()-start)*1000),
                                      "capabilities": caps}, sort_keys=True))
                else:
                    for n in range(2):
                        if n:
                            rpc("tab-new")
                            rpc("open", base + "/")
                        status = settled("C1 result")
                        results = {k: v[0] for k, v in
                                   parse_qs(urlsplit(status["uri"]).query).items()}
                        print(json.dumps({"profile": "JS1", "tab": n,
                                          "fixture": results,
                                          "load_and_script_ms": round((time.monotonic()-start)*1000),
                                          "capabilities": caps}, sort_keys=True))
                        for name in ("dom", "form", "fetch_result", "scroll"):
                            if results.get(name) != "true":
                                failures.append(f"tab {n}: {name}={results.get(name)!r}")
                        if results.get("css") not in ("rgb(12, 34, 56)", "rgb(12,34,56)"):
                            failures.append(f"tab {n}: css={results.get('css')!r}")
                        start = time.monotonic()
                    rpc("open", base + "/form")
                    status = settled("C1 submitted")
                    assert parse_qs(urlsplit(status["uri"]).query).get("q") == ["ordinary"]
                    rpc("tab-close", "1")
                    settled("C1 result")
                    print("PASS: actual form navigation and retained tab")
                    for i, (name, player_type, media) in enumerate(expected):
                        rpc("open", base + f"/retained-{i}")
                        status = settled("C1 representative result")
                        result = {k: v[0] for k, v in
                                  parse_qs(urlsplit(status["uri"]).query,
                                           keep_blank_values=True).items()}
                        print(json.dumps({"retained_fragment": name,
                                          "observation": result}, sort_keys=True))
                        assert result.get("playerType") == player_type, result
                        assert result.get("media") == media, result
                    if expected:
                        print("PASS: exact retained player metadata; no media loaded")
                rss = Path(f"/proc/{proc.pid}/status").read_text()
                print("\n".join(line for line in rss.splitlines()
                                if line.startswith(("VmRSS:", "VmHWM:"))))
                print("Requests:", json.dumps(server.requests))
            finally:
                proc.terminate()
                assert proc.wait(timeout=5) == 0
            assert not path.exists()
    finally:
        server.shutdown()
        server.server_close()
    if failures:
        raise AssertionError("; ".join(failures))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("binary")
    parser.add_argument("--js1", action="store_true")
    parser.add_argument("--representative", type=Path, action="append", default=[])
    args = parser.parse_args()
    run(args.binary, args.js1, args.representative)
