import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gmod_vram_optimizer.config import APP_ID, discover_paths


class ConfigTests(unittest.TestCase):
    def _fake_library(self, root: Path) -> Path:
        game = root / "steamapps" / "common" / "GarrysMod"
        (game / "garrysmod").mkdir(parents=True)
        (root / "steamapps" / f"appmanifest_{APP_ID}.acf").write_text(
            '"AppState" { "installdir" "GarrysMod" }', encoding="utf-8"
        )
        return game

    def test_discovers_library_and_remembers_path(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            steam, data = root / "Steam", root / "data"
            game = self._fake_library(steam)
            with patch("gmod_vram_optimizer.config._candidate_steam_roots", return_value=[steam]):
                paths = discover_paths(data_dir=data)
            self.assertEqual(paths.gmod_root, game.resolve())
            cache = json.loads((data / "install.json").read_text(encoding="utf-8"))
            self.assertEqual(Path(cache["gmod_root"]), game.resolve())

    def test_valid_cached_path_avoids_drive_search(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            game, data = self._fake_library(root / "Steam"), root / "data"
            data.mkdir()
            (data / "install.json").write_text(json.dumps({"gmod_root": str(game)}), encoding="utf-8")
            with patch("gmod_vram_optimizer.config._candidate_steam_roots", side_effect=AssertionError("must not scan")):
                paths = discover_paths(data_dir=data)
            self.assertEqual(paths.gmod_root, game.resolve())

    def test_invalid_cache_falls_back_to_discovery(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            steam, data = root / "Steam", root / "data"
            game = self._fake_library(steam)
            data.mkdir()
            (data / "install.json").write_text('{"gmod_root":"Z:/missing"}', encoding="utf-8")
            with patch("gmod_vram_optimizer.config._candidate_steam_roots", return_value=[steam]):
                self.assertEqual(discover_paths(data_dir=data).gmod_root, game.resolve())


if __name__ == "__main__":
    unittest.main()
