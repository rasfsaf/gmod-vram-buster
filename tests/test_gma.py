import tempfile
import unittest
from pathlib import Path

from gmod_vram_optimizer.errors import ArchiveError
from gmod_vram_optimizer.gma import build_test_gma, parse_gma


class GMATests(unittest.TestCase):
    def test_parse_and_extract(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "test.gma"
            archive_path.write_bytes(build_test_gma({"materials/demo/a.vmt": b"hello"}))
            archive = parse_gma(archive_path)
            self.assertEqual(archive.name, "test")
            self.assertEqual(archive.read_entry(archive.entries[0]), b"hello")

    def test_rejects_traversal(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            archive_path = Path(directory) / "bad.gma"
            archive_path.write_bytes(build_test_gma({"../escape.vtf": b"bad"}))
            with self.assertRaises(ArchiveError):
                parse_gma(archive_path)


if __name__ == "__main__":
    unittest.main()

