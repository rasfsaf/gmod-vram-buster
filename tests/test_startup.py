import unittest
from pathlib import Path

from gmod_vram_optimizer.config import AppPaths
from gmod_vram_optimizer.startup import monitor_command


class StartupTests(unittest.TestCase):
    def test_global_options_precede_monitor_subcommand(self) -> None:
        root = Path("C:/GarrysMod")
        paths = AppPaths(root, root, root, root, root, root / "materials", root, root, root, root, root, root / "state.sqlite3")
        command = monitor_command(paths, Path("C:/Tools/GModVRAMMonitor.exe"))
        self.assertLess(command.index("--gmod-root"), command.index("monitor"))


if __name__ == "__main__":
    unittest.main()
