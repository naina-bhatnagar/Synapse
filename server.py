import hmac
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional
from dotenv import load_dotenv

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings

load_dotenv()

APP_NAME = "Synapse"
DB_PATH = Path(os.environ.get("PMS_DB_PATH", Path(__file__).with_name("data") / "memory.db"))
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

ALLOWED_HOST = os.environ.get("SYNAPSE_ALLOWED_HOST", "")
API_TOKEN = os.environ.get("SYNAPSE_API_TOKEN", "")

allowed_hosts = ["localhost:*", "127.0.0.1:*"]
if ALLOWED_HOST:
    allowed_hosts.append(ALLOWED_HOST)

INSTRUCTIONS_PATH = Path(__file__).resolve().parent / "AGENT_INSTRUCTIONS.md"
AGENT_INSTRUCTIONS = INSTRUCTIONS_PATH.read_text(encoding="utf-8")

mcp = FastMCP(
    APP_NAME,
    instructions=AGENT_INSTRUCTIONS,
    transport_security=TransportSecuritySettings(
        enable_dns_rebinding_protection=True,
        allowed_hosts = allowed_hosts
    ),
)

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db() -> None:
    with connect() as conn:
        conn.executescript("""
        CREATE TABLE IF NOT EXISTS memories (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK(kind IN ('idea','fact','conversation','project','preference')),
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            tags TEXT NOT NULL DEFAULT '[]',
            status TEXT NOT NULL DEFAULT 'active',
            source TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS profile (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            title, content, tags, content='memories', content_rowid='id'
        );
        CREATE TRIGGER IF NOT EXISTS memories_ai AFTER INSERT ON memories BEGIN
            INSERT INTO memories_fts(rowid, title, content, tags)
            VALUES (new.id, new.title, new.content, new.tags);
        END;
        CREATE TRIGGER IF NOT EXISTS memories_ad AFTER DELETE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
            VALUES ('delete', old.id, old.title, old.content, old.tags);
        END;
        CREATE TRIGGER IF NOT EXISTS memories_au AFTER UPDATE ON memories BEGIN
            INSERT INTO memories_fts(memories_fts, rowid, title, content, tags)
            VALUES ('delete', old.id, old.title, old.content, old.tags);
            INSERT INTO memories_fts(rowid, title, content, tags)
            VALUES (new.id, new.title, new.content, new.tags);
        END;
        """)

def clean_tags(tags: Optional[list[str]]) -> list[str]:
    if not tags:
        return []
    return list(dict.fromkeys(t.strip().lower() for t in tags if t and t.strip()))[:20]

def row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    item = dict(row)
    try:
        item["tags"] = json.loads(item.get("tags") or "[]")
    except json.JSONDecodeError:
        item["tags"] = []
    return item

@mcp.tool()
def save_memory(
    title: str,
    content: str,
    kind: str = "fact",
    tags: Optional[list[str]] = None,
    status: str = "active",
    source: Optional[str] = None,
) -> dict[str, Any]:
    """Save a memory only when the user explicitly asks to save something.

    Saving workflow:
    - Save only what the user asked to save. Keep it concise and never invent facts.
    - First call `search_memory`, using a few different keywords.
    - One clear match: call `update_memory`, keeping existing details unless the user asks to replace them.
    - Several or unclear matches: ask which record to use.
    - No match: call `save_memory`.

    kind must be one of: idea, fact, conversation, project, preference.
    """
    if kind not in {"idea", "fact", "conversation", "project", "preference"}:
        return {"ok": False, "error": "Invalid kind."}
    if not title.strip() or not content.strip():
        return {"ok": False, "error": "title and content are required."}
    timestamp = now_iso()
    with connect() as conn:
        cur = conn.execute(
            """INSERT INTO memories(kind,title,content,tags,status,source,created_at,updated_at)
               VALUES(?,?,?,?,?,?,?,?)""",
            (kind, title.strip(), content.strip(), json.dumps(clean_tags(tags)),
             status.strip(), source, timestamp, timestamp),
        )
        memory_id = cur.lastrowid
    return {"ok": True, "id": memory_id, "kind": kind, "title": title.strip(),
            "created_at": timestamp, "message": "Memory saved."}

