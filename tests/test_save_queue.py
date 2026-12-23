"""Text typed while a save is still in flight reaches the server.

Run in a real browser, like test_drafts.py. PATCH responses are held back in
the page so that a save stays in flight long enough to type or switch notes.
"""
import pytest

pytest.importorskip("playwright.sync_api")

import backend.main as bm  # noqa: E402
from tests.test_drafts import _contents, _open, _wait, notes  # noqa: E402,F401
from tests.test_format_shortcuts import browser, server  # noqa: E402,F401


def _slow_patch(pg):
    pg.evaluate("""() => {
      const real = window.fetch;
      window.fetch = async (url, opts) => {
        const res = await real(url, opts);
        if (opts && opts.method === 'PATCH') await new Promise(done => setTimeout(done, 1500));
        return res;
      };
    }""")


def _type(pg, text):
    pg.locator(".cm-content").click()
    pg.keyboard.press("Control+End")
    pg.keyboard.type(text)


def _idle(pg):
    _wait(pg, "!isSaving && pendingContent === null"
              " && localStorage.getItem('hexnotes_drafts') === null", timeout=10)


@pytest.fixture
def two_notes(notes):
    (notes / "other.md").write_text("tea\n")
    bm.build_index()
    return notes


def test_text_typed_during_a_save_is_sent_afterwards(server, browser, two_notes):
    ctx, pg, errors = _open(server, browser, "shop")
    _slow_patch(pg)
    _type(pg, "one")
    _wait(pg, "isSaving")
    pg.keyboard.type(" two")
    _idle(pg)
    assert _contents()["shop"] == "milk\none two"
    ctx.close()
    assert not errors


def test_note_switch_during_a_save_keeps_both_texts(server, browser, two_notes):
    ctx, pg, errors = _open(server, browser, "shop")
    _slow_patch(pg)
    _type(pg, "one")
    _wait(pg, "isSaving")
    pg.keyboard.type(" two")
    pg.evaluate("openNote('other')")
    _type(pg, "cups")
    pg.evaluate("openNote('shop')")
    _idle(pg)
    assert _contents()["other"] == "tea\ncups"
    assert _contents()["shop"] == "milk\none two"
    assert len(_contents()) == 3  # home, shop, other: no stray copies
    ctx.close()
    assert not errors


def test_reopening_a_note_mid_save_shows_the_stored_text(server, browser, two_notes):
    ctx, pg, errors = _open(server, browser, "shop")
    _slow_patch(pg)
    _type(pg, "one")
    _wait(pg, "isSaving")
    pg.evaluate("openNote('other'); openNote('shop')")
    _wait(pg, "!isSaving && $editor.value === 'milk\\none'")
    _type(pg, " two")
    _idle(pg)
    assert _contents()["shop"] == "milk\none two"
    assert pg.evaluate("$conflictBar.style.display") != "flex"
    ctx.close()
    assert not errors


def test_new_note_left_during_its_first_save_keeps_the_rest(server, browser, two_notes):
    ctx, pg, errors = _open(server, browser, "home")
    pg.evaluate("""() => {
      const real = window.fetch;
      window.fetch = async (url, opts) => {
        const res = await real(url, opts);
        if (opts && opts.method === 'POST') await new Promise(done => setTimeout(done, 1500));
        return res;
      };
      createNewNote();
    }""")
    pg.keyboard.press("Enter")
    pg.keyboard.type("first")
    _wait(pg, "isSaving")
    pg.keyboard.type(" second")
    pg.evaluate("openNote('other')")
    _idle(pg)
    bodies = list(_contents().values())
    assert bodies.count("first second") == 1 and "first" not in bodies
    ctx.close()
    assert not errors
