# Using the library from other programs

Local RAG Engine includes a server for the [Model Context Protocol](https://modelcontextprotocol.io). An assistant that
supports it, for example Claude Desktop, Claude Code or an editor, can then search your documents.

The server is a small program that passes requests on to the running application. It has no index of its own, so
its answers are always up to date. It contacts only this computer, and its tools only read.

**What the assistant does with the passages is up to the assistant.** If it runs in the cloud, the passages it asks for
leave your computer. Use a local model if that is not acceptable.

## Setup

Start the application with `make start`. Then add the server to the configuration of your assistant, with the full
path to this project:

```json
{
  "mcpServers": {
    "local-rag-engine": {
      "command": "/path/to/local-rag-engine/backend/.venv/bin/python",
      "args": ["-m", "app.mcp"]
    }
  }
}
```

If the backend does not use port 8000, add `"env": {"RAG_URL": "http://127.0.0.1:8200"}` with your port.

## Tools

| Tool | What it returns |
|---|---|
| `search` | Passages with file, page and section, found with the strategy from Settings |
| `ask` | An answer written by the language model from Settings, with checked citations |
| `list_documents` | Names, titles, page counts and ids |
| `read_document` | The text of a document, or of one page of a PDF |

It was tested with version 2.4 of the official Python client. Other clients should work but were not tried.
