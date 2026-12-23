"""Unit tests for pre-encode lossless visual invariance, localized halo catch, and stage monotonicity."""
import unittest
import numpy as np

from veristudio.oracles.visual_oracle import (
    VisualInvarianceThresholds,
    verify_monotonic_stage_coverage,
    verify_preencode_invariance,
    verify_static_region_mad_zero,
)


class TestVisualOracle(unittest.TestCase):
    def test_clean_localized_edit_passes_causal_and_invariance(self) -> None:
        h, w = 240, 320
        base = np.full((h, w, 4), [220, 225, 230, 255], dtype=np.uint8)
        mut = base.copy()
        mask = np.zeros((h, w), dtype=bool)
        mask[80:140, 100:180] = True
        mut[mask] = [40, 120, 200, 255]

        res = verify_preencode_invariance(base, mut, mask)
        self.assertTrue(res["passed"], f"Expected pass: {res}")
        self.assertGreater(res["metrics"]["causal_mae_inside_lsb"], 50.0)
        self.assertEqual(res["metrics"]["untouched_mae_lsb"], 0.0)

    def test_noop_stub_fails_causal_delta(self) -> None:
        base = np.full((128, 128, 4), [100, 120, 140, 255], dtype=np.uint8)
        mask = np.zeros((128, 128), dtype=bool)
        mask[20:60, 20:60] = True
        res = verify_preencode_invariance(base, base.copy(), mask)
        self.assertFalse(res["passed"])
        self.assertFalse(res["checks"]["causal_delta_inside"])

    def test_localized_30x30_halo_caught_by_p999_even_when_global_ssim_is_high(self) -> None:
        # 720p frame with a sharp 30x30 artifact outside mask (900 / 921,600 ~ 0.1% pixels)
        h, w = 720, 1280
        rng = np.random.default_rng(7)
        base = rng.integers(80, 180, size=(h, w, 4), dtype=np.uint8)
        base[..., 3] = 255
        mut = base.copy()
        mask = np.zeros((h, w), dtype=bool)
        mask[100:200, 100:200] = True
        mut[mask] = [250, 50, 50, 255]
        # Inject sharp 36x36 misplaced cursor/halo outside the target mask (~0.14% of untouched pixels)
        mut[500:536, 900:936, :3] = 255

        res = verify_preencode_invariance(base, mut, mask, VisualInvarianceThresholds())
        self.assertFalse(res["passed"])
        self.assertFalse(res["checks"]["untouched_p999"])
        self.assertGreater(res["metrics"]["untouched_p999_lsb"], 2.0)

    def test_static_mad_and_monotonic_stage_coverage(self) -> None:
        paper = np.full((64, 64, 4), [245, 240, 230, 255], dtype=np.uint8)
        s1 = paper.copy(); s1[10:20, 10:20, :3] = 100
        s2 = s1.copy(); s2[10:35, 10:35, :3] = 80
        s3 = s2.copy(); s3[10:50, 10:50, :3] = 50
        self.assertTrue(verify_monotonic_stage_coverage([s1, s2, s3], paper)["passed"])
        self.assertFalse(verify_monotonic_stage_coverage([s1, s3, s2], paper)["passed"])
        self.assertTrue(verify_static_region_mad_zero([s1, s2, s3], (52, 52, 64, 64))["passed"])


if __name__ == "__main__":
    unittest.main()
