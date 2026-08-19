from __future__ import annotations

import struct
from dataclasses import dataclass

from .errors import ArchiveError

FORMATS = {
    0: "RGBA8888",
    1: "ABGR8888",
    2: "RGB888",
    3: "BGR888",
    4: "RGB565",
    5: "I8",
    6: "IA88",
    7: "P8",
    8: "A8",
    9: "RGB888_BLUESCREEN",
    10: "BGR888_BLUESCREEN",
    11: "ARGB8888",
    12: "BGRA8888",
    13: "DXT1",
    14: "DXT3",
    15: "DXT5",
    16: "BGRX8888",
    17: "BGR565",
    18: "BGRX5551",
    19: "BGRA4444",
    20: "DXT1_ONEBITALPHA",
    21: "BGRA5551",
    22: "UV88",
    23: "UVWQ8888",
    24: "RGBA16161616F",
    25: "RGBA16161616",
    26: "UVLX8888",
    27: "R32F",
    28: "RGB323232F",
    29: "RGBA32323232F",
    37: "ATI2N",
    38: "ATI1N",
}

FLAG_POINTSAMPLE = 0x00000001
FLAG_NOMIP = 0x00000100
FLAG_PROCEDURAL = 0x00000800
FLAG_RENDERTARGET = 0x00008000
FLAG_DEPTHRENDERTARGET = 0x00010000
FLAG_VERTEXTEXTURE = 0x04000000


@dataclass(frozen=True)
class VTFHeader:
    major: int
    minor: int
    header_size: int
    width: int
    height: int
    flags: int
    frames: int
    high_format_id: int
    high_format: str
    mip_count: int

    @property
    def max_dimension(self) -> int:
        return max(self.width, self.height)

    @property
    def unsafe_dynamic(self) -> bool:
        return bool(self.flags & (FLAG_PROCEDURAL | FLAG_RENDERTARGET | FLAG_DEPTHRENDERTARGET | FLAG_VERTEXTEXTURE))


def parse_vtf_header(data: bytes) -> VTFHeader:
    if len(data) < 63 or data[:4] != b"VTF\0":
        raise ArchiveError("Некорректный заголовок VTF")
    major, minor = struct.unpack_from("<II", data, 4)
    header_size = struct.unpack_from("<I", data, 12)[0]
    width, height = struct.unpack_from("<HH", data, 16)
    flags = struct.unpack_from("<I", data, 20)[0]
    frames = struct.unpack_from("<H", data, 24)[0]
    high_format_id = struct.unpack_from("<I", data, 52)[0]
    mip_count = data[56]
    if not width or not height or not frames:
        raise ArchiveError("Нулевой размер или число кадров VTF")
    return VTFHeader(
        major=major,
        minor=minor,
        header_size=header_size,
        width=width,
        height=height,
        flags=flags,
        frames=frames,
        high_format_id=high_format_id,
        high_format=FORMATS.get(high_format_id, f"UNKNOWN_{high_format_id}"),
        mip_count=mip_count,
    )


def scaled_dimensions(width: int, height: int, cap: int) -> tuple[int, int]:
    maximum = max(width, height)
    if maximum <= cap:
        return width, height
    scale = cap / maximum
    return max(1, round(width * scale)), max(1, round(height * scale))


def estimated_top_level_bytes(header: VTFHeader, width: int | None = None, height: int | None = None) -> int:
    width = width or header.width
    height = height or header.height
    fmt = header.high_format
    if fmt in {"DXT1", "DXT1_ONEBITALPHA", "ATI1N"}:
        size = max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * 8
    elif fmt in {"DXT3", "DXT5", "ATI2N"}:
        size = max(1, (width + 3) // 4) * max(1, (height + 3) // 4) * 16
    else:
        bytes_per_pixel = {
            "RGBA8888": 4, "ABGR8888": 4, "ARGB8888": 4, "BGRA8888": 4,
            "BGRX8888": 4, "RGB888": 3, "BGR888": 3, "RGB565": 2,
            "BGR565": 2, "BGRX5551": 2, "BGRA4444": 2, "BGRA5551": 2,
            "I8": 1, "A8": 1, "IA88": 2, "UV88": 2,
        }.get(fmt, 4)
        size = width * height * bytes_per_pixel
    return size * header.frames


def estimated_chain_bytes(header: VTFHeader, width: int | None = None, height: int | None = None) -> int:
    width = width or header.width
    height = height or header.height
    if header.mip_count <= 1 or header.flags & FLAG_NOMIP:
        return estimated_top_level_bytes(header, width, height)
    total = 0
    current_width, current_height = width, height
    for _ in range(header.mip_count):
        total += estimated_top_level_bytes(header, current_width, current_height)
        if current_width == 1 and current_height == 1:
            break
        current_width = max(1, current_width // 2)
        current_height = max(1, current_height // 2)
    return total

