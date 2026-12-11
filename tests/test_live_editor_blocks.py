"""Live editor: tables, images, URLs with a port, escapes and setext headings.

Run in a real browser like test_live_editor.py. Each test opens a note with
the caret outside the construct (the editor starts unfocused) and checks what
is rendered, then moves the caret in and checks the source comes back.
"""
import time

import pytest

import backend.main as bm

sync_api = pytest.importorskip("playwright.sync_api")

from tests.test_format_shortcuts import TOKEN, browser, server  # noqa: E402,F401

PNG = ("data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==")

TABLE = """# Cameras

| Name | Port | Note |
|:-----|:----:|-----:|
| front | 8080 | **main** door |
| back | 8081 | see [docs](https://example.com/d) |

after the table
"""


def _wait(pg, expr, timeout=5):
    end = time.time() + timeout
    while time.time() < end:
        if pg.evaluate(expr):
            return
        time.sleep(0.05)
    raise AssertionError("timed out waiting for: " + expr)


def _open(server, browser, name, text, **ctx_args):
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


def _visible_text(pg):
    return pg.evaluate("liveView.contentDOM.innerText")


# --- tables -----------------------------------------------------------------

def test_table_is_rendered_as_a_table(server, browser):
    ctx, pg = _open(server, browser, "tbl", TABLE)
    assert pg.locator("table.cm-lp-table").count() == 1
    heads = pg.locator("table.cm-lp-table th").all_inner_texts()
    assert heads == ["Name", "Port", "Note"]
    rows = pg.evaluate("[...document.querySelectorAll('.cm-lp-table tbody tr')].map(r => [...r.cells].map(c => c.innerText))")
    assert rows == [["front", "8080", "main door"], ["back", "8081", "see docs"]]
    assert "|" not in _visible_text(pg)                          # no raw pipes left
    assert pg.locator(".cm-lp-table strong", has_text="main").count() == 1   # inline markdown in cells
    a = pg.locator(".cm-lp-table a")
    assert a.get_attribute("href") == "https://example.com/d"
    assert a.get_attribute("target") == "_blank" and "noopener" in a.get_attribute("rel")
    aligns = pg.evaluate("[...document.querySelectorAll('.cm-lp-table th')].map(c => c.style.textAlign)")
    assert aligns == ["left", "center", "right"]
    assert "after the table" in _visible_text(pg)
    ctx.close()


def test_table_cell_cannot_inject_html(server, browser):
    ctx, pg = _open(server, browser, "evil", "| a |\n|---|\n| <img src=x onerror=alert(1)><script>1</script>ok |\n")
    assert pg.locator(".cm-lp-table img, .cm-lp-table script").count() == 0
    assert pg.locator(".cm-lp-table td").inner_text() == "ok"
    ctx.close()


def test_table_source_returns_when_caret_enters(server, browser):
    ctx, pg = _open(server, browser, "tbl", TABLE)
    # click the second cell of the first body row: the caret goes there
    pg.locator(".cm-lp-table td", has_text="8080").click()
    assert pg.locator("table.cm-lp-table").count() == 0
    assert "| front | 8080 |" in _visible_text(pg)
    caret = pg.evaluate("liveView.state.sliceDoc(liveView.state.selection.main.head, liveView.state.selection.main.head + 4)")
    assert caret == "8080"                                       # landed in the clicked cell
    # leaving the table renders it again
    pg.evaluate("liveView.dispatch({ selection: { anchor: liveView.state.doc.length } })")
    assert pg.locator("table.cm-lp-table").count() == 1
    ctx.close()


def test_table_edit_updates_the_widget_and_the_file(server, browser):
    ctx, pg = _open(server, browser, "tbl", TABLE)
    pg.locator(".cm-lp-table td", has_text="front").click()
    pg.keyboard.type("X")
    _wait(pg, "pendingContent === null && !isSaving")
    pg.evaluate("liveView.dispatch({ selection: { anchor: liveView.state.doc.length } })")
    assert pg.locator(".cm-lp-table td", has_text="Xfront").count() == 1
    assert "| Xfront |" in pg.evaluate("$editor.value")
    ctx.close()


def test_table_link_opens_and_does_not_edit(server, browser):
    ctx, pg = _open(server, browser, "tbl", TABLE)
    # a real click on the anchor would open a tab; only check it did not move the caret in
    pg.evaluate("document.querySelector('.cm-lp-table a').addEventListener('click', e => e.preventDefault())")
    pg.locator(".cm-lp-table a").click()
    assert pg.locator("table.cm-lp-table").count() == 1
    ctx.close()


def test_non_table_pipes_are_left_alone(server, browser):
    ctx, pg = _open(server, browser, "pipes", "just a | b | c line\n\n```\n| a |\n|---|\n| 1 |\n```\n")
    assert pg.locator("table.cm-lp-table").count() == 0
    assert "| a |" in _visible_text(pg)                          # a table inside code stays code
    ctx.close()


# --- images -----------------------------------------------------------------

def test_data_image_is_rendered(server, browser):
    ctx, pg = _open(server, browser, "img", f"# Pic\n\nBefore ![tiny dot]({PNG}) after\n")
    img = pg.locator("img.cm-lp-img")
    assert img.count() == 1
    assert img.get_attribute("alt") == "tiny dot"
    assert "![" not in _visible_text(pg)
    ctx.close()


def test_image_source_returns_when_caret_touches(server, browser):
    ctx, pg = _open(server, browser, "img", f"![tiny dot]({PNG})\n")
    pg.evaluate("liveView.focus(); liveView.dispatch({ selection: { anchor: 3 } })")
    assert pg.locator("img.cm-lp-img").count() == 0
    assert "![tiny dot](" in _visible_text(pg)
    ctx.close()


