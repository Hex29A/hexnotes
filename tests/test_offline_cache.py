"""The service worker keeps the app shell when the server answers an error."""
import functools
import http.server
import threading
from pathlib import Path

import pytest

pytest.importorskip("playwright.sync_api")

from tests.test_format_shortcuts import browser  # noqa: E402,F401

STATIC = Path(__file__).resolve().parent.parent / "static"


def test_error_page_is_not_cached_as_the_app(browser):
    broken = []

    class Handler(http.server.SimpleHTTPRequestHandler):
        def do_GET(self):
            if broken and self.path == "/":
                self.send_response(502)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"BAD GATEWAY")
                return
            super().do_GET()

        def log_message(self, *args):
            pass

    srv = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(Handler, directory=str(STATIC)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    ctx = browser.new_context()
    try:
        pg = ctx.new_page()
        pg.goto(f"http://127.0.0.1:{srv.server_port}/")
        pg.evaluate("navigator.serviceWorker.ready.then(() => 1)")
        pg.reload()
        broken.append(True)
        pg.reload()
        assert "BAD GATEWAY" in pg.inner_text("body")
        ctx.set_offline(True)
        srv.shutdown()
        srv.server_close()
        pg.reload()
        assert "BAD GATEWAY" not in pg.inner_text("body")
    finally:
        ctx.close()
