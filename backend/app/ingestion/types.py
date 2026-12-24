"""Data passed between extraction and chunking."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any


class BlockKind(StrEnum):
    PARAGRAPH = "paragraph"
    LIST = "list"
    CODE = "code"
    TABLE = "table"


@dataclass(slots=True)
class Block:
    """A paragraph-sized piece of text that knows where in the document it came from."""

    text: str
    kind: BlockKind = BlockKind.PARAGRAPH
    page_number: int | None = None
    heading_path: tuple[str, ...] = ()


@dataclass(slots=True)
class ExtractedDocument:
    blocks: list[Block]
    title: str | None = None
    page_count: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def character_count(self) -> int:
        return sum(len(block.text) for block in self.blocks)