@mcp.tool()
def search_memory(
    query: str,
    kind: Optional[str] = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Search active saved personal memories. Invoke only when the user explicitly asks to consult their utility."""
    if not query.strip():
        return {"ok": False, "error": "query is required."}
    limit = max(1, min(int(limit), 20))
    params: list[Any] = []
    kind_sql = ""
    if kind:
        if kind not in {"idea", "fact", "conversation", "project", "preference"}:
            return {"ok": False, "error": "Invalid kind filter."}
        kind_sql = " AND m.kind = ?"
        params.append(kind)
    terms = [t.replace('"', '""') for t in query.split() if t.strip()]
    match_query = " OR ".join(f'"{t}"*' for t in terms)
    rows = []
    with connect() as conn:
        try:
            sql = f"""SELECT m.*, bm25(memories_fts) AS score
                      FROM memories_fts JOIN memories m ON m.id=memories_fts.rowid
                      WHERE memories_fts MATCH ? AND m.status = 'active' {kind_sql}
                      ORDER BY score LIMIT ?"""
            rows = conn.execute(sql, [match_query, *params, limit]).fetchall()
        except sqlite3.OperationalError:
            like = f"%{query.strip()}%"
            sql = f"""SELECT m.*, 0 AS score FROM memories m
                      WHERE m.status = 'active'
                      AND (m.title LIKE ? OR m.content LIKE ? OR m.tags LIKE ?)
                      {kind_sql} ORDER BY m.updated_at DESC LIMIT ?"""
            rows = conn.execute(sql, [like, like, like, *params, limit]).fetchall()
    return {
        "ok": True,
        "found": len(rows) > 0,
        "query": query,
        "count": len(rows),
        "results": [row_to_dict(r) for r in rows],
    }

@mcp.tool()
def update_memory(
    memory_id: int,
    title: Optional[str] = None,
    content: Optional[str] = None,
    tags: Optional[list[str]] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    """Update a specific saved memory. Only call when the user explicitly requests an update."""
    updates, values = [], []
    for column, value in (("title", title), ("content", content), ("status", status)):
        if value is not None:
            if column in {"title", "content"} and not value.strip():
                return {"ok": False, "error": f"{column} cannot be empty."}
            updates.append(f"{column}=?")
            values.append(value.strip())
    if tags is not None:
        updates.append("tags=?")
        values.append(json.dumps(clean_tags(tags)))
    if not updates:
        return {"ok": False, "error": "No changes supplied."}
    updates.append("updated_at=?")
    values.append(now_iso())
    values.append(int(memory_id))
    with connect() as conn:
        cur = conn.execute(f"UPDATE memories SET {', '.join(updates)} WHERE id=? AND status != 'inactive'" , values)
        if cur.rowcount == 0:
            return {"ok": False, "error": "Memory not found."}
    return {"ok": True, "id": int(memory_id), "message": "Memory updated."}

@mcp.tool()
def delete_memory(memory_id: int) -> dict[str, Any]:
    """Soft-delete a memory by marking it inactive. Only call after an explicit user request."""
    with connect() as conn:
        cur = conn.execute(
            """UPDATE memories
               SET status = 'inactive', updated_at = ?
               WHERE id = ? AND status != 'inactive'""",
            (now_iso(), int(memory_id)),
        )
        if cur.rowcount == 0:
            return {"ok": False, "error": "Memory not found or already inactive."}
    return {"ok": True, "id": int(memory_id), "status": "inactive", "message": "Memory moved to archive."}

@mcp.tool()
def get_user_profile() -> dict[str, Any]:
    """Retrieve the saved profile. Only invoke when the user explicitly asks to consult their utility/profile."""
    with connect() as conn:
        rows = conn.execute("SELECT key,value,updated_at FROM profile ORDER BY key").fetchall()
    return {"ok": True, "profile": [dict(r) for r in rows]}

@mcp.tool()
def update_user_profile(key: str, value: str) -> dict[str, Any]:
    """Set a profile field, only when the user explicitly asks to save or update it."""
    if not key.strip() or not value.strip():
        return {"ok": False, "error": "key and value are required."}
    timestamp = now_iso()
    with connect() as conn:
        conn.execute(
            """INSERT INTO profile(key,value,updated_at) VALUES(?,?,?)
               ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at""",
            (key.strip(), value.strip(), timestamp),
        )
    return {"ok": True, "key": key.strip(), "updated_at": timestamp}

@mcp.tool()
def list_recent_memories(limit: int = 10, kind: Optional[str] = None) -> dict[str, Any]:
    """List recent active saved records. Invoke only when the user explicitly asks to browse their utility."""
    limit = max(1, min(int(limit), 50))
    with connect() as conn:
        if kind:
            rows = conn.execute(
                "SELECT * FROM memories WHERE status = 'active' AND kind = ? ORDER BY updated_at DESC LIMIT ?",
                (kind, limit),
            ).fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM memories WHERE status = 'active' ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    return {"ok": True, "count": len(rows), "results": [row_to_dict(r) for r in rows]}

@mcp.tool()
def search_archived_memories(
    query: str,
    kind: Optional[str] = None,
    limit: int = 5,
) -> dict[str, Any]:
    """Search archived (inactive) memories. Only call when the user explicitly asks to check deleted/old records."""
    if not query.strip():
        return {"ok": False, "error": "query is required."}
    limit = max(1, min(int(limit), 20))
    params: list[Any] = []
    kind_sql = ""
    if kind:
        if kind not in {"idea", "fact", "conversation", "project", "preference"}:
            return {"ok": False, "error": "Invalid kind filter."}
        kind_sql = " AND m.kind = ?"
        params.append(kind)
    terms = [t.replace('"', '""') for t in query.split() if t.strip()]
    match_query = " OR ".join(f'"{t}"*' for t in terms)
    rows = []
    with connect() as conn:
        try:
            sql = f"""SELECT m.*, bm25(memories_fts) AS score
                      FROM memories_fts JOIN memories m ON m.id=memories_fts.rowid
                      WHERE memories_fts MATCH ? AND m.status = 'inactive' {kind_sql}
                      ORDER BY score LIMIT ?"""
            rows = conn.execute(sql, [match_query, *params, limit]).fetchall()
        except sqlite3.OperationalError:
            like = f"%{query.strip()}%"
            sql = f"""SELECT m.*, 0 AS score FROM memories m
                      WHERE m.status = 'inactive'
                      AND (m.title LIKE ? OR m.content LIKE ? OR m.tags LIKE ?)
                      {kind_sql} ORDER BY m.updated_at DESC LIMIT ?"""
            rows = conn.execute(sql, [like, like, like, *params, limit]).fetchall()
    return {
        "ok": True,
        "found": len(rows) > 0,
        "query": query,
        "count": len(rows),
        "results": [row_to_dict(r) for r in rows],
    }


@mcp.tool()
def restore_memory(memory_id: int) -> dict[str, Any]:
    """Reactivate an archived (inactive) memory back to active status."""
    with connect() as conn:
        cur = conn.execute(
            """UPDATE memories
               SET status = 'active', updated_at = ?
               WHERE id = ? AND status = 'inactive'""",
            (now_iso(), int(memory_id)),
        )
        if cur.rowcount == 0:
            return {"ok": False, "error": "Archived memory not found or already active."}
    return {"ok": True, "id": int(memory_id), "status": "active", "message": "Memory restored."}


@mcp.tool()
def purge_memory(memory_id: int) -> dict[str, Any]:
    """Permanently delete a memory from the database (irreversible). Only call on explicit permanent deletion request."""
    with connect() as conn:
        cur = conn.execute("DELETE FROM memories WHERE id = ?", (int(memory_id),))
        if cur.rowcount == 0:
            return {"ok": False, "error": "Memory not found."}
    return {"ok": True, "id": int(memory_id), "message": "Memory permanently deleted."}

class SecretPathAuthMiddleware:
    def __init__(self, app, token: str):
        self.app = app
        self.prefix = f"/mcp/{token}"

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)

        path = scope.get("path", "")
        parts = path.split("/", 3)  # e.g. ["", "mcp", "<token>", "optional/rest"]

        # Must start with /mcp/<exact-token>
        if len(parts) < 3 or parts[1] != "mcp" or not hmac.compare_digest(parts[2], self.prefix.split("/")[2]):
            body = b'{"error":"Unauthorized"}'
            await send({
                "type": "http.response.start",
                "status": 401,
                "headers": [(b"content-type", b"application/json")],
            })
            await send({"type": "http.response.body", "body": body})
            return

        # Strip the token from the path so FastMCP still sees "/mcp" (or "/mcp/...")
        rest = f"/{parts[3]}" if len(parts) == 4 and parts[3] else ""
        new_scope = dict(scope)
        new_scope["path"] = f"/mcp{rest}"
        new_scope["raw_path"] = new_scope["path"].encode("utf-8")

        await self.app(new_scope, receive, send)


if __name__ == "__main__":
    init_db()
    transport = os.environ.get("MCP_TRANSPORT", "stdio")
    if transport == "streamable-http":
        if not API_TOKEN:
            raise RuntimeError("Set SYNAPSE_API_TOKEN before running streamable-http.")
        import uvicorn

        app = mcp.streamable_http_app()
        app = SecretPathAuthMiddleware(app, API_TOKEN)
        uvicorn.run(app, host="127.0.0.1", port=8000)
    else:
        mcp.run(transport="stdio")
