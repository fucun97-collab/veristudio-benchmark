"""Unit tests for parameterized 16x10 Phase-0 task generator and zero-leakage Arm A coarse tickets."""
import re
import unittest

from veristudio.tasks.generator import build_arm_a_coarse_ticket, generate_phase0_suite


class TestTaskGenerator(unittest.TestCase):
    def test_suite_hierarchy_and_determinism(self) -> None:
        s1 = generate_phase0_suite(specs_per_archetype=4, seed=20261223)
        s2 = generate_phase0_suite(specs_per_archetype=4, seed=20261223)
        self.assertEqual(s1, s2)
        self.assertEqual(s1["archetype_count"], 4)
        self.assertEqual(s1["base_spec_count"], 16)
        self.assertEqual(s1["mutations_per_spec"], 10)
        self.assertEqual(s1["total_graded_edit_checks"], 160)
        self.assertEqual(s1["reporting_unit"], "archetype_clustered")

    def test_arm_a_coarse_ticket_leaks_zero_scalar_metrics(self) -> None:
        ticket = build_arm_a_coarse_ticket(["visual_invariance_fail", "av_sync_fail", "loudness_fail"])
        self.assertIn("Director review notes:", ticket)
        # Must never leak pixel coordinates, ms offsets, dBFS, or LUFS numbers
        self.assertIsNone(re.search(r"\d+\s*(ms|px|dB|LUFS|Hz)", ticket, re.IGNORECASE))


if __name__ == "__main__":
    unittest.main()
