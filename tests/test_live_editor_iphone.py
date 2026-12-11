"""Tapping links in the live editor on an iPhone (mobile Safari engine).

Kept apart from test_live_editor.py because each module needs its own
Playwright instance: the Chromium tests hold one for the whole module.
Needs Playwright and WebKit; skipped when WebKit is missing.
"""
import pytest

sync_api = pytest.importorskip("playwright.sync_api")

from tests.test_format_shortcuts import server  # noqa: E402,F401
from tests.test_live_editor import _links_page  # noqa: E402


@pytest.fixture(scope="module")
def webkit():
    with sync_api.sync_playwright() as p:
        try:
            b = p.webkit.launch()
        except Exception:
            pytest.skip("no WebKit for Playwright")
        yield b, p.devices["iPhone 13"]
        b.close()


def test_tap_opens_link(server, webkit):
    browser, device = webkit
    ctx, pg = _links_page(server, browser, **device)
    pg.locator(".cm-lp-link").nth(1).tap()
    assert pg.evaluate("window.__opened") == ["https://www.example.net/b"]
    assert not pg.evaluate("liveView.hasFocus")          # no keyboard for a link tap
    ctx.close()


def test_tap_on_active_line_edits_instead(server, webkit):
    browser, device = webkit
    ctx, pg = _links_page(server, browser, **device)
    pg.evaluate("liveView.focus(); liveView.dispatch({ selection: { anchor: liveView.state.doc.line(3).to } }); 0")
    pg.locator(".cm-lp-link").nth(1).tap()
    assert pg.evaluate("window.__opened") == []
    ctx.close()
