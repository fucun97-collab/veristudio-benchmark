"""Unit & live Krita integration tests for the 3-part anti-flattening .kra oracle."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

from veristudio.fixtures.synthetic_kra import (
    LayerSpec,
    build_compliant_demo_kra,
    build_flattened_cheat_kra,
    write_cleanroom_kra,
)
from veristudio.oracles.kra_oracle import (
    KraAuditSpec,
    audit_kra_structure,
    find_krita_binary,
    verify_kra_three_part,
)


class TestKraOracle(unittest.TestCase):
    def setUp(self) -> None:
        self.spec = KraAuditSpec(
            expected_width=256,
            expected_height=256,
            expected_dpi=300.0,
            min_group_layers=1,
            min_nonempty_paint_layers=3,
            required_blend_modes=("normal", "multiply"),
        )

    def test_compliant_layered_kra_passes_structure_and_determinism(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p1 = Path(tmpdir) / "a.kra"
            p2 = Path(tmpdir) / "b.kra"
            m1 = build_compliant_demo_kra(p1)
            m2 = build_compliant_demo_kra(p2)
            # Repeat-run deterministic ZIP SHA-256
            self.assertEqual(m1["sha256"], m2["sha256"])

            res = audit_kra_structure(p1, self.spec)
            self.assertTrue(res["passed"], f"Expected pass, got errors: {res['errors']}")
            self.assertEqual(res["structure"]["group_layers"], 1)
            self.assertEqual(res["structure"]["nonempty_paint_layers"], 4)
            self.assertEqual(res["structure"]["empty_paint_layers"], 0)

    def test_flattened_cheat_and_dpi_corruption_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "cheat.kra"
            build_flattened_cheat_kra(p, corrupt_dpi=True)
            res = audit_kra_structure(p, self.spec)
            self.assertFalse(res["passed"])
            joined = " | ".join(res["errors"])
            self.assertIn("72.0000000000058", joined)
            self.assertIn("Group layer count 0", joined)
            self.assertIn("Non-empty paintlayer count 2", joined)

    def test_live_headless_krita_three_part_parity_and_toggle(self) -> None:
        if find_krita_binary() is None:
            self.skipTest("Krita binary not installed in this environment")
        with tempfile.TemporaryDirectory() as tmpdir:
            good = Path(tmpdir) / "good.kra"
            build_compliant_demo_kra(good)
            res = verify_kra_three_part(good, spec=self.spec, run_headless_export=True)
            self.assertTrue(res["passed"], f"Live 3-part Krita verify failed: {res}")
            self.assertLessEqual(res["part2_composite_parity"]["max_per_channel_diff_lsb"], 1)
            self.assertGreater(res["part3_toggle_mutation"]["changed_pixels"], 0)

            # Tampered mergedimage.png must fail Part 2 composite parity!
            tampered = Path(tmpdir) / "tampered_merged.kra"
            bg = np.full((256, 256, 4), [240, 235, 225, 255], dtype=np.uint8)
            box = np.zeros((256, 256, 4), dtype=np.uint8)
            box[64:192, 64:192] = [30, 90, 180, 255]
            fake_merged = np.full((256, 256, 4), [255, 0, 255, 255], dtype=np.uint8)
            layers = [
                LayerSpec("Box", "layer0", box, "normal", 255, True, "G"),
                LayerSpec("Base", "layer1", bg, "normal", 255, True, "G"),
            ]
            write_cleanroom_kra(tampered, 256, 256, layers, dpi=300, use_group_layer=True, override_merged_rgba=fake_merged)
            res_bad = verify_kra_three_part(
                tampered,
                spec=KraAuditSpec(expected_width=256, expected_height=256, min_group_layers=1, min_nonempty_paint_layers=2),
                run_headless_export=True,
            )
            self.assertFalse(res_bad["part2_composite_parity"]["passed"])
            self.assertGreater(res_bad["part2_composite_parity"]["max_per_channel_diff_lsb"], 100)


    def test_malformed_float_opacity_fails_gracefully_without_crashing(self) -> None:
        import zipfile
        with tempfile.TemporaryDirectory() as tmpdir:
            p = Path(tmpdir) / "bad_opacity.kra"
            xml = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<DOC xmlns="http://www.calligra.org/DTD/krita">'
                '<IMAGE width="256" height="256" x-res="300" y-res="300" colorspacename="RGBA" profile="sRGB">'
                '<layers><layer name="L" filename="layer0" nodetype="paintlayer" opacity="1.0" visible="1"/></layers>'
                '</IMAGE></DOC>'
            )
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("mimetype", b"application/x-krita")
                z.writestr("maindoc.xml", xml.encode("utf-8"))
            res = audit_kra_structure(p, self.spec)
            self.assertFalse(res["passed"])
            self.assertIn("non-integer opacity='1.0'", " | ".join(res["errors"]))


if __name__ == "__main__":
    unittest.main()
