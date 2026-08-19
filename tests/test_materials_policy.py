import unittest

from gmod_vram_optimizer.config import Profile
from gmod_vram_optimizer.materials import build_material_index, build_role_index, is_first_person_path, parse_vmt
from gmod_vram_optimizer.policy import decide_texture
from gmod_vram_optimizer.vtf import VTFHeader
from gmod_vram_optimizer.vtf import FLAG_PROCEDURAL, FLAG_RENDERTARGET


PROFILE = Profile("test", 1024, 2048, 1024, 512, 1024, 1024, True, 60, 45)


class MaterialPolicyTests(unittest.TestCase):
    def test_quoted_vmt_parameters(self) -> None:
        refs = parse_vmt('VertexLitGeneric\n{\n "$basetexture" "models/demo/body_d"\n "$bumpmap" "models/demo/body_n"\n}', "body.vmt")
        self.assertEqual([ref.role for ref in refs], ["diffuse", "normal"])

    def test_normal_map_cap(self) -> None:
        header = VTFHeader(7, 2, 80, 4096, 4096, 0x80, 1, 15, "DXT5", 13)
        decision = decide_texture("materials/models/demo/body_n.vtf", header, PROFILE, {"normal"})
        self.assertTrue(decision.optimize)
        self.assertEqual((decision.target_width, decision.target_height), (1024, 1024))

    def test_ui_is_never_resized(self) -> None:
        header = VTFHeader(7, 2, 80, 4096, 4096, 0, 1, 13, "DXT1", 13)
        decision = decide_texture("materials/vgui/icon.vtf", header, PROFILE, {"diffuse"})
        self.assertFalse(decision.optimize)

    def test_first_person_paths_are_protected(self) -> None:
        for path in (
            "materials/models/weapons/v_rifle/body_d.vtf",
            "materials/models/weapons/c_toolgun/tool_d.vtf",
            "materials/models/v_models/pistol.vtf",
            "materials/models/player/c_arms_citizen.vtf",
            "materials/models/player/hands/skin.vtf",
        ):
            with self.subTest(path=path):
                self.assertTrue(is_first_person_path(path))
        self.assertFalse(is_first_person_path("materials/models/weapons/w_rifle/body_d.vtf"))
        self.assertFalse(is_first_person_path("materials/models/characters/soldier/body_d.vtf"))

    def test_vmt_reference_protects_shared_first_person_texture(self) -> None:
        index = build_material_index({
            "materials/models/weapons/v_rifle/body.vmt": '$basetexture "models/shared/rifle_d"',
            "materials/models/weapons/w_rifle/body.vmt": '$basetexture "models/shared/rifle_d"',
        })
        self.assertIn("materials/models/shared/rifle_d.vtf", index.first_person_textures)
        self.assertEqual(index.roles["materials/models/shared/rifle_d.vtf"], {"diffuse"})

    def test_unknown_texture_is_conservatively_skipped(self) -> None:
        header = VTFHeader(7, 2, 80, 4096, 4096, 0, 1, 13, "DXT1", 13)
        decision = decide_texture("materials/models/demo/mystery.vtf", header, PROFILE)
        self.assertFalse(decision.optimize)
        self.assertEqual(decision.role, "unknown")

    def test_small_mask_is_not_needlessly_reencoded(self) -> None:
        header = VTFHeader(7, 2, 80, 1024, 1024, 0, 1, 13, "DXT1", 11)
        decision = decide_texture("materials/models/demo/body_e.vtf", header, PROFILE, {"mask"})
        self.assertFalse(decision.optimize)

    def test_world_weapon_remains_eligible(self) -> None:
        header = VTFHeader(7, 2, 80, 4096, 4096, 0, 1, 15, "DXT5", 13)
        decision = decide_texture("materials/models/weapons/w_rifle/body_d.vtf", header, PROFILE, {"diffuse"})
        self.assertTrue(decision.optimize)
        self.assertEqual((decision.target_width, decision.target_height), (1024, 1024))

    def test_important_character_diffuse_keeps_2048(self) -> None:
        header = VTFHeader(7, 2, 80, 4096, 2048, 0, 1, 15, "DXT5", 13)
        decision = decide_texture("materials/models/characters/demo/body_d.vtf", header, PROFILE, {"diffuse"})
        self.assertEqual((decision.target_width, decision.target_height), (2048, 1024))

    def test_special_and_animated_textures_are_skipped(self) -> None:
        cases = (
            VTFHeader(7, 2, 80, 4096, 4096, FLAG_PROCEDURAL, 1, 15, "DXT5", 13),
            VTFHeader(7, 2, 80, 4096, 4096, FLAG_RENDERTARGET, 1, 15, "DXT5", 13),
            VTFHeader(7, 2, 80, 4096, 4096, 0, 2, 15, "DXT5", 13),
            VTFHeader(7, 2, 80, 4096, 4096, 0, 1, 24, "RGBA16161616F", 13),
        )
        for header in cases:
            with self.subTest(header=header):
                self.assertFalse(decide_texture("materials/models/demo/body_d.vtf", header, PROFILE, {"diffuse"}).optimize)

    def test_texture_at_cap_is_not_reencoded(self) -> None:
        header = VTFHeader(7, 2, 80, 2048, 1024, 0, 1, 15, "DXT5", 12)
        decision = decide_texture("materials/models/characters/demo/body_d.vtf", header, PROFILE, {"diffuse"})
        self.assertFalse(decision.optimize)


if __name__ == "__main__":
    unittest.main()
