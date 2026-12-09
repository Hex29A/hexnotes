"""Live-preview editor (CodeMirror 6), run in a real browser.

The live view renders markdown in place while the saved text stays plain
markdown; the textarea is the source mode. These check that the rendering
hides the right marks, that edits made in the live view reach the textarea
model and autosave, and that the app's own handlers (format keys, list
continuation, [[ suggestions, wiki navigation) still run through it.

Needs Playwright and Chromium/Chrome, like test_format_shortcuts.py.
"""
import time

import pytest

import backend.main as bm

sync_api = pytest.importorskip("playwright.sync_api")

from tests.test_format_shortcuts import TOKEN, browser, server  # noqa: E402,F401

DEMO = """# Heading

Some **bold**, *italic*, ~~gone~~ and `code`. A [link](https://example.com), [[home]] and [[missing]].

- [ ] milk
- [x] bread
- plain item

> a quote

```
**not bold** in code
```
"""


@pytest.fixture
def page(server, browser):
    url, notes = server
    (notes / "home.md").write_text("# Home\n")
    (notes / "demo.md").write_text(DEMO)
    bm.build_index()
    ctx = browser.new_context()
    ctx.add_init_script(f"localStorage.setItem('hexnotes_token', '{TOKEN}');"
                        "localStorage.removeItem('hexnotes_editor');")
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: m.type == "error" and errors.append(m.text))
    pg.goto(url + "/#demo")
    _wait(pg, "typeof LIVE !== 'undefined' && activeNoteId === 'demo' && liveShown")
    yield pg, notes
    ctx.close()
    assert not errors, errors


def _wait(pg, expr, timeout=5):
    # wait_for_function polls with eval, which the app CSP forbids
    end = time.time() + timeout
    while time.time() < end:
        if pg.evaluate(expr):
            return
        time.sleep(0.05)
    raise AssertionError("timed out waiting for: " + expr)


def _visible_text(pg):
    return pg.evaluate("liveView.contentDOM.innerText")


def test_opens_in_live_view_with_marks_hidden(page):
    pg, _ = page
    text = _visible_text(pg)
    assert "Heading" in text and "# Heading" not in text
    assert "bold" in text and "**bold**" not in text
    assert "link" in text and "https://example.com" not in text
    assert "home" in text and "[[home]]" not in text
    assert "**not bold** in code" in text          # code is left alone
    assert pg.locator(".cm-lp-task").count() == 2
    assert pg.locator(".cm-lp-wiki-missing", has_text="missing").count() == 1


def test_checkbox_click_ticks_and_saves(page):
    pg, notes = page
    pg.locator(".cm-lp-task").first.click()
    _wait(pg, "$editor.value.includes('- [x] milk')")
    _wait(pg, "pendingContent === null && !isSaving")
    assert "- [x] milk" in (notes / "demo.md").read_text()


def test_checkbox_tap_ticks_without_focusing_editor(server, browser):
    # On a phone the tap used to focus the editable text (keyboard up)
    # instead of ticking the box.
    url, notes = server
    (notes / "demo.md").write_text(DEMO)
    bm.build_index()
    ctx = browser.new_context(has_touch=True)
    ctx.add_init_script(f"localStorage.setItem('hexnotes_token', '{TOKEN}');"
                        "localStorage.removeItem('hexnotes_editor');")
    pg = ctx.new_page()
    pg.goto(url + "/#demo")
    _wait(pg, "typeof LIVE !== 'undefined' && activeNoteId === 'demo' && liveShown")
    pg.evaluate("document.activeElement.blur()")
    pg.locator(".cm-lp-task").first.tap()
    _wait(pg, "$editor.value.includes('- [x] milk')")
    assert not pg.evaluate("liveView.hasFocus")
    _wait(pg, "pendingContent === null && !isSaving")
    assert "- [x] milk" in (notes / "demo.md").read_text()
    pg.locator(".cm-lp-task").first.tap()
    _wait(pg, "$editor.value.includes('- [ ] milk')")
    ctx.close()


def test_typing_autosaves_and_format_key_works(page):
    pg, notes = page
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+End")
    pg.keyboard.type("åäö ")
    pg.keyboard.press("Control+b")
    pg.keyboard.type("x")
    _wait(pg, "$editor.value.endsWith('åäö **x**')")
    assert not pg.evaluate("sidebarCollapsed")      # Ctrl+B is bold here
    _wait(pg, "pendingContent === null && !isSaving", timeout=4)
    assert (notes / "demo.md").read_text().endswith("åäö **x**")


def test_list_continues_and_undo_works(page):
    pg, _ = page
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+End")
    pg.keyboard.type("- a")
    pg.keyboard.press("Enter")
    pg.keyboard.type("b")
    assert pg.evaluate("$editor.value").endswith("- a\n- b")
    pg.keyboard.press("Control+z")
    assert not pg.evaluate("$editor.value").endswith("- b")


def test_source_toggle_keeps_text_in_sync(page):
    pg, _ = page
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+m")
    assert pg.evaluate("!liveShown && getComputedStyle($editor).display !== 'none'")
    pg.keyboard.press("Control+End")
    pg.keyboard.type("Z")
    pg.keyboard.press("Control+m")
    assert pg.evaluate("liveShown && liveView.state.doc.toString() === $editor.value")
    assert pg.evaluate("$editor.value").endswith("Z")


def test_wiki_suggestion_and_navigation(page):
    pg, _ = page
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+End")
    pg.keyboard.type("[[ho")
    _wait(pg, "$wlSuggest.style.display === 'block'")
    pg.keyboard.press("Enter")
    assert pg.evaluate("$editor.value").endswith("[[home]]")
    pg.keyboard.press("Control+Home")
    pg.locator(".cm-lp-wiki", has_text="home").first.click()
    _wait(pg, "activeNoteId === 'home'")


