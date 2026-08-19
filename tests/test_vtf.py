import struct
import unittest

from gmod_vram_optimizer.errors import ArchiveError
from gmod_vram_optimizer.vtf import estimated_chain_bytes, parse_vtf_header, scaled_dimensions


def header(width=4096, height=2048, fmt=15, flags=0, frames=1, mips=13):
    data = bytearray(80)
    data[:4] = b"VTF\0"
    struct.pack_into("<IIIHHI", data, 4, 7, 2, 80, width, height, flags)
    struct.pack_into("<H", data, 24, frames)
    struct.pack_into("<I", data, 52, fmt)
    data[56] = mips
    return bytes(data)


class VTFTests(unittest.TestCase):
    def test_parses_header_and_estimates_mips(self) -> None:
        parsed = parse_vtf_header(header())
        self.assertEqual((parsed.width, parsed.height, parsed.high_format), (4096, 2048, "DXT5"))
        self.assertGreater(estimated_chain_bytes(parsed), 4096 * 2048)

    def test_preserves_aspect_ratio(self) -> None:
        self.assertEqual(scaled_dimensions(4096, 2048, 1024), (1024, 512))

    def test_rejects_bad_signature_and_zero_size(self) -> None:
        with self.assertRaises(ArchiveError):
            parse_vtf_header(b"bad")
        with self.assertRaises(ArchiveError):
            parse_vtf_header(header(width=0))


if __name__ == "__main__":
    unittest.main()
