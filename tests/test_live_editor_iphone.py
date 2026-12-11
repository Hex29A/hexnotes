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


def _note_page(server, browser, name, text, **ctx_args):
    import backend.main as bm
    from tests.test_format_shortcuts import TOKEN
    from tests.test_live_editor_blocks import _wait
    url, notes = server
    (notes / f"{name}.md").write_text(text)
    bm.build_index()
    ctx = browser.new_context(**ctx_args)
    ctx.add_init_script(f"localStorage.setItem('hexnotes_token', '{TOKEN}');"
                        "localStorage.removeItem('hexnotes_editor');")
    pg = ctx.new_page()
    pg.goto(f"{url}/#{name}")
    _wait(pg, f"typeof LIVE !== 'undefined' && activeNoteId === '{name}' && liveShown")
    pg.evaluate("document.activeElement.blur()")
    pg.evaluate("window.__opened = []; window.open = (u) => { window.__opened.push(u); return null; }; 0")
    return ctx, pg


def test_tap_on_port_url_opens_whole_url(server, webkit):
    browser, device = webkit
    ctx, pg = _note_page(server, browser, "p", "go http://192.0.2.10:11067/x now\n", **device)
    pg.locator(".cm-lp-link").tap()
    assert pg.evaluate("window.__opened") == ["http://192.0.2.10:11067/x"]
    ctx.close()


def test_table_fits_the_phone_and_tap_edits_the_cell(server, webkit):
    browser, device = webkit
    wide = "| a | b | c |\n|---|---|---|\n| " + " | ".join(["x" * 30] * 3) + " |\n"
    ctx, pg = _note_page(server, browser, "t", "# T\n\n" + wide + "\nend\n", **device)
    assert pg.locator("table.cm-lp-table").count() == 1
    # a wide table scrolls inside its own box instead of widening the page
    assert pg.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
    pg.locator(".cm-lp-table th", has_text="b").tap()
    assert pg.locator("table.cm-lp-table").count() == 0
    assert pg.evaluate("liveView.state.sliceDoc(liveView.state.selection.main.head, liveView.state.selection.main.head + 1)") == "b"
    ctx.close()
