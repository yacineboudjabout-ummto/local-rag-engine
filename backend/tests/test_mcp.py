"""Other programs on this computer can search the library through the Model Context Protocol."""

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.mcp import McpServer, backend_url
from tests.conftest import FakeLLM, example, upload, use_llm


def call(server: McpServer, name: str, **arguments: Any) -> tuple[str, bool]:
    message = {"id": 1, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
    reply = server.handle({"jsonrpc": "2.0", **message})
    assert reply is not None
    result = reply["result"]
    return result["content"][0]["text"], result["isError"]


@pytest.fixture
def server(client: TestClient) -> McpServer:
    upload(client, example("security-policy.pdf"), example("python-sdk.md"))
    return McpServer(client)


def test_the_handshake_and_the_list_of_tools() -> None:
    server = McpServer(httpx.Client())
    hello = server.handle(
        {"jsonrpc": "2.0", "id": 0, "method": "initialize",
         "params": {"protocolVersion": "2025-06-18", "capabilities": {}}}
    )  # fmt: skip
    assert hello is not None
    assert hello["result"]["protocolVersion"] == "2025-06-18"
    assert server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    listed = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert listed is not None
    tools = listed["result"]["tools"]
    assert [tool["name"] for tool in tools] == ["search", "ask", "list_documents", "read_document"]
    assert all(tool["annotations"]["readOnlyHint"] for tool in tools)
    unknown = server.handle({"jsonrpc": "2.0", "id": 2, "method": "resources/list"})
    assert unknown is not None and unknown["error"]["code"] == -32601


def test_search_names_the_file_and_the_page(server: McpServer) -> None:
    text, failed = call(server, "search", query="When do laptops lock?", limit=2)
    assert not failed
    assert "security-policy.pdf, page " in text
    assert text.count("\n\n") >= 1


def test_ask_returns_the_answer_with_its_checked_sources(
    server: McpServer, client: TestClient, llm: FakeLLM
) -> None:
    text, failed = call(server, "ask", question="When do laptops lock?")
    assert failed and "No LLM is configured" in text
    use_llm(client)
    llm.reply = lambda messages: "After five minutes [Source 1]. Invented [Source 99]."
    text, failed = call(server, "ask", question="When do laptops lock?")
    assert not failed
    assert "After five minutes [Source 1" in text and "Source 99" not in text
    assert "[1] security-policy.pdf, page " in text


def test_documents_can_be_listed_and_read_page_by_page(server: McpServer) -> None:
    text, _ = call(server, "list_documents")
    [line] = [line for line in text.split("\n") if "security-policy.pdf" in line]
    identifier = line.split()[0]
    text, failed = call(server, "read_document", document_id=identifier, page=2)
    assert not failed and text.startswith("Page 2")
    assert "Page 1" not in text


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("search", {}),
        ("search", {"query": 5}),
        ("nothing", {}),
        ("read_document", {"document_id": "../x"}),
    ],
)  # fmt: skip
def test_wrong_calls_are_explained(server: McpServer, name: str, arguments: dict[str, Any]) -> None:
    text, failed = call(server, name, **arguments)
    assert failed and text


def test_a_backend_that_is_not_running_is_explained() -> None:
    with httpx.Client(base_url="http://127.0.0.1:9") as http:
        text, failed = call(McpServer(http), "search", query="x")
    assert failed and "make start" in text


@pytest.mark.parametrize("url", ["http://example.com:8000", "http://192.168.1.4:8000", "file:///x"])
def test_only_this_computer_is_contacted(url: str) -> None:
    with pytest.raises(SystemExit, match="this computer"):
        backend_url(url)


def test_the_program_speaks_lines_of_json(tmp_path: Path) -> None:
    lines = ['{"jsonrpc":"2.0","id":7,"method":"ping"}', "not json", ""]
    done = subprocess.run(
        [sys.executable, "-m", "app.mcp"],
        input="\n".join(lines),
        capture_output=True,
        text=True,
        timeout=30,
        cwd=Path(__file__).parents[1],
        env={"RAG_DATA_DIR": str(tmp_path)},
        check=True,
    )
    first, second = map(json.loads, done.stdout.splitlines())
    assert first == {"jsonrpc": "2.0", "id": 7, "result": {}}
    assert second["error"]["code"] == -32700
