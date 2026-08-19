import tempfile
import unittest
from pathlib import Path

from gmod_vram_optimizer.errors import OptimizerError
from gmod_vram_optimizer.locking import runtime_lock


class LockingTests(unittest.TestCase):
    def test_second_operation_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            with runtime_lock(data):
                with self.assertRaises(OptimizerError):
                    with runtime_lock(data):
                        pass

    def test_different_lock_names_do_not_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            data = Path(directory)
            with runtime_lock(data, "one.lock"):
                with runtime_lock(data, "two.lock"):
                    pass


if __name__ == "__main__":
    unittest.main()
