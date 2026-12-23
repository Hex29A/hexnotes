"""A damaged token file is left for the operator, not overwritten."""
import pytest

import backend.main as bm


def test_unreadable_token_file_is_not_overwritten(client, admin_auth):
    bm.TOKENS_FILE.write_text('{"tokens": [{"na')
    bm._load_tokens_from_file()
    try:
        res = client.post("/admin/tokens", headers=admin_auth, json={"name": "new"})
        assert res.status_code == 503
        assert bm.TOKENS_FILE.read_text() == '{"tokens": [{"na'
    finally:
        bm.TOKENS_FILE.write_text('{"tokens": []}')
        bm._load_tokens_from_file()


@pytest.mark.parametrize("name", ["a/b", "", "x" * 101])
def test_names_that_cannot_be_revoked_are_refused(client, admin_auth, name):
    assert client.post("/admin/tokens", headers=admin_auth, json={"name": name}).status_code == 422
