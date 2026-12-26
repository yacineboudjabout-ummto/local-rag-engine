"""A stand-in for Ollama for browser tests and recordings: python tests/simulated_llm.py [port].

It is not a language model. It copies the sentences that share most words with the question and
cites them, so the interface can be tried without one. Never present its output as a real answer.
"""

from __future__ import annotations

import json
import re
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

MODEL = "simulated:latest"
_SOURCE = re.compile(r'<source number="(\d+)"[^>]*>\n(.*?)\n</source>', re.DOTALL)


def reply(messages: list[dict[str, str]]) -> str:
    """A question with "long" gets a long answer, to try scrolling."""

    def words(text: str) -> set[str]:
        return {word.rstrip("s") for word in re.findall(r"\w{4,}", text.lower())}

    context, _, question = messages[-1]["content"].rpartition("Question:")
    long = "long" in question.split("\n")[0].lower()
    asked = words(question.split("\n")[0])
    parts = []
    for number, text in _SOURCE.findall(context)[: 5 if long else 2]:
        sentences = re.split(r"(?<=[.!?])\s+|\n+", text)
        chosen = sentences[:6] if long else [max(sentences, key=lambda s: len(words(s) & asked))]
        parts.append(" ".join(chosen).rstrip(".") + f" [Source {number}].")
    return ("\n\n" if long else " ").join(parts) or "ok"


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"  # the end of a streamed answer closes the connection

    def log_message(self, *_: Any) -> None:
        pass

    def _send(self, *lines: dict[str, Any], pause: float = 0) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.end_headers()
        for line in lines:
            self.wfile.write(json.dumps(line).encode() + b"\n")
            self.wfile.flush()
            time.sleep(pause)

    def do_GET(self) -> None:
        self._send({"models": [{"name": MODEL}]})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        text = reply(body["messages"])
        if not body["stream"]:
            self._send({"message": {"content": text}, "done": True})
            return
        pieces = [text[i : i + 5] for i in range(0, len(text), 5)]
        self._send(
            *({"message": {"content": piece}, "done": False} for piece in pieces),
            {"message": {"content": ""}, "done": True},
            pause=0.01,
        )


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 11600
    ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
