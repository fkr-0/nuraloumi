#!/usr/bin/env python3
"""Real libsoie engine RPC smoke. Run only in isolated Docker."""
import http.server
import json
import os
from pathlib import Path
import socket
import stat
import subprocess
import sys
import tempfile
import threading
import time


class Fixture(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        title = {"/one": "Alpha document", "/two": "Beta document"}.get(self.path, "Unexpected")
        body = f"<html><head><title>{title}</title></head><body><h1>{title}</h1></body></html>".encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


def wait(fn, seconds=8):
    until = time.monotonic() + seconds
    last = None
    while time.monotonic() < until:
        try:
            last = fn()
            if last:
                return last
        except (OSError, ValueError):
            pass
        time.sleep(0.05)
    raise AssertionError(f"deadline exceeded: {last!r}")


def smoke(binary):
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Fixture)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    base = f"http://127.0.0.1:{server.server_port}"
    with tempfile.TemporaryDirectory(prefix="s2-rpc-") as directory:
        root = Path(directory)
        path = root / "nura-soie.sock"
        wpe = root / "nura-browser.sock"
        # Foreign backend identity must be untouched.
        wpe.write_text("WPE sentinel")
        env = dict(os.environ, XDG_RUNTIME_DIR=directory)

        def raw(frame):
            with socket.socket(socket.AF_UNIX) as conn:
                conn.settimeout(1)
                conn.connect(str(path))
                conn.sendall(frame)
                with conn.makefile("rb") as stream:
                    line = stream.readline(8192)
                assert line.endswith(b"\n")
                return json.loads(line)

        def rpc(command, argument=None, error=None):
            data = {"command": command}
            if argument is not None:
                data["argument"] = argument
            response = raw(json.dumps(data).encode() + b"\n")
            if error is not None:
                assert response == {"ok": False, "error": error}, response
                return
            assert response["ok"], response
            return response["result"]

        def launch():
            proc = subprocess.Popen([binary, "--headless-test"], env=env)
            try:
                wait(lambda: rpc("uri").get("initial_load") == "finished")
                assert proc.poll() is None
                assert stat.S_IMODE(path.stat().st_mode) == 0o600
                return proc
            except BaseException:
                proc.terminate()
                proc.wait(timeout=3)
                raise

        def page(title, uri):
            def ready():
                status = rpc("uri")
                return status if status["title"] == title and status["uri"] == uri and not status["is_loading"] else False
            return wait(ready)

        proc = launch()
        try:
            caps = rpc("capabilities")
            assert caps["backend"] == "soie" and caps["protocol"] == 1
            assert caps["engine_version"] == "0.2.1", caps
            assert caps["javascript"] is False and caps["stop"] is False
            assert caps["wayland"] is False and caps["process_sandbox"] is False
            cli = os.getenv("NURABROWSER_RPC_CLI")
            if cli:
                def remote(*args, selected="soie"):
                    cli_env = dict(env)
                    cli_env.pop("NURABROWSER_BACKEND", None)
                    if selected is not None:
                        cli_env["NURABROWSER_BACKEND"] = selected
                    return subprocess.run([cli, "--remote", *args], env=cli_env,
                                          capture_output=True, text=True, timeout=3)
                response = remote("capabilities")
                assert response.returncode == 0, response.stderr
                assert json.loads(response.stdout)["result"]["backend"] == "soie"
                response = remote("uri", selected=None)
                assert response.returncode != 0, "WPE default must not route to Soie"
                response = remote("stop")
                assert response.returncode != 0 and "does not support" in response.stderr
                response = remote("open", base + "/one")
                assert response.returncode == 0, response.stderr
                page("Alpha document", base + "/one")
                rpc("open", "about:blank")
                wait(lambda: rpc("uri")["uri"] == "about:blank")
                print("PASS: real Rust BrowserRpc CLI backend selection and action")
            assert rpc("uri")["uri"] == "about:blank"
            rpc("open", base + "/one")
            page("Alpha document", base + "/one")
            rpc("open", base + "/two")
            assert page("Beta document", base + "/two")["can_go_back"]
            rpc("back")
            assert page("Alpha document", base + "/one")["can_go_forward"]
            rpc("reload")
            assert page("Alpha document", base + "/one")["can_go_forward"]
            rpc("forward")
            page("Beta document", base + "/two")
            rpc("tab-new")
            assert rpc("tabs")["active"] == 1
            rpc("open", base + "/one")
            page("Alpha document", base + "/one")
            rpc("tab-select", "0")
            page("Beta document", base + "/two")
            rpc("tab-close", "0")
            assert rpc("tabs")["active"] == 0
            page("Alpha document", base + "/one")
            for _ in range(5):
                rpc("tab-new")
            assert len(rpc("tabs")["tabs"]) == 6
            rpc("tab-new", error="tab_limit")
            for _ in range(6):
                rpc("tab-close", "0")
            assert len(rpc("tabs")["tabs"]) == 1
            assert rpc("uri")["uri"] == "about:blank"
            rpc("tab-select", "5", error="invalid_tab")
            rpc("open", "file:///etc/passwd", error="invalid_argument")
            rpc("open", "javascript:alert(1)", error="invalid_argument")
            rpc("stop", error="unsupported")
            # A refused connection is a genuine Soie-generated error page,
            # not a fabricated success or an invented structured error.
            with socket.socket() as refused:
                refused.bind(("127.0.0.1", 0))
                dead = f"http://127.0.0.1:{refused.getsockname()[1]}/unreachable"
                rpc("open", dead)
                page("Error", dead)
            rpc("open", "about:blank")
            wait(lambda: rpc("uri")["uri"] == "about:blank")
            rpc("execute", error="unknown_command")
            assert raw(b'{"command":"uri","extra":1}\n')["error"] == "invalid_request"
            assert raw(b'{"command":"ur\\u0000i"}\n')["error"] == "invalid_json"
            assert raw(b"x" * 8192)["error"] == "frame_too_large"
            other = subprocess.run([binary, "--headless-test"], env=env, timeout=3)
            assert other.returncode != 0 and rpc("uri")["uri"] == "about:blank"
            assert wpe.read_text() == "WPE sentinel"
            print("PASS: real HTTP titles/history/reload/tabs, bounds, unsupported actions, socket collision, WPE isolation")
        finally:
            proc.terminate()
            assert proc.wait(timeout=3) == 0
        assert not path.exists(), "owned socket retained after graceful stop"
        proc = launch()
        try:
            assert len(rpc("tabs")["tabs"]) == 1
            assert rpc("uri")["uri"] == "about:blank"
        finally:
            proc.terminate()
            assert proc.wait(timeout=3) == 0
        assert not path.exists()
        assert wpe.read_text() == "WPE sentinel"
        print("PASS: process restart after graceful shutdown")
    server.shutdown()
    server.server_close()


if __name__ == "__main__":
    smoke(sys.argv[1])
