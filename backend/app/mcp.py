"""Lets other programs on this computer search the library through the Model Context Protocol.

The program is a thin client of the running backend. A second process with its own copy of the
indexes would answer with outdated results. It speaks JSON-RPC, one message per line, on standard
input and output. All tools only read.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from app import __version__

_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
_LOCAL = {"127.0.0.1", "localhost", "::1"}
_MOST_CHARACTERS = 60_000

Json = dict[str, Any]


def _tool(name: str, description: str, required: list[str], **properties: Json) -> Json:
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": required,
            "additionalProperties": False,
        },
        "annotations": {"readOnlyHint": True, "openWorldHint": False},
    }


TOOLS = [
    _tool(
        "search",
        "Find passages in the user's own documents. Returns the text of each passage with its "
        "file and page.",
        ["query"],
        query={"type": "string", "description": "A question or keywords, in any language"},
        limit={"type": "integer", "minimum": 1, "maximum": 20, "description": "Default 5"},
    ),
    _tool(
        "ask",
        "Let the local language model answer a question from the user's documents. Citations are "
        "checked: each one points to a passage that was found.",
        ["question"],
        question={"type": "string"},
    ),
    _tool("list_documents", "List the documents in the library with their ids.", []),
    _tool(
        "read_document",
        "Read the text of one document, or one page of a PDF.",
        ["document_id"],
        document_id={"type": "string", "description": "An id from list_documents or search"},
        page={"type": "integer", "minimum": 1, "description": "Only this page of a PDF"},
    ),
]


class _CallError(Exception):
    """A problem the caller should read."""


class McpServer:
    def __init__(self, http: httpx.Client) -> None:
        self._http = http
        self._tools: dict[str, Callable[[Json], str]] = {
            "search": self._search,
            "ask": self._ask,
            "list_documents": self._list,
            "read_document": self._read,
        }

    def handle(self, message: Any) -> Json | None:
        """The reply to one message, or None for a notification."""
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            return _error(None, -32600, "Not a request")
        if "id" not in message:
            return None
        params = message.get("params") or {}
        match message["method"]:
            case "initialize":
                wanted = params.get("protocolVersion")
                result: Json = {
                    "protocolVersion": wanted if wanted in _VERSIONS else _VERSIONS[0],
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "local-rag-engine", "version": __version__},
                }
            case "ping":
                result = {}
            case "tools/list":
                result = {"tools": TOOLS}
            case "tools/call":
                result = self._call(params)
            case other:
                return _error(message["id"], -32601, f"Unknown method: {other}")
        return {"jsonrpc": "2.0", "id": message["id"], "result": result}

    def _call(self, params: Json) -> Json:
        failed = False
        try:
            tool = self._tools.get(params.get("name", ""))
            if tool is None:
                raise _CallError(f"There is no tool named {params.get('name')!r}.")
            text = tool(params.get("arguments") or {})
        except _CallError as error:
            text, failed = str(error), True
        except httpx.ConnectError:
            failed = True
            text = "The Local RAG Engine is not running. Start it with: make start"
        except httpx.HTTPError as error:
            text, failed = f"The Local RAG Engine did not answer: {type(error).__name__}", True
        return {"content": [{"type": "text", "text": text}], "isError": failed}

    # ----------------------------------------------------------------- tools

    def _search(self, arguments: Json) -> str:
        limit = arguments.get("limit", 5)
        if not isinstance(limit, int) or not 1 <= limit <= 20:
            raise _CallError("limit must be a number from 1 to 20.")
        saved = self._request("GET", "/api/settings")["retrieval"]
        params = {key: value for key, value in saved.items() if key != "strategy"}
        params["final_top_k"] = limit
        params["rerank_candidates"] = max(limit, params["rerank_candidates"])
        body = {"query": _text(arguments, "query"), "params": params}
        hits = self._request("POST", "/api/retrieval/search", body)["hits"]
        return "\n\n".join(_passage(hit) for hit in hits) or "Nothing was found."

    def _ask(self, arguments: Json) -> str:
        answer = self._request("POST", "/api/chat", {"question": _text(arguments, "question")})
        cited = set(answer["cited_sources"])
        sources = [
            f"[{source['number']}] {_place(source['hit'])}"
            for source in answer["sources"]
            if source["number"] in cited
        ]
        return answer["answer"] + ("\n\nSources\n" + "\n".join(sources) if sources else "")

    def _list(self, _: Json) -> str:
        lines = []
        for document in self._request("GET", "/api/documents"):
            pages = f", {document['page_count']} pages" if document["page_count"] else ""
            state = "" if document["status"] == "ready" else f", {document['status']}"
            title = f" ({document['title']})" if document["title"] else ""
            lines.append(f"{document['id']}  {document['filename']}{title}{pages}{state}")
        return "\n".join(lines) or "The library is empty."

    def _read(self, arguments: Json) -> str:
        page = arguments.get("page")
        path = f"/api/documents/{quote(_text(arguments, 'document_id'), safe='')}/text"
        parts: list[str] = []
        before: tuple[Any, Any] = (None, None)
        for section in self._request("GET", path)["sections"]:
            number, heading = section["page_number"], section["section"]
            if page is not None and number != page:
                continue
            if number is not None and number != before[0]:
                parts.append(f"Page {number}")
            if heading and heading != before[1]:
                parts.append(f"# {heading}")
            before = (number, heading)
            parts.append(section["text"])
        text = "\n\n".join(parts)
        if not text:
            raise _CallError("This document has no such page.")
        if len(text) > _MOST_CHARACTERS:
            return (
                f"{text[:_MOST_CHARACTERS]}\n\nThe text goes on. Use search, or read single pages."
            )
        return text

    def _request(self, method: str, path: str, body: Json | None = None) -> Any:
        response = self._http.request(method, path, json=body)
        if response.is_success:
            return response.json()
        try:
            raise _CallError(response.json()["error"]["message"])
        except (ValueError, KeyError, TypeError):
            raise _CallError(f"The request failed with status {response.status_code}.") from None


def _text(arguments: Json, name: str) -> str:
    value = arguments.get(name)
    if not isinstance(value, str) or not value.strip():
        raise _CallError(f"{name} must be a text.")
    return value


def _place(hit: Json) -> str:
    page = f", page {hit['page_number']}" if hit["page_number"] is not None else ""
    section = f", {hit['section']}" if hit["section"] else ""
    return f"{hit['filename']}{page}{section}"


def _passage(hit: Json) -> str:
    return f"[{hit['rank']}] {_place(hit)} (document {hit['document_id']})\n{hit['text']}"


def _error(identifier: Any, code: int, message: str) -> Json:
    return {"jsonrpc": "2.0", "id": identifier, "error": {"code": code, "message": message}}


def backend_url(url: str) -> str:
    parts = urlsplit(url)
    if parts.scheme != "http" or parts.hostname not in _LOCAL:
        raise SystemExit("RAG_URL must be an http address on this computer.")
    return url


def main() -> None:
    url = os.environ.get("RAG_URL")
    if url is None:
        from app.core.config import AppConfig

        url = f"http://127.0.0.1:{AppConfig().port}"
    # An answer of a language model on a slow computer can take minutes.
    timeout = httpx.Timeout(600, connect=5)
    # Proxy settings are ignored: the questions must not leave this computer.
    with httpx.Client(base_url=backend_url(url), timeout=timeout, trust_env=False) as http:
        server = McpServer(http)
        for line in sys.stdin:
            if not line.strip():
                continue
            try:
                reply = server.handle(json.loads(line))
            except ValueError:
                reply = _error(None, -32700, "Not JSON")
            if reply is not None:
                sys.stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
                sys.stdout.flush()


if __name__ == "__main__":
    main()
