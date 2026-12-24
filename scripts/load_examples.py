"""Upload the example documents to a running backend and wait until they are indexed."""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import httpx

API = os.environ.get("NEXT_PUBLIC_API_URL", "http://127.0.0.1:8000")
DOCUMENTS = Path(__file__).resolve().parents[1] / "examples" / "documents"


def main() -> None:
    paths = sorted(DOCUMENTS.iterdir())
    try:
        with httpx.Client(base_url=API, timeout=60) as client:
            files = [("files", (path.name, path.read_bytes())) for path in paths]
            response = client.post("/api/documents/upload", files=files)
            if response.status_code == 409:
                print("The example documents are already in the library.")
                return
            response.raise_for_status()
            names = {document["id"] for document in response.json()["accepted"]}
            while True:
                documents = [d for d in client.get("/api/documents").json() if d["id"] in names]
                waiting = [d for d in documents if d["status"] in {"queued", "processing"}]
                if not waiting:
                    break
                time.sleep(0.5)
    except httpx.ConnectError:
        sys.exit(f"The backend is not running at {API}. Start it with: make dev")
    failed = [d["filename"] for d in documents if d["status"] == "failed"]
    chunks = sum(d["chunk_count"] for d in documents)
    print(f"Indexed {len(documents) - len(failed)} documents with {chunks} chunks.")
    if failed:
        sys.exit(f"Failed: {', '.join(failed)}")


if __name__ == "__main__":
    main()
