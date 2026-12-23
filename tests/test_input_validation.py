"""Bad input gets a 422, not a server error."""
import pytest


@pytest.mark.parametrize("body", [
    {"filename": "x" * 300},
    {"filename": "å" * 120},
    {"filename": "a\u0000b"},
    {"ttl_hours": -5},
    {"ttl_hours": 10**12},
])
def test_create_refuses(client, auth, body):
    assert client.post("/api/notes", headers=auth, json=body).status_code == 422


def test_rename_refuses_a_name_too_long_to_trash(client, auth):
    client.post("/api/notes", headers=auth, json={"filename": "a"})
    res = client.post("/api/notes/a/rename", headers=auth, json={"new_filename": "x" * 240})
    assert res.status_code == 422


def test_the_longest_name_can_still_be_deleted(client, auth):
    name = "x" * 197
    assert client.post("/api/notes", headers=auth, json={"filename": name}).status_code == 200
    assert client.delete(f"/api/notes/{name}", headers=auth).status_code == 200
