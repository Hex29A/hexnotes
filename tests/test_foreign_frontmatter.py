"""Files written by other tools keep what HexNotes does not understand."""
import pytest

import backend.main as bm


def _make(notes, name, raw):
    (notes / f"{name}.md").write_text(raw, encoding="utf-8")
    bm.build_index()


@pytest.mark.parametrize("action", ["pin", "patch"])
def test_unknown_fields_survive_a_write(client, auth, tmp_notes, action):
    _make(tmp_notes, "a", "---\ntitle: Keep me\naliases: [x, y]\n---\nbody\n")
    if action == "pin":
        client.post("/api/notes/a/pin", headers=auth)
    else:
        client.patch("/api/notes/a", headers=auth, json={"content": "new body"})
    meta, _ = bm.parse_frontmatter((tmp_notes / "a.md").read_text())
    assert meta["title"] == "Keep me"
    assert meta["aliases"] == ["x", "y"]


@pytest.mark.parametrize("block", ["just a heading", "- one\n- two", "key: [unclosed\ntext", "when: 2026-13-45"])
def test_a_block_that_is_not_a_mapping_is_text(client, auth, tmp_notes, block):
    raw = f"---\n{block}\n---\nrest\n"
    _make(tmp_notes, "a", raw)
    assert client.get("/api/notes/a", headers=auth).json()["content"] == raw
    client.post("/api/notes/a/pin", headers=auth)
    assert (tmp_notes / "a.md").read_text().endswith(raw)
