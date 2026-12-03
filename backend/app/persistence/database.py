"""SQLite connections, initialization, and explicit units of work."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.persistence.repositories import Repositories


class Database:
    """Open short-lived SQLite connections with foreign keys always enabled."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA recursive_triggers = ON")
        return connection

    def initialize(self) -> None:
        """Create the initial schema; this is not a migration framework."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        connection = self._connect()
        try:
            connection.executescript(f"BEGIN IMMEDIATE;\n{schema}\nCOMMIT;")
        finally:
            connection.close()

    @contextmanager
    def transaction(self) -> Iterator[Repositories]:
        """Commit mutations and audit events together; never perform network I/O here."""
        connection = self._connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield Repositories(connection, writable=True)
            connection.commit()
        except BaseException:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def read(self) -> Iterator[Repositories]:
        """Read without holding a SQLite write transaction."""
        connection = self._connect()
        try:
            connection.execute("BEGIN")
            yield Repositories(connection, writable=False)
        finally:
            connection.close()
