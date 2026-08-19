import struct
import tempfile
import unittest
from pathlib import Path

from gmod_vram_optimizer.errors import ConversionError
from gmod_vram_optimizer.quality import analyze_tga, compare_tga, validate_tga_roundtrip


def write_tga(path: Path, width: int, height: int, pixels: bytes, *, alpha_bits: int = 8) -> None:
    header = bytearray(18)
    struct.pack_into("<BBB", header, 0, 0, 0, 2)
    struct.pack_into("<HHBB", header, 12, width, height, 32, alpha_bits)
    path.write_bytes(bytes(header) + pixels)


class QualityTests(unittest.TestCase):
    def test_analyzes_alpha_and_channel_range(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "image.tga"
            write_tga(path, 2, 1, bytes((0, 0, 0, 0, 255, 255, 255, 255)))
            stats = analyze_tga(path)
            self.assertTrue(stats.alpha_has_transparency)
            self.assertAlmostEqual(stats.alpha_coverage or 0, 0.5)
            self.assertEqual(stats.channel_range, 255)

    def test_rejects_lost_alpha(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source.tga", root / "output.tga"
            write_tga(source, 2, 1, bytes((0, 0, 0, 0, 255, 255, 255, 255)))
            write_tga(output, 2, 1, bytes((0, 0, 0, 255, 255, 255, 255, 255)))
            with self.assertRaises(ConversionError):
                validate_tga_roundtrip(source, output, (2, 1))

    def test_rejects_wrong_decoded_size(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source.tga", root / "output.tga"
            write_tga(source, 1, 1, bytes((1, 2, 3, 255)))
            write_tga(output, 1, 1, bytes((1, 2, 3, 255)))
            with self.assertRaises(ConversionError):
                validate_tga_roundtrip(source, output, (2, 2))

    def test_rejects_truncated_tga(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.tga"
            path.write_bytes(b"short")
            with self.assertRaises(ConversionError):
                analyze_tga(path)

    def test_identical_images_have_perfect_metrics(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source.tga", root / "output.tga"
            pixels = bytes((0, 0, 0, 255, 255, 255, 255, 255))
            write_tga(source, 2, 1, pixels)
            write_tga(output, 2, 1, pixels)
            metrics = compare_tga(source, output)
            self.assertEqual(metrics["sampled_psnr_db"], 99.0)
            self.assertAlmostEqual(metrics["sampled_global_ssim"] or 0, 1.0)

    def test_rejects_excessive_alpha_coverage_drift(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / "source.tga", root / "output.tga"
            write_tga(source, 2, 1, bytes((10, 20, 30, 0, 10, 20, 30, 0)))
            write_tga(output, 2, 1, bytes((10, 20, 30, 200, 10, 20, 30, 200)))
            with self.assertRaises(ConversionError):
                validate_tga_roundtrip(source, output, (2, 1))


if __name__ == "__main__":
    unittest.main()
