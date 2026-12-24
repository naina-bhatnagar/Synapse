# Synapse

A small, LLM-independent personal memory server exposed through MCP. It uses SQLite
for durable storage and offers explicit tools for saving, searching, updating and
deleting memories.

## Design principles

- **Explicit invocation only:** the assistant should not read or write personal data
  during ordinary conversation.
- **LLM-independent:** data lives in your database, not in ChatGPT or Claude.
- **Portable:** SQLite for the prototype; the storage layer can later move to
  PostgreSQL and add Qdrant.
- **Auditable foundation:** records have IDs, types, tags, timestamps and sources.

This prototype does not automatically import chat histories, run OCR, perform web
search, or generate embeddings. Search is lexical (SQLite FTS5), not semantic RAG.

## 1. Setup

Python 3.10+ recommended.

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

## 2. Run locally over MCP stdio

```bash
python server.py
```

The server creates `data/memory.db` automatically. Keep the process running under
your MCP client; normally the client launches it for you.

### Claude Desktop example

Use the absolute paths for your Python executable and `server.py` in Claude Desktop's
MCP configuration:

```json
{
  "mcpServers": {
    "synapse": {
      "command": "C:\\path\\to\\project\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\project\\server.py"],
      "env": {
        "PMS_DB_PATH": "C:\\path\\to\\project\\data\\memory.db"
      }
    }
  }
}
```

Restart Claude Desktop after changing its configuration. The exact config-file
location depends on operating system and Claude Desktop version.

## 3. Run as a remote MCP server (development only)

```bash
# Windows PowerShell
$env:MCP_TRANSPORT="streamable-http"
python server.py

# macOS/Linux
MCP_TRANSPORT=streamable-http python server.py
```

FastMCP's Streamable HTTP transport is intended for remote MCP clients. Before
exposing it to the internet, put it behind HTTPS and add proper authentication,
authorization, rate limits and per-user database isolation. Do not publicly expose
this prototype as-is: it has no authentication layer.

## 4. Available tools

| Tool | Purpose |
|---|---|
| `save_memory` | Save an idea, fact, conversation summary, project or preference |
| `search_memory` | Search saved records |
| `update_memory` | Edit an existing record |
| `delete_memory` | Permanently delete a record |
| `get_user_profile` | Read saved profile fields |
| `update_user_profile` | Save/update a profile field |
| `list_recent_memories` | Browse recent records |

All tools are documented as requiring explicit user intent. Tool descriptions and
server instructions reinforce this policy, but the connected model's behavior is
not a security boundary. For stronger enforcement, add a confirmation/approval
step in a trusted client or backend before writes and require authenticated access
for reads.

## 5. Example interactions

- "Save this to my utility: I'm exploring graph-based RAG."
- "Ask my utility what ideas I saved about AI memory."
- "Update my utility: my current focus is ML engineering."
- "Show the last five ideas in my utility."
- "Delete memory 12 from my utility."

Ordinary discussion about a topic should not trigger memory tools.

## 6. Suggested next steps

1. Add automated tests for CRUD and search.
2. Add authenticated multi-user support before remote deployment.
3. Add semantic retrieval with embeddings + Qdrant, retaining SQL filters.
4. Add an explicit memory-review queue for suggested summaries.
5. Add OCR/document ingestion and web research as separate services.
6. Add export/import so the user can back up their data.

## Data location

By default: `data/memory.db` beside `server.py`.
Override with `PMS_DB_PATH`.
