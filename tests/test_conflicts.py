from __future__ import annotations

import unittest
from types import SimpleNamespace

from gmod_vram_optimizer.service import _compatible_texture_owners


class FakeArchive:
    def __init__(self, payload: bytes):
        self.payload = payload

    def read_entry(self, entry) -> bytes:
        return self.payload


def make_plan(source_id: str, payload: bytes, *, crc: int = 10, width: int = 1024):
    entry = SimpleNamespace(path="materials/shared.vtf", size=len(payload), crc=crc)
    decision = SimpleNamespace(
        optimize=True,
        target_width=width,
        target_height=width,
        preserve_no_mips=False,
    )
    header = SimpleNamespace(high_format="DXT5", flags=0, major=7, minor=5)
    texture = SimpleNamespace(entry=entry, decision=decision, header=header)
    return SimpleNamespace(
        source=SimpleNamespace(source_id=source_id),
        archive=FakeArchive(payload),
        textures=(texture,),
    )


class ConflictCompatibilityTests(unittest.TestCase):
    def test_identical_content_and_decision_are_shareable(self) -> None:
        plans = {source_id: make_plan(source_id, b"same") for source_id in ("a", "b")}

        result = _compatible_texture_owners("materials/shared.vtf", {"a", "b"}, plans.get)

        self.assertIsNotNone(result)
        self.assertEqual(result[0], {"a", "b"})

    def test_different_content_is_not_shareable_even_with_same_path(self) -> None:
        plans = {
            "a": make_plan("a", b"left", crc=10),
            "b": make_plan("b", b"rght", crc=10),
        }

        self.assertIsNone(_compatible_texture_owners("materials/shared.vtf", {"a", "b"}, plans.get))

    def test_different_target_decision_is_not_shareable(self) -> None:
        plans = {
            "a": make_plan("a", b"same", width=1024),
            "b": make_plan("b", b"same", width=512),
        }

        self.assertIsNone(_compatible_texture_owners("materials/shared.vtf", {"a", "b"}, plans.get))


if __name__ == "__main__":
    unittest.main()
