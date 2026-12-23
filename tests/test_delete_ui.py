"""A delete the server refuses leaves the note, its draft and a message."""
import pytest

pytest.importorskip("playwright.sync_api")

from tests.test_drafts import _open, _wait, notes  # noqa: E402,F401
from tests.test_format_shortcuts import browser, server  # noqa: E402,F401


def test_failed_delete_keeps_the_note_and_its_draft(server, browser, notes):
    ctx, pg, errors = _open(server, browser, "shop")
    pg.evaluate("""() => {
      const real = window.fetch;
      window.fetch = (url, opts) => opts && opts.method === 'DELETE'
        ? Promise.resolve(new Response('', { status: 500 })) : real(url, opts);
      localStorage.setItem('hexnotes_drafts', JSON.stringify({ shop: { content: 'unsent', t: 1 } }));
      confirmDelete();
      $btnConfirmYes.click();
    }""")
    _wait(pg, "pendingDeleteId === null")
    assert pg.evaluate("notes.some(n => n.id === 'shop') && activeNoteId === 'shop'")
    assert "unsent" in pg.evaluate("localStorage.getItem('hexnotes_drafts')")
    assert "Could not delete" in pg.evaluate("$errorBar.textContent")
    ctx.close()
    assert not errors
