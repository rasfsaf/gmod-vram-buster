import tempfile
import unittest
import sqlite3
from pathlib import Path

from gmod_vram_optimizer.deploy import deploy_file, release_managed_file, remove_managed_file
from gmod_vram_optimizer.errors import DeploymentError
from gmod_vram_optimizer.state import StateStore


class DeployTests(unittest.TestCase):
    def test_existing_single_owner_database_migrates_to_shared_ownership(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            database = Path(directory) / "state.sqlite3"
            connection = sqlite3.connect(database)
            try:
                connection.executescript(
                    """
                    PRAGMA foreign_keys = ON;
                    CREATE TABLE sources (
                        source_id TEXT PRIMARY KEY, kind TEXT NOT NULL, source_path TEXT NOT NULL,
                        stat_fingerprint TEXT NOT NULL, sha256 TEXT NOT NULL, profile TEXT NOT NULL,
                        status TEXT NOT NULL, addon_name TEXT, optimized_count INTEGER NOT NULL DEFAULT 0,
                        saved_bytes INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        error TEXT
                    );
                    CREATE TABLE managed_files (
                        relative_path TEXT PRIMARY KEY, source_id TEXT NOT NULL, source_sha256 TEXT NOT NULL,
                        output_sha256 TEXT NOT NULL, output_size INTEGER NOT NULL, metadata_json TEXT NOT NULL,
                        updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                        FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
                    );
                    CREATE TABLE source_paths (
                        source_id TEXT NOT NULL, archive_path TEXT NOT NULL,
                        PRIMARY KEY(source_id, archive_path),
                        FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
                    );
                    INSERT INTO sources(source_id, kind, source_path, stat_fingerprint, sha256, profile, status)
                    VALUES('test:1', 'test', 'test', '1', 'source', 'test', 'complete');
                    INSERT INTO managed_files(relative_path, source_id, source_sha256, output_sha256, output_size, metadata_json)
                    VALUES('shared.vtf', 'test:1', 'source', 'output', 1, '{}');
                    """
                )
                connection.commit()
            finally:
                connection.close()

            state = StateStore(database)

            self.assertEqual(state.file_owners("shared.vtf"), {"test:1"})

    def test_atomic_deploy_and_restore(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "generated.vtf"
            generated.write_bytes(b"test-vtf")
            materials = root / "materials"
            state = StateStore(root / "state.sqlite3")
            state.upsert_source(source_id="test:1", kind="test", source_path="test", stat_fingerprint="1", sha256="source", profile="test", status="processing")
            target = deploy_file(
                generated=generated,
                archive_path="materials/models/demo/test.vtf",
                materials_dir=materials,
                state=state,
                source_id="test:1",
                source_sha256="source",
                metadata={},
            )
            self.assertEqual(target.read_bytes(), b"test-vtf")
            self.assertTrue(remove_managed_file(materials, state, "models/demo/test.vtf"))
            self.assertFalse(target.exists())

    def test_does_not_overwrite_another_source(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "generated.vtf"
            generated.write_bytes(b"test-vtf")
            materials = root / "materials"
            state = StateStore(root / "state.sqlite3")
            state.upsert_source(source_id="test:1", kind="test", source_path="test", stat_fingerprint="1", sha256="source", profile="test", status="processing")
            state.upsert_source(source_id="test:2", kind="test", source_path="test", stat_fingerprint="1", sha256="source", profile="test", status="processing")
            kwargs = dict(generated=generated, archive_path="materials/models/demo/test.vtf", materials_dir=materials, state=state, source_sha256="source", metadata={})
            deploy_file(source_id="test:1", **kwargs)
            with self.assertRaises(DeploymentError):
                deploy_file(source_id="test:2", **kwargs)

    def test_persistent_source_path_index(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = StateStore(Path(directory) / "state.sqlite3")
            state.upsert_source(source_id="test:1", kind="test", source_path="test", stat_fingerprint="1", sha256="source", profile="test", status="complete")
            state.replace_source_paths("test:1", {"materials/models/demo/a.vtf"})
            self.assertEqual(state.path_owners("MATERIALS/MODELS/DEMO/A.VTF"), {"test:1"})
            self.assertEqual(state.path_index_count(), 1)

    def test_conflicting_source_query_and_migration_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            state = StateStore(Path(directory) / "state.sqlite3")
            for source_id in ("test:1", "test:2", "test:3"):
                state.upsert_source(
                    source_id=source_id, kind="test", source_path="test", stat_fingerprint="1",
                    sha256="source", profile="test", status="complete",
                )
            state.replace_source_paths("test:1", {"materials/shared.vtf"})
            state.replace_source_paths("test:2", {"materials/shared.vtf"})
            state.replace_source_paths("test:3", {"materials/unique.vtf"})

            self.assertEqual(state.sources_with_conflicting_paths(), {"test:1", "test:2"})
            self.assertEqual(state.conflicting_paths(), {"materials/shared.vtf"})
            self.assertIsNone(state.metadata("conflict_compatibility_version"))
            state.set_metadata("conflict_compatibility_version", "1")
            self.assertEqual(state.metadata("conflict_compatibility_version"), "1")

    def test_restore_refuses_externally_modified_file(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "generated.vtf"
            generated.write_bytes(b"managed")
            materials = root / "materials"
            state = StateStore(root / "state.sqlite3")
            state.upsert_source(source_id="test:1", kind="test", source_path="test", stat_fingerprint="1", sha256="source", profile="test", status="processing")
            target = deploy_file(
                generated=generated, archive_path="materials/demo.vtf", materials_dir=materials,
                state=state, source_id="test:1", source_sha256="source", metadata={},
            )
            target.write_bytes(b"user-change")
            with self.assertRaises(DeploymentError):
                remove_managed_file(materials, state, "demo.vtf")
            self.assertEqual(target.read_bytes(), b"user-change")

    def test_rejects_path_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "generated.vtf"
            generated.write_bytes(b"managed")
            state = StateStore(root / "state.sqlite3")
            state.upsert_source(source_id="test:1", kind="test", source_path="test", stat_fingerprint="1", sha256="source", profile="test", status="processing")
            with self.assertRaises(DeploymentError):
                deploy_file(
                    generated=generated, archive_path="materials/../escape.vtf", materials_dir=root / "materials",
                    state=state, source_id="test:1", source_sha256="source", metadata={},
                )

    def test_shared_file_survives_until_last_owner_releases_it(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            generated = root / "generated.vtf"
            generated.write_bytes(b"shared-vtf")
            materials = root / "materials"
            state = StateStore(root / "state.sqlite3")
            for source_id in ("test:1", "test:2"):
                state.upsert_source(
                    source_id=source_id, kind="test", source_path="test",
                    stat_fingerprint="1", sha256="source", profile="test", status="complete",
                )
            target = deploy_file(
                generated=generated, archive_path="materials/shared.vtf", materials_dir=materials,
                state=state, source_id="test:1", source_sha256="source", metadata={},
            )
            state.add_file_owners("shared.vtf", {"test:1", "test:2"})

            self.assertFalse(release_managed_file(materials, state, "shared.vtf", "test:1"))
            self.assertTrue(target.is_file())
            self.assertEqual(state.file_owners("shared.vtf"), {"test:2"})
            self.assertEqual(state.managed_file("shared.vtf")["source_id"], "test:2")
            state.remove_source("test:1")
            self.assertIsNotNone(state.managed_file("shared.vtf"))
            self.assertTrue(release_managed_file(materials, state, "shared.vtf", "test:2"))
            self.assertFalse(target.exists())


if __name__ == "__main__":
    unittest.main()
