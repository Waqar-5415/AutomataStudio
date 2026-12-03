"""
server.py - Tiny local web server (Python standard library only).

It serves the user interface in ./web and exposes the automata engine as a
small JSON API on http://127.0.0.1:<port>  (nothing leaves your computer).

    GET  /api/expression   -> the expression this analyzer is built for
    POST /api/analyze      -> {regex, algorithm}            full RE->NFA->DFA->min result
    POST /api/simulate     -> {regex, strings[], automaton} step-by-step simulation
    POST /api/dot          -> {regex, kind}                 Graphviz DOT text
"""
from __future__ import annotations

import json
import mimetypes
import socket
import threading
import webbrowser
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from .analysis import analyze, run_simulation, to_dot
from .config import EXPRESSION

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DATA = ROOT / "data"

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("image/svg+xml", ".svg")


@lru_cache(maxsize=64)
def _analyze_cached(regex: str, algorithm: str) -> str:
    return json.dumps(analyze(regex, algorithm), ensure_ascii=False)


class Handler(BaseHTTPRequestHandler):
    server_version = "TOAStudio/1.0"

    # ---- helpers ---------------------------------------------------------
    def _send(self, code: int, body: bytes, ctype: str):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, obj, code: int = 200):
        body = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False)
        self._send(code, body.encode("utf-8"), "application/json; charset=utf-8")

    def log_message(self, fmt, *args):          # keep the console quiet
        pass

    # ---- GET -------------------------------------------------------------
    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/api/expression":
            return self._json({"regex": EXPRESSION})
        if path == "/":
            path = "/index.html"
        target = (WEB / path.lstrip("/")).resolve()
        if WEB.resolve() not in target.parents and target != WEB.resolve():
            return self._send(403, b"Forbidden", "text/plain")
        if not target.is_file():
            return self._send(404, b"Not found", "text/plain")
        ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
            ctype += "; charset=utf-8"
        self._send(200, target.read_bytes(), ctype)

    # ---- POST ------------------------------------------------------------
    def do_POST(self):
        path = urlparse(self.path).path
        try:
            length = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception:
            return self._json({"ok": False, "error": {"message": "Bad request body."}}, 400)
        try:
            if path == "/api/analyze":
                return self._json(_analyze_cached(str(payload.get("regex", "")),
                                                  str(payload.get("algorithm", "hopcroft"))))
            if path == "/api/simulate":
                strings = [str(s) for s in payload.get("strings", [])][:200]
                return self._json(run_simulation(str(payload.get("regex", "")), strings,
                                                 str(payload.get("automaton", "dfa"))))
            if path == "/api/dot":
                res = json.loads(_analyze_cached(str(payload.get("regex", "")), "hopcroft"))
                if not res.get("ok"):
                    return self._json(res)
                kind = str(payload.get("kind", "dfa"))
                data = {"nfa": res["nfa"], "dfa": res["dfa"],
                        "min": res["minimization"]["min_dfa"]}[kind]
                return self._json({"ok": True, "dot": to_dot(kind, data)})
        except Exception as exc:                 # never crash the server
            return self._json({"ok": False, "error": {"message": f"Internal error: {exc}"}}, 500)
        return self._json({"ok": False, "error": {"message": "Unknown endpoint."}}, 404)


def _free_port(preferred: int) -> int:
    for port in range(preferred, preferred + 40):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise RuntimeError("No free port found.")


def serve(port: int = 8050, open_browser: bool = True) -> None:
    port = _free_port(port)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://127.0.0.1:{port}/"
    print("=" * 64)
    print("  Automata Studio   |   RE -> NFA -> DFA -> Minimized DFA")
    print(f"  Expression: {EXPRESSION}")
    print(f"  Running at  {url}")
    print("  Press Ctrl+C in this terminal to stop.")
    print("=" * 64)
    if open_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
