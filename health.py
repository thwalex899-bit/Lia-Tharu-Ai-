"""
health.py — Render / Railway ke liye chhota health server.

Render free web service ko ek HTTP port chahiye hota hai, warna service
"healthy" nahi maani jaati. Ye server bas 200 OK return karta hai.
Bot alag process me chalta hai (start.sh dekho).
"""

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.getenv("PORT", "8080"))


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        body = b"Samir bot OK"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_HEAD(self):  # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()

    def log_message(self, *args):  # logs clean rakho
        pass


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    print(f"Health server listening on 0.0.0.0:{PORT}", flush=True)
    server.serve_forever()
