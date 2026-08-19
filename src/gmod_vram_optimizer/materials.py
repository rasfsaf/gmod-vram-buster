from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass
from pathlib import PurePosixPath

TEXTURE_PARAMETER_ROLES = {
    "$basetexture": "diffuse",
    "$basetexture2": "diffuse",
    "$detail": "detail",
    "$bumpmap": "normal",
    "$normalmap": "normal",
    "$bumpmap2": "normal",
    "$envmapmask": "mask",
    "$selfillummask": "mask",
    "$phongexponenttexture": "mask",
    "$phongwarptexture": "mask",
    "$blendmodulatetexture": "mask",
}

_PARAMETER = re.compile(r'(?im)^\s*"?(\$[a-z0-9_]+)"?\s+(?:"([^"]+)"|([^\s{}]+))')
_BLOCK_COMMENT = re.compile(r"/\*.*?\*/", flags=re.DOTALL)
_LINE_COMMENT = re.compile(r"//.*?$", flags=re.MULTILINE)

# Source distinguishes first-person assets by convention, not metadata.  Keep
# this deliberately narrow: broad matches such as "weapons" would also protect
# world models and NPC-held weapons.
_FIRST_PERSON_PATH = re.compile(
    r"(?:^|/)(?:v_models?|viewmodels?)(?:/|$)|"
    r"(?:^|/)models/weapons/(?:v_|c_)[^/]*|"
    r"(?:^|/)(?:c_arms?|v_arms?|arms|hands)(?:[_./-]|$)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class MaterialReference:
    material_path: str
    parameter: str
    texture_path: str
    role: str


@dataclass(frozen=True)
class MaterialIndex:
    roles: dict[str, set[str]]
    first_person_textures: frozenset[str]


def is_first_person_path(path: str) -> bool:
    normalized = path.strip().replace("\\", "/").lstrip("/").casefold()
    return bool(_FIRST_PERSON_PATH.search(normalized))


def normalize_texture_reference(value: str) -> str | None:
    value = value.strip().replace("\\", "/").lstrip("/")
    if not value or value.startswith("_") or value.startswith("$rt_"):
        return None
    if value.casefold().startswith("materials/"):
        value = value[len("materials/"):]
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or ":" in value:
        return None
    suffix = path.suffix.casefold()
    if suffix not in ("", ".vtf"):
        return None
    if not suffix:
        path = path.with_suffix(".vtf")
    return (PurePosixPath("materials") / path).as_posix().casefold()


def parse_vmt(text: str, material_path: str) -> list[MaterialReference]:
    clean = _LINE_COMMENT.sub("", _BLOCK_COMMENT.sub("", text))
    references: list[MaterialReference] = []
    for match in _PARAMETER.finditer(clean):
        parameter = match.group(1).casefold()
        role = TEXTURE_PARAMETER_ROLES.get(parameter)
        if role is None:
            continue
        normalized = normalize_texture_reference(match.group(2) or match.group(3))
        if normalized is None:
            continue
        references.append(MaterialReference(material_path, parameter, normalized, role))
    return references


def build_role_index(materials: dict[str, str]) -> dict[str, set[str]]:
    return build_material_index(materials).roles


def build_material_index(materials: dict[str, str]) -> MaterialIndex:
    roles: dict[str, set[str]] = defaultdict(set)
    protected: set[str] = set()
    for material_path, text in materials.items():
        for reference in parse_vmt(text, material_path):
            roles[reference.texture_path].add(reference.role)
            if is_first_person_path(material_path):
                protected.add(reference.texture_path)
    return MaterialIndex(dict(roles), frozenset(protected))
