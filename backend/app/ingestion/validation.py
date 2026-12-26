"""Checks applied to uploads before anything is stored."""

from __future__ import annotations

import codecs
import hashlib
import re
import unicodedata
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath

from app.core.errors import InvalidInputError, PayloadTooLargeError, UnsupportedFileError
from app.ingestion.extractors import EXTENSIONS

_SNIFF_BYTES = 8192


@dataclass(slots=True, frozen=True)
class ReceivedFile:
    filename: str
    file_type: str
    extension: str
    size_bytes: int
    sha256: str
    path: Path


def sanitize_filename(raw: str | None) -> str:
    """Display name only. Files are stored under a generated name, never under this one."""
    name = PureWindowsPath(PurePosixPath(raw or "").name).name
    name = unicodedata.normalize("NFC", name)
    name = "".join(char for char in name if unicodedata.category(char)[0] != "C")
    name = re.sub(r"\s+", " ", name).strip()
    if not name or name in {".", ".."}:
        raise InvalidInputError("The file has no usable name.")
    if len(name) > 200:
        stem, dot, suffix = name.rpartition(".")
        name = f"{stem[: 199 - len(suffix)]}{dot}{suffix}"
    return name


def file_type_for(filename: str) -> tuple[str, str]:
    extension = Path(filename).suffix.lower()
    file_type = EXTENSIONS.get(extension)
    if file_type is None:
        raise UnsupportedFileError(
            "Only PDF, Word (.docx), Markdown, HTML, plain text (.txt) and tables (.csv, .tsv) "
            "are supported."
        )
    return file_type, extension


def check_signature(file_type: str, head: bytes) -> None:
    """The content has to match the extension."""
    if file_type == "pdf":
        if b"%PDF-" not in head[:1024]:
            raise UnsupportedFileError("The file is named .pdf but is not a PDF.")
    elif file_type == "docx":
        if not head.startswith(b"PK"):
            raise UnsupportedFileError(
                "The file is named .docx but is not a Word document of this format. Save it as "
                ".docx in Word or LibreOffice."
            )
    elif b"\x00" in head and not (
        file_type != "markdown" and head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE))
    ):
        raise UnsupportedFileError("The file is named like a text file but contains binary data.")


async def receive(
    filename: str | None, stream: AsyncIterator[bytes], destination: Path, max_bytes: int
) -> ReceivedFile:
    """Stream an upload to disk, hashing and measuring it without holding it in memory."""
    name = sanitize_filename(filename)
    file_type, extension = file_type_for(name)
    digest = hashlib.sha256()
    size = 0
    head = b""
    try:
        with destination.open("wb") as target:
            async for block in stream:
                size += len(block)
                if size > max_bytes:
                    raise PayloadTooLargeError(
                        f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit."
                    )
                if len(head) < _SNIFF_BYTES:
                    head += block[: _SNIFF_BYTES - len(head)]
                digest.update(block)
                target.write(block)
        if size == 0:
            raise InvalidInputError("The file is empty.")
        check_signature(file_type, head)
    except BaseException:
        destination.unlink(missing_ok=True)  # noqa: ASYNC240
        raise
    return ReceivedFile(name, file_type, extension, size, digest.hexdigest(), destination)
