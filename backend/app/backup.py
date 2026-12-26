"""Backs a library up into one file and restores it.

The file holds the database, the original documents, own test questions and exported results. The
indexes are left out because they are made again from the database. The API key of a language model
server is left out, too: a backup is copied to places where a key does not belong.
"""

from __future__ import annotations

import argparse
import os
import shutil
import socket
import sqlite3
import tempfile
import zipfile
from contextlib import closing
from datetime import datetime
from pathlib import Path, PurePosixPath

from app.core.config import AppConfig
from app.database.migrations import copy_database

_DATABASE = "rag.db"
_FOLDERS = ("documents", "evaluation", "benchmarks")


def is_running(config: AppConfig) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", config.port)) == 0


def create(config: AppConfig, target: Path) -> Path:
    """Works while the application is running: the database is copied in a consistent state."""
    if not config.database_path.is_file():
        raise SystemExit(f"There is no library in {config.data_dir}.")
    if target.exists():
        raise SystemExit(f"{target} exists already. Choose another name.")
    partial = target.with_name(target.name + ".part")
    try:
        with tempfile.TemporaryDirectory(dir=target.parent) as folder:
            copy = Path(folder) / _DATABASE
            with closing(sqlite3.connect(config.database_path)) as source:
                copy_database(source, copy)
            with closing(sqlite3.connect(copy)) as database:
                database.execute("PRAGMA secure_delete=ON")
                with database:
                    database.execute("DELETE FROM settings WHERE key = 'llm_api_key'")
                database.execute("VACUUM")
            descriptor = os.open(partial, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with (
                os.fdopen(descriptor, "wb") as file,
                zipfile.ZipFile(file, "w", zipfile.ZIP_DEFLATED) as archive,
            ):
                archive.write(copy, _DATABASE)
                for name in _FOLDERS:
                    for path in sorted((config.data_dir / name).glob("*")):
                        if path.is_file() and not path.name.startswith("."):
                            archive.write(path, f"{name}/{path.name}")
        partial.rename(target)
    finally:
        partial.unlink(missing_ok=True)
    return target


def restore(config: AppConfig, source: Path) -> Path | None:
    """Puts the backup in place of the current library, which is moved aside and never deleted.
    Returns the folder it was moved to."""
    if is_running(config):
        raise SystemExit("Stop the application first, then restore the backup.")
    if not zipfile.is_zipfile(source):
        raise SystemExit(f"{source} is not a backup of this application.")
    config.data_dir.mkdir(parents=True, exist_ok=True)
    fresh = Path(tempfile.mkdtemp(prefix=".restore-", dir=config.data_dir))
    try:
        with zipfile.ZipFile(source) as archive:
            names = [info.filename for info in archive.infolist() if not info.is_dir()]
            if _DATABASE not in names or not all(map(_expected, names)):
                raise SystemExit(f"{source} is not a backup of this application.")
            if damaged := archive.testzip():
                raise SystemExit(f"The backup is damaged: {damaged}")
            archive.extractall(fresh)
        aside = _move_aside(config)
        for path in fresh.iterdir():
            shutil.move(path, config.data_dir / path.name)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    config.ensure_directories()
    return aside


def _expected(name: str) -> bool:
    if name == _DATABASE:
        return True
    parts = PurePosixPath(name).parts
    return len(parts) == 2 and parts[0] in _FOLDERS and parts[1] not in ("..", ".")


def _move_aside(config: AppConfig) -> Path | None:
    """The indexes go as well. They belong to the library that is replaced."""
    names = (_DATABASE, f"{_DATABASE}-wal", f"{_DATABASE}-shm", *_FOLDERS, "indexes")
    present = [path for name in names if (path := config.data_dir / name).exists()]
    if not present:
        return None
    folder = config.data_dir / f"replaced-{datetime.now():%Y-%m-%d-%H%M%S}"
    folder.mkdir()
    for path in present:
        shutil.move(path, folder / path.name)
    return folder


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create").add_argument("file", type=Path, nargs="?")
    commands.add_parser("restore").add_argument("file", type=Path)
    arguments = parser.parse_args()
    config = AppConfig()
    if arguments.command == "create":
        file = arguments.file or Path(f"local-rag-backup-{datetime.now():%Y-%m-%d-%H%M}.zip")
        path = create(config, file.absolute())
        print(f"Saved {path} ({path.stat().st_size / 1e6:.1f} MB)")
        print("It contains your documents and stored conversations, so keep it private.")
    else:
        aside = restore(config, arguments.file.absolute())
        print("Restored. The search index is made again at the next start.")
        if aside:
            print(f"The library that was here before is in {aside}.")
            print("Delete that folder when you no longer need it, with the questions stored in it.")


if __name__ == "__main__":
    main()
