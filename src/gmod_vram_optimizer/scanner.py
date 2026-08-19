from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .config import Profile
from .discovery import AddonSource
from .gma import GMAArchive, GMAEntry, parse_gma
from .materials import build_material_index
from .policy import TextureDecision, decide_texture
from .vtf import VTFHeader, parse_vtf_header

MAX_VMT_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class TexturePlan:
    source: AddonSource
    archive_name: str
    entry: GMAEntry
    header: VTFHeader
    decision: TextureDecision


@dataclass(frozen=True)
class AddonPlan:
    source: AddonSource
    archive: GMAArchive
    textures: tuple[TexturePlan, ...]
    parse_errors: tuple[str, ...]

    @property
    def selected(self) -> tuple[TexturePlan, ...]:
        return tuple(texture for texture in self.textures if texture.decision.optimize)

    @property
    def estimated_saving(self) -> int:
        return sum(max(0, item.decision.estimated_before - item.decision.estimated_after) for item in self.selected)


def scan_source(source: AddonSource, profile: Profile) -> AddonPlan:
    archive = parse_gma(source.path)
    materials: dict[str, str] = {}
    errors: list[str] = []
    for entry in archive.iter_suffix(".vmt"):
        if entry.size > MAX_VMT_BYTES:
            errors.append(f"VMT слишком большой, пропущен: {entry.path}")
            continue
        try:
            materials[entry.path] = archive.read_entry(entry).decode("utf-8", errors="replace")
        except Exception as exc:  # The individual addon remains usable.
            errors.append(f"VMT {entry.path}: {exc}")
    material_index = build_material_index(materials)
    textures: list[TexturePlan] = []
    for entry in archive.iter_suffix(".vtf"):
        try:
            header = parse_vtf_header(archive.read_entry(entry, max_bytes=80))
            normalized_path = entry.path.casefold()
            if profile.protect_first_person and normalized_path in material_index.first_person_textures:
                before = decide_texture(entry.path, header, profile, material_index.roles.get(normalized_path))
                decision = TextureDecision(
                    False, "first-person", 0, header.width, header.height,
                    before.estimated_before, before.estimated_before,
                    "referenced by first-person weapon/arms VMT", True,
                )
            else:
                decision = decide_texture(entry.path, header, profile, material_index.roles.get(normalized_path))
            textures.append(TexturePlan(source, archive.name, entry, header, decision))
        except Exception as exc:
            errors.append(f"VTF {entry.path}: {exc}")
    return AddonPlan(source, archive, tuple(textures), tuple(errors))


def human_size(value: int) -> str:
    units = ("B", "KiB", "MiB", "GiB")
    number = float(value)
    for unit in units:
        if number < 1024 or unit == units[-1]:
            return f"{number:.1f} {unit}"
        number /= 1024
    return f"{number:.1f} GiB"
