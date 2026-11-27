"""Serve the interactive EPANET laboratory on loopback."""

from __future__ import annotations

import argparse
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .experiment import KINDS, demo

WEB = Path(__file__).resolve().parent / "web"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
}


class Laboratory(BaseHTTPRequestHandler):
    def respond(self, code, content_type, body):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def json_response(self, code, value):
        self.respond(code, "application/json", json.dumps(value, allow_nan=False).encode("utf-8"))

    def do_GET(self):
        url = urlparse(self.path)
        if url.path in STATIC:
            name, content_type = STATIC[url.path]
            self.respond(200, content_type, (WEB / name).read_bytes())
            return
        if url.path != "/api/run":
            self.json_response(404, {"error": "Page not found"})
            return

        try:
            query = parse_qs(url.query, max_num_fields=8)
            kind = query.get("case", ["masked"])[0]
            seed = int(query.get("seed", ["149"])[0])
            rows = ("A", "B", "C", "D")
            leak = rows.index(query.get("leak", ["A"])[0])
            deficit = rows.index(query.get("deficit", ["C"])[0])
            if kind not in KINDS or not 0 <= seed < 2**31 or leak == deficit:
                raise ValueError("Choose a listed case, a valid seed, and distinct rows")
        except (ValueError, IndexError) as error:
            self.json_response(400, {"error": str(error)})
            return
        try:
            self.json_response(200, demo(kind, seed, (leak, deficit)))
        except RuntimeError as error:
            self.log_error("EPANET failure: %s", error)
            self.json_response(500, {"error": "EPANET could not solve this run. See the local server log."})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Laboratory) as server:
        print(f"RowProbe simulator at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
