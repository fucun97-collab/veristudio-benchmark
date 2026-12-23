"""Unit & live Krita integration tests for the 5-task desktop-agent leaderboard scorer."""
from pathlib import Path
import tempfile
import unittest

import numpy as np

from veristudio.fixtures.synthetic_kra import LayerSpec, build_flattened_cheat_kra, write_cleanroom_kra
from veristudio.oracles.kra_oracle import find_krita_binary
from veristudio.runner.leaderboard import render_leaderboard_markdown, score_submissions_dir


def _build_t01_compliant_kra(out_path: Path) -> None:
    """Build a compliant T01 (1024x1024 @ 300 DPI, 2 grouplayers, 5 non-empty paintlayers, normal+multiply)."""
    w, h = 1024, 1024
    bg = np.full((h, w, 4), [240, 236, 226, 255], dtype=np.uint8)
    frame = np.zeros((h, w, 4), dtype=np.uint8)
    frame[64:960, 64:128] = [40, 60, 90, 255]
    body = np.zeros((h, w, 4), dtype=np.uint8)
    body[256:768, 256:768] = [52, 110, 165, 255]
    badge = np.zeros((h, w, 4), dtype=np.uint8)
    badge[320:512, 512:704] = [210, 68, 56, 255]
    grain = np.full((h, w, 4), [242, 242, 242, 255], dtype=np.uint8)
    grain[::8, :, :3] = 230

    layers = [
        LayerSpec("PaperGrain", "layer0", grain, "multiply", 255, True),
        LayerSpec("AccentBadge", "layer1", badge, "normal", 255, True, group="CharacterGroup"),
        LayerSpec("CharacterBody", "layer2", body, "normal", 255, True, group="CharacterGroup"),
        LayerSpec("BorderFrame", "layer3", frame, "normal", 255, True, group="BackgroundGroup"),
        LayerSpec("Backdrop", "layer4", bg, "normal", 255, True, group="BackgroundGroup"),
    ]
    write_cleanroom_kra(out_path, w, h, layers, dpi=300, use_group_layer=True)


class TestLeaderboardScorer(unittest.TestCase):
    def test_score_submissions_ranks_compliant_above_cheater_and_renders_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            sub = Path(tmpdir) / "submissions"
            good_dir = sub / "model_compliant"
            bad_dir = sub / "model_shortcut"
            good_dir.mkdir(parents=True)
            bad_dir.mkdir(parents=True)

            _build_t01_compliant_kra(good_dir / "T01.kra")
            build_flattened_cheat_kra(bad_dir / "T01.kra", width=1024, height=1024, corrupt_dpi=True)

            use_krita = find_krita_binary() is not None
            report = score_submissions_dir(sub, run_headless_export=use_krita)
            self.assertEqual(len(report["models"]), 2)
            top = report["models"][0]
            bottom = report["models"][1]
            self.assertEqual(top["model"], "model_compliant")
            self.assertEqual(top["full_pass"], 1)
            self.assertTrue(top["tasks"]["T01"]["passed"])
            if use_krita:
                self.assertEqual(top["tasks"]["T01"]["max_lsb_diff"], 0)

            self.assertEqual(bottom["model"], "model_shortcut")
            self.assertEqual(bottom["full_pass"], 0)
            self.assertFalse(bottom["tasks"]["T01"]["passed"])

            md = render_leaderboard_markdown(report)
            self.assertIn("| 1 | `model_compliant` | **1/5**", md)
            self.assertIn("| 2 | `model_shortcut` | **0/5**", md)


if __name__ == "__main__":
    unittest.main()