def test_undo_does_not_cross_notes(page):
    pg, _ = page
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+End")
    pg.keyboard.type("Q")
    pg.evaluate("openNote('home')")
    _wait(pg, "activeNoteId === 'home'")
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+z")
    assert pg.evaluate("$editor.value") == "# Home\n"


def test_classic_switch(server, browser):
    url, notes = server
    (notes / "demo.md").write_text(DEMO)
    bm.build_index()
    ctx = browser.new_context()
    ctx.add_init_script(f"localStorage.setItem('hexnotes_token', '{TOKEN}');")
    pg = ctx.new_page()
    pg.goto(url + "/?editor=classic#demo")
    _wait(pg, "typeof LIVE !== 'undefined' && activeNoteId === 'demo'")
    assert pg.evaluate("LIVE") is False
    assert pg.evaluate("localStorage.getItem('hexnotes_editor')") == "classic"
    assert pg.locator(".cm-editor").count() == 0
    ctx.close()


def test_new_note_takes_typing_without_a_click(page):
    # Ctrl+N / the + button focus the editor programmatically; after the
    # fresh state the caret must land in the content or keystrokes vanish.
    pg, _ = page
    pg.evaluate("createNewNote()")
    pg.keyboard.press("Enter")          # past the name field
    pg.keyboard.type("abc")
    assert pg.evaluate("$editor.value") == "abc"
    time.sleep(0.5)
    pg.keyboard.type("d")
    assert pg.evaluate("$editor.value") == "abcd"


def test_new_note_name_first_then_enter_to_write(page):
    pg, _ = page
    pg.evaluate("createNewNote()")
    assert pg.evaluate("document.activeElement === $filenameInput && $filenameInput.value === ''")
    pg.keyboard.type("groceries")
    pg.keyboard.press("Enter")
    _wait(pg, "!isNew && activeNoteId === 'groceries' && editorHasFocus()")
    pg.keyboard.type("milk")
    _wait(pg, "pendingContent === null && !isSaving")
    assert pg.evaluate("$editor.value") == "milk"


def test_new_note_empty_name_gets_a_date(page):
    pg, _ = page
    pg.evaluate("createNewNote()")
    pg.keyboard.press("Enter")
    assert pg.evaluate("editorHasFocus() && isNew")
    pg.keyboard.type("quick")
    _wait(pg, "!isNew && /^\\d{4}-\\d{2}-\\d{2}/.test(activeNoteId)")


LINKS = """# Links

Bare https://example.org/a, and www.example.net/b. Also <https://example.com/c> here.

A [named](https://example.com/named) link.

Plain end line
"""


def _open_links(pg):
    # Replace window.open so clicks can be observed without new tabs.
    pg.evaluate("window.__opened = []; window.open = (u) => { window.__opened.push(u); return null; }; 0")


def _links_page(server, browser, **ctx_args):
    url, notes = server
    (notes / "links.md").write_text(LINKS)
    bm.build_index()
    ctx = browser.new_context(**ctx_args)
    ctx.add_init_script(f"localStorage.setItem('hexnotes_token', '{TOKEN}');"
                        "localStorage.removeItem('hexnotes_editor');")
    pg = ctx.new_page()
    pg.goto(url + "/#links")
    _wait(pg, "typeof LIVE !== 'undefined' && activeNoteId === 'links' && liveShown")
    pg.evaluate("document.activeElement.blur()")
    _open_links(pg)
    return ctx, pg


def test_bare_urls_are_decorated(server, browser):
    ctx, pg = _links_page(server, browser)
    hrefs = pg.evaluate("[...document.querySelectorAll('.cm-lp-link')].map(e => [e.textContent, e.dataset.href])")
    assert hrefs == [
        ["https://example.org/a", "https://example.org/a"],   # trailing comma stays out
        ["www.example.net/b", "https://www.example.net/b"],   # www. gets a scheme
        ["https://example.com/c", "https://example.com/c"],
        ["named", "https://example.com/named"],
    ]
    assert "<https://example.com/c>" not in _visible_text(pg)   # angle brackets hidden off the line
    ctx.close()


@pytest.mark.parametrize("idx,want", [
    (0, "https://example.org/a"),
    (1, "https://www.example.net/b"),
    (2, "https://example.com/c"),
    (3, "https://example.com/named"),
])
def test_click_opens_link_when_caret_elsewhere(server, browser, idx, want):
    ctx, pg = _links_page(server, browser)
    pg.locator(".cm-lp-link").nth(idx).click()
    assert pg.evaluate("window.__opened") == [want]
    ctx.close()


@pytest.mark.parametrize("idx", [0, 3])
def test_click_on_active_line_edits_instead(server, browser, idx):
    ctx, pg = _links_page(server, browser)
    # put the caret on the link's own line (end of the document line)
    line = 3 if idx == 0 else 5
    pg.evaluate(f"liveView.focus(); liveView.dispatch({{ selection: {{ anchor: liveView.state.doc.line({line}).to }} }})")
    pg.locator(".cm-lp-link").nth(idx).click()
    assert pg.evaluate("window.__opened") == []
    # and a click on a link from another line opens it again
    pg.evaluate("liveView.dispatch({ selection: { anchor: liveView.state.doc.line(7).to } })")
    pg.locator(".cm-lp-link").nth(idx).click()
    assert len(pg.evaluate("window.__opened")) == 1
    ctx.close()

