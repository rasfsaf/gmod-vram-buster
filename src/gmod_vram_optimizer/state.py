from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator


SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;
CREATE TABLE IF NOT EXISTS sources (
    source_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    source_path TEXT NOT NULL,
    stat_fingerprint TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    profile TEXT NOT NULL,
    status TEXT NOT NULL,
    addon_name TEXT,
    optimized_count INTEGER NOT NULL DEFAULT 0,
    saved_bytes INTEGER NOT NULL DEFAULT 0,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    error TEXT
);
CREATE TABLE IF NOT EXISTS managed_files (
    relative_path TEXT PRIMARY KEY,
    source_id TEXT NOT NULL,
    source_sha256 TEXT NOT NULL,
    output_sha256 TEXT NOT NULL,
    output_size INTEGER NOT NULL,
    metadata_json TEXT NOT NULL,
    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS managed_files_source ON managed_files(source_id);
CREATE TABLE IF NOT EXISTS managed_file_owners (
    relative_path TEXT NOT NULL,
    source_id TEXT NOT NULL,
    PRIMARY KEY(relative_path, source_id),
    FOREIGN KEY(relative_path) REFERENCES managed_files(relative_path) ON DELETE CASCADE,
    FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS managed_file_owners_source ON managed_file_owners(source_id);
CREATE TABLE IF NOT EXISTS source_paths (
    source_id TEXT NOT NULL,
    archive_path TEXT NOT NULL,
    PRIMARY KEY(source_id, archive_path),
    FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS source_paths_path ON source_paths(archive_path);
CREATE TABLE IF NOT EXISTS app_metadata (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class SourceRecord:
    source_id: str
    stat_fingerprint: str
    sha256: str
    profile: str
    status: str


class StateStore:
    def __init__(self, database: Path):
        database.parent.mkdir(parents=True, exist_ok=True)
        self.database = database
        with self.connect() as connection:
            connection.executescript(SCHEMA)
            connection.execute(
                """INSERT OR IGNORE INTO managed_file_owners(relative_path, source_id)
                SELECT relative_path, source_id FROM managed_files"""
            )

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def source(self, source_id: str) -> SourceRecord | None:
        with self.connect() as connection:
            row = connection.execute("SELECT source_id, stat_fingerprint, sha256, profile, status FROM sources WHERE source_id = ?", (source_id,)).fetchone()
        return SourceRecord(**dict(row)) if row else None

    def upsert_source(self, *, source_id: str, kind: str, source_path: str, stat_fingerprint: str, sha256: str, profile: str, status: str, addon_name: str = "", optimized_count: int = 0, saved_bytes: int = 0, error: str | None = None) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO sources(source_id, kind, source_path, stat_fingerprint, sha256, profile, status, addon_name, optimized_count, saved_bytes, error)
                VALUES(?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(source_id) DO UPDATE SET kind=excluded.kind, source_path=excluded.source_path,
                stat_fingerprint=excluded.stat_fingerprint, sha256=excluded.sha256, profile=excluded.profile,
                status=excluded.status, addon_name=excluded.addon_name, optimized_count=excluded.optimized_count,
                saved_bytes=excluded.saved_bytes, error=excluded.error, updated_at=CURRENT_TIMESTAMP""",
                (source_id, kind, source_path, stat_fingerprint, sha256, profile, status, addon_name, optimized_count, saved_bytes, error),
            )

    def managed_file(self, relative_path: str) -> sqlite3.Row | None:
        with self.connect() as connection:
            return connection.execute("SELECT * FROM managed_files WHERE relative_path = ?", (relative_path.casefold(),)).fetchone()

    def record_file(self, *, relative_path: str, source_id: str, source_sha256: str, output_sha256: str, output_size: int, metadata: dict[str, object]) -> None:
        normalized = relative_path.casefold()
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO managed_files(relative_path, source_id, source_sha256, output_sha256, output_size, metadata_json)
                VALUES(?,?,?,?,?,?) ON CONFLICT(relative_path) DO UPDATE SET source_id=excluded.source_id,
                source_sha256=excluded.source_sha256, output_sha256=excluded.output_sha256,
                output_size=excluded.output_size, metadata_json=excluded.metadata_json, updated_at=CURRENT_TIMESTAMP""",
                (normalized, source_id, source_sha256, output_sha256, output_size, json.dumps(metadata, ensure_ascii=False)),
            )
            connection.execute(
                "INSERT OR IGNORE INTO managed_file_owners(relative_path, source_id) VALUES(?, ?)",
                (normalized, source_id),
            )

    def add_file_owners(self, relative_path: str, source_ids: set[str]) -> None:
        normalized = relative_path.casefold()
        with self.connect() as connection:
            if connection.execute("SELECT 1 FROM managed_files WHERE relative_path = ?", (normalized,)).fetchone() is None:
                raise ValueError(f"Managed file does not exist: {relative_path}")
            connection.executemany(
                "INSERT OR IGNORE INTO managed_file_owners(relative_path, source_id) VALUES(?, ?)",
                ((normalized, source_id) for source_id in sorted(source_ids)),
            )

    def file_owners(self, relative_path: str) -> set[str]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT source_id FROM managed_file_owners WHERE relative_path = ?",
                (relative_path.casefold(),),
            ).fetchall()
        return {row["source_id"] for row in rows}

    def release_file_owner(self, relative_path: str, source_id: str) -> int:
        normalized = relative_path.casefold()
        with self.connect() as connection:
            connection.execute(
                "DELETE FROM managed_file_owners WHERE relative_path = ? AND source_id = ?",
                (normalized, source_id),
            )
            remaining = connection.execute(
                "SELECT source_id FROM managed_file_owners WHERE relative_path = ? ORDER BY source_id",
                (normalized,),
            ).fetchall()
            if remaining:
                record = connection.execute(
                    "SELECT source_id FROM managed_files WHERE relative_path = ?",
                    (normalized,),
                ).fetchone()
                if record is not None and record["source_id"] == source_id:
                    replacement = remaining[0]["source_id"]
                    replacement_source = connection.execute(
                        "SELECT sha256 FROM sources WHERE source_id = ?", (replacement,),
                    ).fetchone()
                    connection.execute(
                        "UPDATE managed_files SET source_id = ?, source_sha256 = ?, updated_at = CURRENT_TIMESTAMP WHERE relative_path = ?",
                        (replacement, replacement_source["sha256"], normalized),
                    )
            return len(remaining)

    def files_for_source(self, source_id: str) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(connection.execute(
                """SELECT managed_files.* FROM managed_files
                JOIN managed_file_owners USING(relative_path)
                WHERE managed_file_owners.source_id = ?""",
                (source_id,),
            ))

    def all_files(self) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(connection.execute("SELECT * FROM managed_files ORDER BY relative_path"))

    def remove_file_record(self, relative_path: str) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM managed_files WHERE relative_path = ?", (relative_path.casefold(),))

    def remove_source(self, source_id: str) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM sources WHERE source_id = ?", (source_id,))

    def source_rows(self) -> list[sqlite3.Row]:
        with self.connect() as connection:
            return list(connection.execute("SELECT * FROM sources ORDER BY updated_at DESC, source_id"))

    def replace_source_paths(self, source_id: str, archive_paths: set[str]) -> None:
        normalized = sorted(path.casefold() for path in archive_paths)
        with self.connect() as connection:
            connection.execute("DELETE FROM source_paths WHERE source_id = ?", (source_id,))
            connection.executemany(
                "INSERT INTO source_paths(source_id, archive_path) VALUES(?, ?)",
                ((source_id, path) for path in normalized),
            )

    def path_owners(self, archive_path: str) -> set[str]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT source_id FROM source_paths WHERE archive_path = ?",
                (archive_path.casefold(),),
            ).fetchall()
        return {row["source_id"] for row in rows}

    def path_index_count(self) -> int:
        with self.connect() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM source_paths").fetchone()[0])

    def sources_with_conflicting_paths(self) -> set[str]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT DISTINCT source_paths.source_id
                FROM source_paths
                JOIN (
                    SELECT archive_path FROM source_paths
                    GROUP BY archive_path HAVING COUNT(*) > 1
                ) conflicts USING(archive_path)"""
            ).fetchall()
        return {row["source_id"] for row in rows}

    def conflicting_paths(self) -> set[str]:
        with self.connect() as connection:
            rows = connection.execute(
                """SELECT archive_path FROM source_paths
                GROUP BY archive_path HAVING COUNT(*) > 1"""
            ).fetchall()
        return {row["archive_path"] for row in rows}

    def metadata(self, key: str) -> str | None:
        with self.connect() as connection:
            row = connection.execute("SELECT value FROM app_metadata WHERE key = ?", (key,)).fetchone()
        return str(row["value"]) if row else None

    def set_metadata(self, key: str, value: str) -> None:
        with self.connect() as connection:
            connection.execute(
                """INSERT INTO app_metadata(key, value) VALUES(?, ?)
                ON CONFLICT(key) DO UPDATE SET value=excluded.value""",
                (key, value),
            )