def test_external_image_is_a_placeholder_not_a_request(server, browser):
    # img-src is 'self' data: on purpose, so a remote image must not be requested at all
    url, notes = server
    (notes / "ext.md").write_text("![front door](https://images.example.org/door.png)\n")
    bm.build_index()
    ctx = browser.new_context()
    requested = []
    ctx.on("request", lambda r: requested.append(r.url))
    ctx.add_init_script(f"localStorage.setItem('hexnotes_token', '{TOKEN}');"
                        "localStorage.removeItem('hexnotes_editor');")
    pg = ctx.new_page()
    pg.goto(f"{url}/#ext")
    _wait(pg, "typeof LIVE !== 'undefined' && activeNoteId === 'ext' && liveShown")
    pg.evaluate("document.activeElement.blur()")
    pg.evaluate("window.__opened = []; window.open = (u) => { window.__opened.push(u); return null; }; 0")
    time.sleep(0.3)
    assert not [u for u in requested if "images.example.org" in u]
    assert pg.locator(".cm-content img.cm-lp-img").count() == 0
    ph = pg.locator(".cm-lp-img-ext")
    assert ph.inner_text().endswith("front door")
    ph.click()
    assert pg.evaluate("window.__opened") == ["https://images.example.org/door.png"]   # opens like a link
    ctx.close()


def test_image_javascript_url_is_never_an_image_or_link(server, browser):
    ctx, pg = _open(server, browser, "js", "![x](javascript:alert(1))\n")
    assert pg.locator(".cm-content img.cm-lp-img").count() == 0
    ph = pg.locator(".cm-lp-img-ext")
    assert ph.get_attribute("data-href") is None
    ctx.close()


# --- URLs with a port -------------------------------------------------------

PORTS = """# Ports

Open http://192.0.2.10:11067 now, or http://192.0.2.10:8080/a/b?x=1&y=2.
Also www.example.net:9000/p, (see https://example.org:8443/x) and http://example.org:80.
No port here: http://example.org/plain and http://host.example: not a port.
"""


def test_bare_urls_keep_their_port_and_path(server, browser):
    ctx, pg = _open(server, browser, "ports", PORTS)
    hrefs = pg.evaluate("[...document.querySelectorAll('.cm-lp-link')].map(e => [e.textContent, e.dataset.href])")
    assert hrefs == [
        ["http://192.0.2.10:11067", "http://192.0.2.10:11067"],
        ["http://192.0.2.10:8080/a/b?x=1&y=2", "http://192.0.2.10:8080/a/b?x=1&y=2"],   # final "." stays out
        ["www.example.net:9000/p", "https://www.example.net:9000/p"],
        ["https://example.org:8443/x", "https://example.org:8443/x"],                    # ")" stays out
        ["http://example.org:80", "http://example.org:80"],
        ["http://example.org/plain", "http://example.org/plain"],
        ["http://host.example", "http://host.example"],                                  # ":" without digits
    ]
    ctx.close()


def test_click_on_port_url_opens_the_whole_url(server, browser):
    ctx, pg = _open(server, browser, "ports", PORTS)
    pg.locator(".cm-lp-link").first.click()
    assert pg.evaluate("window.__opened") == ["http://192.0.2.10:11067"]
    ctx.close()


# --- escapes and setext headings -------------------------------------------

def test_backslash_escapes_hide_the_backslash(server, browser):
    ctx, pg = _open(server, browser, "esc", "# T\n\nliteral \\*stars\\* and \\# hash\n")
    text = _visible_text(pg)
    assert "literal *stars* and # hash" in text
    # caret on the escape shows the source again
    pg.evaluate("liveView.focus(); liveView.dispatch({ selection: { anchor: liveView.state.doc.line(3).from + 9 } })")
    assert "\\*stars" in _visible_text(pg)
    ctx.close()


def test_escaped_chars_in_code_keep_their_backslash(server, browser):
    ctx, pg = _open(server, browser, "esc", "`a \\* b`\n")
    assert "a \\* b" in _visible_text(pg)
    ctx.close()


def test_setext_heading_underline_is_hidden_until_the_caret_comes(server, browser):
    ctx, pg = _open(server, browser, "set", "Big title\n=========\n\nbody\n")
    assert "Big title" in _visible_text(pg) and "=====" not in _visible_text(pg)
    assert pg.locator(".cm-lp-setext-mark").count() == 1
    h = pg.evaluate("document.querySelector('.cm-lp-setext-mark').getBoundingClientRect().height")
    assert h <= 6                                               # collapsed, not an empty text line
    pg.evaluate("liveView.focus(); liveView.dispatch({ selection: { anchor: 3 } })")
    assert pg.locator(".cm-lp-setext-mark").count() == 0
    assert "=========" in _visible_text(pg)
    ctx.close()


def test_inline_html_is_shown_as_text_never_rendered(server, browser):
    ctx, pg = _open(server, browser, "html", "x <b>bold?</b> <img src=x onerror=alert(1)> y\n")
    assert pg.locator(".cm-content b, .cm-content img.cm-lp-img").count() == 0
    assert "<b>bold?</b>" in _visible_text(pg)
    ctx.close()


def test_login_works_when_the_codemirror_bundle_is_stale(server, browser):
    url, _ = server
    ctx = browser.new_context()
    ctx.route("**/vendor/codemirror-*.js",
              lambda route: route.fulfill(status=200, content_type="text/javascript",
                                          body="var CM = { EditorView: function () {} };"))
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(url + "/")
    pg.wait_for_selector("#auth-token")
    pg.fill("#auth-token", TOKEN)
    pg.click("#auth-submit")
    _wait(pg, "getComputedStyle(document.getElementById('auth-screen')).display === 'none'")
    assert pg.evaluate("LIVE === false")
    assert not errors, errors
    ctx.close()
