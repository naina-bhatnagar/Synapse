# Synapse

Synapse is an LLM-independent personal memory mini server exposed through MCP. It uses SQLite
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

### Example 1: For chatbot (web)
and setup ngrok

```bash
ngrok config add-authtoken <YOUR_AUTHTOKEN>
ngrok http 127.0.0.1:8000 --host-header="localhost:8000"  
```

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

- "Save this to Synapse: I'm exploring graph-based RAG."
- "Ask Synapse what ideas I saved about AI memory."
- "Update Synapse: my current focus is ML engineering."
- "Show the last five ideas in Synapse."
- "Delete memory 12 from Synapse."

Ordinary discussion about a topic will not trigger memory tools.

## 6. Planned next steps

1. Add automated tests for CRUD and search.
2. Add authenticated multi-user support before remote deployment.
3. Add semantic retrieval with embeddings + Qdrant, retaining SQL filters.
4. Add an explicit memory-review queue for suggested summaries.
5. Add OCR/document ingestion and web research as separate services.
6. Add export/import so the user can back up their data.

## Data location

By default: `data/memory.db` beside `server.py`.
Override with `PMS_DB_PATH`.


### notes from the developer

1. uses a secret-path capability URL as a lightweight workaround for clients without static Bearer-token support; recommends Bearer auth or OAuth 2.1 for multi-user or production deployments
2.
