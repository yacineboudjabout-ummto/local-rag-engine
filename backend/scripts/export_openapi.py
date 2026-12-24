"""Write the API schema that the frontend types are generated from."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from app.core.config import AppConfig
from app.main import create_app

if __name__ == "__main__":
    schema = create_app(AppConfig(log_level="WARNING")).openapi()
    Path(sys.argv[1]).write_text(json.dumps(schema, indent=2) + "\n", encoding="utf-8")
