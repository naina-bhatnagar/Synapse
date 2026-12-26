import pytest
from starlette.testclient import TestClient

import server


def save(db, title="Note", content="alpha", **kw):
    return db.save_memory(title, content, **kw)["id"]


def test_instructions_are_read_from_file(tmp_path):
    path = tmp_path / "rules.md"
    path.write_text("my rules", encoding="utf-8")
    assert server.load_instructions(path) == "my rules"


@pytest.mark.parametrize("data", [None, b"\xff\xfe\xff"])  # missing, not UTF-8
def test_instructions_fall_back(tmp_path, data):
    path = tmp_path / "rules.md"
    if data is not None:
        path.write_bytes(data)
    assert server.load_instructions(path) == server.FALLBACK_INSTRUCTIONS


def test_data_survives_reinitialising(db):
    save(db)
    db.init_db()
    assert db.search_memory("alpha")["count"] == 1


def test_unicode_round_trip(db):
    save(db, content="नमस्ते café 🚀")
    assert db.search_memory("café")["results"][0]["content"] == "नमस्ते café 🚀"


def test_update_tags_reindexes(db):
    mid = save(db, tags=["old"])
    db.update_memory(mid, tags=["Fresh", "fresh"])
    assert db.search_memory("old")["count"] == 0
    assert db.search_memory("fresh")["results"][0]["tags"] == ["fresh"]


def test_update_cannot_touch_legacy(db):
    mid = save(db)
    db.delete_memory(mid)
    assert not db.update_memory(mid, content="changed")["ok"]
    assert db.search_memory("alpha")["legacy_results"][0]["content"] == "alpha"


def test_limits_are_capped(db):
    for i in range(55):
        save(db, title=f"Note {i}")
    assert db.search_memory("alpha", limit=999)["count"] == 20
    assert db.list_recent_memories(limit=999)["count"] == 50
    assert db.list_recent_memories(limit=-1)["count"] == 1


def test_tags_are_capped(db):
    save(db, tags=[f"t{i}" for i in range(30)])
    assert len(db.list_recent_memories()["results"][0]["tags"]) == 20


def test_damaged_tags_do_not_break_reads(db):
    mid = save(db)
    with db.connect() as conn:
        conn.execute("UPDATE memories SET tags='not json' WHERE id=?", (mid,))
    assert db.list_recent_memories()["results"][0]["tags"] == []


def test_failed_transaction_rolls_back(db):
    mid = save(db)
    with pytest.raises(RuntimeError), db.connect() as conn:
        conn.execute("DELETE FROM memories WHERE id=?", (mid,))
        raise RuntimeError("boom")
    assert db.search_memory("alpha")["count"] == 1


def test_purged_id_is_not_reused(db):
    first = save(db)
    db.delete_memory(first)
    db.purge_memory(first)
    assert save(db) > first


def test_http_mode_needs_token(db, monkeypatch):
    monkeypatch.setenv("MCP_TRANSPORT", "streamable-http")
    monkeypatch.setattr(server, "API_TOKEN", "")
    with pytest.raises(RuntimeError):
        server.main()


def test_http_server_checks_token_and_host():
    """Runs a real initialize request through the middleware and the MCP app."""
    app = server.SecretPathAuthMiddleware(server.mcp.streamable_http_app(), "s3cret")
    body = {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "t", "version": "1"}}}
    headers = {"accept": "application/json, text/event-stream"}
    with TestClient(app, base_url="http://localhost:8000") as client:
        assert client.post("/mcp/wrong", json=body, headers=headers).status_code == 401
        assert client.post("/mcp/s3cret", json=body, headers=headers).status_code == 200
        bad_host = {**headers, "host": "evil.example"}
        assert client.post("/mcp/s3cret", json=body, headers=bad_host).status_code == 421