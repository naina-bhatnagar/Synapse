import pytest


def save(db, title="Python tip", content="Use pytest fixtures", **kw):
    return db.save_memory(title, content, **kw)["id"]


def test_save_and_search(db):
    save(db, tags=[" Testing ", "testing", ""])
    result = db.search_memory("fixt")  # prefix match
    assert result["count"] == 1
    assert result["results"][0]["tags"] == ["testing"]


@pytest.mark.parametrize("kwargs", [
    {"title": " ", "content": "x"},
    {"title": "x", "content": " "},
    {"title": "x", "content": "y", "kind": "bad"},
    {"title": "x", "content": "y", "status": "done"},
])
def test_save_rejects_bad_input(db, kwargs):
    assert db.save_memory(**kwargs)["ok"] is False


@pytest.mark.parametrize("query", ['"', "a AND (", "NEAR(", "*", "'; DROP TABLE memories;--"])
def test_hostile_queries_do_not_crash(db, query):
    save(db)
    assert db.search_memory(query)["ok"]
    assert db.list_recent_memories()["count"] == 1


def test_update_keeps_search_index_in_sync(db):
    mid = save(db, content="alpha")
    assert db.update_memory(mid, content="bravo")["ok"]
    assert db.search_memory("alpha")["count"] == 0
    assert db.search_memory("bravo")["count"] == 1


def test_update_validation(db):
    mid = save(db)
    assert not db.update_memory(mid)["ok"]
    assert not db.update_memory(mid, title=" ")["ok"]
    assert not db.update_memory(mid, status="archived")["ok"]
    assert not db.update_memory(999, title="x")["ok"]


def test_archive_restore_purge(db):
    mid = save(db)
    assert not db.purge_memory(mid)["ok"]  # must archive first
    assert db.delete_memory(mid)["ok"]
    assert not db.delete_memory(mid)["ok"]
    assert db.search_memory("pytest")["count"] == 0
    assert db.search_archived_memories("pytest")["count"] == 1
    assert db.restore_memory(mid)["ok"]
    assert not db.restore_memory(mid)["ok"]
    db.delete_memory(mid)
    assert db.purge_memory(mid)["ok"]
    assert db.search_archived_memories("pytest")["count"] == 0


def test_kind_filter_and_limits(db):
    save(db, kind="idea")
    save(db, kind="fact")
    assert db.search_memory("pytest", kind="idea")["count"] == 1
    assert db.search_memory("pytest", limit=0)["count"] == 1
    assert db.list_recent_memories(kind="fact")["count"] == 1
    assert not db.list_recent_memories(kind="bad")["ok"]
    assert not db.search_memory(" ")["ok"]


def test_profile_upsert(db):
    db.update_user_profile("name", "A")
    db.update_user_profile("name", "B")
    profile = db.get_user_profile()["profile"]
    assert [(p["key"], p["value"]) for p in profile] == [("name", "B")]
    assert not db.update_user_profile("", "x")["ok"]


def test_search_and_recent_include_legacy(db):
    old = save(db, title="Old idea")
    db.delete_memory(old)
    save(db, title="New idea")
    result = db.search_memory("idea")
    assert [r["title"] for r in result["results"]] == ["New idea"]
    assert [r["title"] for r in result["legacy_results"]] == ["Old idea"]
    recent = db.list_recent_memories()["results"]
    assert {r["title"]: r["legacy"] for r in recent} == {"Old idea": True, "New idea": False}


def content_of(db, query):
    return db.search_memory(query)["results"][0]["content"]


def test_append_keeps_old_text_and_numbers_versions(db):
    mid = save(db, content="keyword search only")
    assert db.append_memory(mid, "added tags")["version"] == 2
    assert db.append_memory(mid, "v9: added ranking")["version"] == 3
    text = content_of(db, "keyword")
    assert text.startswith("keyword search only\n\nv2 (")
    assert "v9" not in text
    assert db.search_memory("ranking")["count"] == 1


@pytest.mark.parametrize("original, hint, expected", [
    ("v4: fourth try", None, 5),
    ("Version 2 - second try", 9, 3),
    ("third rewrite, unlabelled", 4, 4),
    ("uses the v8 engine", None, 2),
])
def test_append_version_number(db, original, hint, expected):
    mid = save(db, content=original)
    assert db.append_memory(mid, "next", version=hint)["version"] == expected


def test_append_to_legacy_needs_consent(db):
    mid = save(db, content="old plan")
    db.delete_memory(mid)
    refused = db.append_memory(mid, "new plan")
    assert refused["legacy"] and not refused["ok"]
    assert db.search_memory("plan")["legacy_results"][0]["content"] == "old plan"
    assert db.append_memory(mid, "new plan", reactivate=True)["reactivated"]
    assert db.search_memory("plan")["count"] == 1


def test_append_rejects_bad_input(db):
    assert not db.append_memory(999, "x")["ok"]
    assert not db.append_memory(save(db), "  ")["ok"]
