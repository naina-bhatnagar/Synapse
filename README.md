# Synapse

Synapse is a small personal memory server, exposed through MCP, that works independently of any one LLM. It stores memories in SQLite so that different chats and MCP clients can save and find the same information.

> **Tip:** Always include the word **Synapse** in your prompt when interacting with it through a chatbot.

## Tested clients

An earlier version worked with the Claude, Gemini and ChatGPT web chatbots.

## Design principles

- **Explicit invocation:** the assistant should use Synapse only when you name it and ask.
- **LLM-independent:** your data lives in your own database, not inside a chat provider.
- **Safer changes:** deleting archives a record, and appending keeps earlier text.
- **Portable:** SQLite for now; the storage layer could later move to PostgreSQL.
- **Traceable:** records have IDs, kinds, tags, timestamps and an optional source.

Search is lexical (SQLite FTS5), not semantic. Synapse does not import chat histories or generate embeddings.

## Setup

* Requires Python 3.10+.

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements.txt
```

Copy `.env.example` to `.env` and set your values.


## Run locally (stdio)

> To run locally: In `.env` set `MCP_TRANSPORT=stdio`

```bash
python server.py
```

### Claude Desktop example

> Use absolute paths in the MCP configuration, then restart Claude Desktop.

```json
{
  "mcpServers": {
    "synapse": {
      "command": "C:\\path\\to\\project\\.venv\\Scripts\\python.exe",
      "args": ["C:\\path\\to\\project\\server.py"],
      "env": { "MCP_TRANSPORT": "stdio" }
    }
  }
}
```

## Run Remotely

Generate a long random token for authentication:

```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

Set these in `.env`:

```dotenv
MCP_TRANSPORT=streamable-http
SYNAPSE_API_TOKEN=<your-token>
SYNAPSE_ALLOWED_HOST=your-domain.ngrok-free.dev
```

Start the server, then open a tunnel in a second terminal:

```bash
python server.py
```

```bash
ngrok config add-authtoken <YOUR_NGROK_AUTHTOKEN>
ngrok http 127.0.0.1:8000 --host-header="localhost:8000"
```

In your web chatbot, add this connector URL:

```
https://<your-ngrok-domain>/mcp/<your-token>
```

Anyone with this URL can read, change and delete your memories. So keep it safe.
Change the token if the existing one ever gets exposed online.

## Configuration

| Variable | Purpose | Default |
|---|---|---|
| `PMS_DB_PATH` | Database location (an absolute path is safest) | `data/memory.db` beside `server.py` |
| `MCP_TRANSPORT` | `stdio` or `streamable-http` | `stdio` |
| `SYNAPSE_API_TOKEN` | Secret in the URL, required for HTTP | none |
| `SYNAPSE_ALLOWED_HOST` | Extra allowed `Host` header | none |

Assistant rules are read from `AGENT_INSTRUCTIONS.md`. If the file is missing or unreadable, short built-in rules are used.

## Tools

| Tool | Purpose |
|---|---|
| `save_memory` | Create a record: idea, fact, conversation, project or preference |
| `search_memory` | Search active and archived records, listed separately |
| `append_memory` | Add a dated version note without changing earlier text |
| `update_memory` | Overwrite fields of an active record |
| `delete_memory` | Archive a record (reversible) |
| `restore_memory` | Reactivate an archived record |
| `purge_memory` | Permanently delete an archived record |
| `search_archived_memories` | Search archived records only |
| `list_recent_memories` | Browse recent records, active and archived |
| `get_user_profile` | Read profile fields |
| `update_user_profile` | Save or change a profile field |

## Tests

```bash
pip install -r requirements-dev.txt
pytest
ruff check .
```

GitHub Actions runs both checks on pushes to `main` and on pull requests.

## Known limits

- The rules about when to call tools, and when to ask first, guide the model. They are not a security boundary.
- Keyword search misses synonyms and can return loosely related records.
- Single user only.
- Profile fields can be changed but not deleted.
- Data is stored unencrypted.

## Later

1. Semantic search with embeddings (planned for v2).
2. OAuth 2.1 and multi-user support.
3. Export, import and backup.
4. Links between related records.

## Developer notes

1. The secret-path URL is a lightweight workaround for clients without static Bearer token support. Use OAuth 2.1 or Bearer authentication for multi-user or production deployments.
2. Versions are kept as notes inside one record, not as linked rows, to keep the first version simple.