import unittest

from gmod_vram_optimizer.cli import parser
from gmod_vram_optimizer.product import PRODUCT_NAME, VERSION


class CLITests(unittest.TestCase):
    def test_brand_and_version_are_exposed(self) -> None:
        command = parser()
        self.assertIn(PRODUCT_NAME, command.description or "")
        with self.assertRaises(SystemExit) as raised:
            command.parse_args(["--version"])
        self.assertEqual(raised.exception.code, 0)

    def test_source_filter_can_repeat(self) -> None:
        args = parser().parse_args(["optimize", "--source-id", "workshop:1", "--source-id", "workshop:2"])
        self.assertEqual(args.source_id, ["workshop:1", "workshop:2"])

    def test_run_command_exposes_complete_customer_flow(self) -> None:
        args = parser().parse_args(["run"])
        self.assertEqual(args.command, "run")


if __name__ == "__main__":
    unittest.main()
