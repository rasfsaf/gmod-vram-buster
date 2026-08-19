from __future__ import annotations

import re
from dataclasses import dataclass

from .config import Profile
from .materials import is_first_person_path
from .vtf import VTFHeader, estimated_chain_bytes, scaled_dimensions

_NORMAL_NAME = re.compile(r"(?:^|[_./-])(n|norm|normal|bump)(?:$|[_./-])", re.IGNORECASE)
_MASK_NAME = re.compile(r"(?:^|[_./-])(e|exp|exponent|mask|phong|spec|s)(?:$|[_./-])", re.IGNORECASE)
_DIFFUSE_NAME = re.compile(r"(?:^|[_./-])(d|diff|diffuse|albedo|base|col|color)(?:$|[_./-])", re.IGNORECASE)
_IMPORTANT = re.compile(r"(?:viewmodel|v_models|weapons?/v_|characters?|playermodel|/player/|/npc/|face|head|hair|eye|mouth)", re.IGNORECASE)


@dataclass(frozen=True)
class TextureDecision:
    optimize: bool
    role: str
    cap: int
    target_width: int
    target_height: int
    estimated_before: int
    estimated_after: int
    reason: str
    preserve_no_mips: bool


def infer_role(path: str, material_roles: set[str] | None = None) -> tuple[str, str]:
    roles = material_roles or set()
    if "normal" in roles:
        return "normal", "VMT $bumpmap/$normalmap"
    if "mask" in roles and "diffuse" not in roles:
        return "mask", "VMT mask parameter"
    if "diffuse" in roles:
        return "diffuse", "VMT $basetexture"
    stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    if _NORMAL_NAME.search(stem):
        return "normal", "file name"
    if _MASK_NAME.search(stem):
        return "mask", "file name"
    if _DIFFUSE_NAME.search(stem):
        return "diffuse", "file name"
    return "unknown", "conservative fallback"


def decide_texture(path: str, header: VTFHeader, profile: Profile, material_roles: set[str] | None = None) -> TextureDecision:
    before = estimated_chain_bytes(header)
    if not path.casefold().startswith("materials/"):
        return TextureDecision(False, "excluded", 0, header.width, header.height, before, before, "outside materials", True)
    if path.casefold().startswith(("materials/vgui/", "materials/gui/", "materials/hud/")):
        return TextureDecision(False, "ui", 0, header.width, header.height, before, before, "UI texture", True)
    if profile.protect_first_person and is_first_person_path(path):
        return TextureDecision(False, "first-person", 0, header.width, header.height, before, before, "first-person weapon/arms path", True)
    if header.unsafe_dynamic:
        return TextureDecision(False, "dynamic", 0, header.width, header.height, before, before, "dynamic/render target flags", True)
    if header.frames != 1:
        return TextureDecision(False, "animated", 0, header.width, header.height, before, before, "multiple frames", True)
    if header.high_format.startswith("UNKNOWN_") or header.high_format in {"RGBA16161616F", "RGBA16161616", "R32F", "RGB323232F", "RGBA32323232F"}:
        return TextureDecision(False, "unsupported", 0, header.width, header.height, before, before, f"format {header.high_format}", True)

    role, evidence = infer_role(path, material_roles)
    if role == "normal":
        cap = profile.normal_cap
    elif role == "mask":
        cap = profile.mask_cap
    elif role == "diffuse":
        cap = profile.important_diffuse_cap if _IMPORTANT.search(path) else profile.diffuse_cap
    else:
        if not profile.optimize_unknown:
            return TextureDecision(False, "unknown", 0, header.width, header.height, before, before, "unidentified texture; conservative skip", True)
        cap = profile.unknown_cap
    if header.max_dimension <= profile.min_source_dimension:
        return TextureDecision(
            False, role, cap, header.width, header.height, before, before,
            f"source <= safe minimum {profile.min_source_dimension}; {evidence}", True,
        )
    target_width, target_height = scaled_dimensions(header.width, header.height, cap)
    if (target_width, target_height) == (header.width, header.height):
        return TextureDecision(False, role, cap, target_width, target_height, before, before, f"already <= {cap}; {evidence}", True)
    after = estimated_chain_bytes(header, target_width, target_height)
    return TextureDecision(
        True,
        role,
        cap,
        target_width,
        target_height,
        before,
        after,
        evidence,
        profile.preserve_no_mips and header.mip_count <= 1,
    )
