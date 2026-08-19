from __future__ import annotations

import math
import struct
from dataclasses import dataclass
from pathlib import Path

from .errors import ConversionError


@dataclass(frozen=True)
class TGAStats:
    width: int
    height: int
    bits_per_pixel: int
    alpha_bits: int
    alpha_coverage: float | None
    alpha_has_transparency: bool
    channel_range: int


@dataclass(frozen=True)
class _TGAImage:
    stats: TGAStats
    pixels: bytes
    bytes_per_pixel: int


def _decode_tga(path: Path) -> _TGAImage:
    data = path.read_bytes()
    if len(data) < 18:
        raise ConversionError(f"Оборванный TGA: {path}")
    id_length, color_map_type, image_type = struct.unpack_from("<BBB", data, 0)
    width, height, bits_per_pixel, descriptor = struct.unpack_from("<HHBB", data, 12)
    if not width or not height:
        raise ConversionError(f"Нулевой размер TGA: {path}")
    if color_map_type != 0 or image_type not in (2, 3):
        raise ConversionError(f"Неподдерживаемый TGA type={image_type}, color-map={color_map_type}: {path}")
    bytes_per_pixel = (bits_per_pixel + 7) // 8
    if bytes_per_pixel not in (1, 3, 4):
        raise ConversionError(f"Неподдерживаемая глубина TGA {bits_per_pixel}: {path}")
    offset = 18 + id_length
    expected = width * height * bytes_per_pixel
    pixels = data[offset:offset + expected]
    if len(pixels) != expected:
        raise ConversionError(f"Оборванные пиксели TGA: {path}")

    alpha_bits = descriptor & 0x0F
    alpha_coverage: float | None = None
    has_transparency = False
    if bytes_per_pixel == 4 and alpha_bits:
        alpha = pixels[3::4]
        alpha_coverage = sum(alpha) / (255.0 * len(alpha))
        has_transparency = any(value < 250 for value in alpha)

    # A collapsed all-black/all-white conversion is a structural quality
    # failure.  Sampling caps validation cost for very large source textures.
    stride = max(bytes_per_pixel, (len(pixels) // (200_000 * bytes_per_pixel)) * bytes_per_pixel)
    sampled = pixels[0::stride]
    channel_range = max(sampled) - min(sampled) if sampled else 0
    stats = TGAStats(width, height, bits_per_pixel, alpha_bits, alpha_coverage, has_transparency, channel_range)
    return _TGAImage(stats, pixels, bytes_per_pixel)


def analyze_tga(path: Path) -> TGAStats:
    return _decode_tga(path).stats


def compare_tga(source: Path, converted: Path, max_samples: int = 10_000) -> dict[str, float | None]:
    original = _decode_tga(source)
    output = _decode_tga(converted)
    source_stats, output_stats = original.stats, output.stats
    total = output_stats.width * output_stats.height
    sample_step = max(1, math.ceil(math.sqrt(total / max_samples)))
    squared_error = 0.0
    alpha_error = 0.0
    alpha_samples = 0
    source_luma: list[float] = []
    output_luma: list[float] = []
    samples = 0

    def channels(image: _TGAImage, x: int, y: int) -> tuple[int, int, int, int]:
        offset = (y * image.stats.width + x) * image.bytes_per_pixel
        if image.bytes_per_pixel == 1:
            value = image.pixels[offset]
            return value, value, value, 255
        blue, green, red = image.pixels[offset:offset + 3]
        alpha = image.pixels[offset + 3] if image.bytes_per_pixel == 4 else 255
        return red, green, blue, alpha

    for y in range(0, output_stats.height, sample_step):
        source_y0 = y * source_stats.height // output_stats.height
        source_y1 = max(source_y0 + 1, (y + 1) * source_stats.height // output_stats.height)
        for x in range(0, output_stats.width, sample_step):
            source_x0 = x * source_stats.width // output_stats.width
            source_x1 = max(source_x0 + 1, (x + 1) * source_stats.width // output_stats.width)
            sums = [0, 0, 0, 0]
            count = 0
            for source_y in range(source_y0, min(source_y1, source_stats.height)):
                for source_x in range(source_x0, min(source_x1, source_stats.width)):
                    pixel = channels(original, source_x, source_y)
                    for index in range(4):
                        sums[index] += pixel[index]
                    count += 1
            reference = tuple(value / count for value in sums)
            actual = channels(output, x, y)
            squared_error += sum((reference[index] - actual[index]) ** 2 for index in range(3))
            reference_y = 0.2126 * reference[0] + 0.7152 * reference[1] + 0.0722 * reference[2]
            actual_y = 0.2126 * actual[0] + 0.7152 * actual[1] + 0.0722 * actual[2]
            source_luma.append(reference_y)
            output_luma.append(actual_y)
            if source_stats.alpha_bits and output_stats.alpha_bits:
                alpha_error += abs(reference[3] - actual[3]) / 255.0
                alpha_samples += 1
            samples += 1

    mse = squared_error / max(1, samples * 3)
    psnr = 99.0 if mse == 0 else 10.0 * math.log10((255.0 ** 2) / mse)
    mean_source = sum(source_luma) / max(1, samples)
    mean_output = sum(output_luma) / max(1, samples)
    variance_source = sum((value - mean_source) ** 2 for value in source_luma) / max(1, samples)
    variance_output = sum((value - mean_output) ** 2 for value in output_luma) / max(1, samples)
    covariance = sum(
        (left - mean_source) * (right - mean_output)
        for left, right in zip(source_luma, output_luma)
    ) / max(1, samples)
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    ssim = ((2 * mean_source * mean_output + c1) * (2 * covariance + c2)) / (
        (mean_source ** 2 + mean_output ** 2 + c1) * (variance_source + variance_output + c2)
    )
    return {
        "sampled_psnr_db": round(psnr, 3),
        "sampled_global_ssim": round(max(-1.0, min(1.0, ssim)), 6),
        "sampled_alpha_mae": round(alpha_error / alpha_samples, 6) if alpha_samples else None,
        "sample_count": float(samples),
    }


def validate_tga_roundtrip(source: Path, converted: Path, expected_size: tuple[int, int]) -> dict[str, object]:
    original = analyze_tga(source)
    output = analyze_tga(converted)
    if (output.width, output.height) != expected_size:
        raise ConversionError(
            f"Неверный decoded размер: {output.width}x{output.height}, ожидался {expected_size[0]}x{expected_size[1]}"
        )
    if original.alpha_bits and not output.alpha_bits:
        raise ConversionError("Потерян alpha-канал после VTF round-trip")
    if original.alpha_has_transparency and not output.alpha_has_transparency:
        raise ConversionError("Прозрачность стала полностью непрозрачной после VTF round-trip")
    if original.alpha_coverage is not None and output.alpha_coverage is not None:
        if math.fabs(original.alpha_coverage - output.alpha_coverage) > 0.20:
            raise ConversionError(
                f"Слишком сильно изменилась alpha coverage: {original.alpha_coverage:.3f} -> {output.alpha_coverage:.3f}"
            )
    if original.channel_range >= 16 and output.channel_range < 4:
        raise ConversionError("Изображение схлопнулось почти в сплошной цвет после VTF round-trip")
    return {
        "decoded_dimensions": [output.width, output.height],
        "alpha_bits": output.alpha_bits,
        "alpha_coverage_before": original.alpha_coverage,
        "alpha_coverage_after": output.alpha_coverage,
        "decoded_channel_range": output.channel_range,
        **compare_tga(source, converted),
    }
