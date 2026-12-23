"""Unit tests for Phase-0 16x10 calibration runner and OpenWeightAdapter attachment caps."""
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np
from PIL import Image

from veristudio.runner.open_weight_adapter import OpenWeightAdapter, OpenWeightClientConfig
from veristudio.runner.phase0_harness import run_phase0_calibration


class TestRunnerAndCalibration(unittest.TestCase):
    def test_phase0_16x10_calibration_golden_passes_and_cheater_rejected(self) -> None:
        report = run_phase0_calibration(specs_per_archetype=4, seed=20261223)
        self.assertEqual(report["suite_summary"]["base_spec_count"], 16)
        self.assertEqual(report["suite_summary"]["total_graded_edit_checks"], 160)

        golden = report["profiles"]["golden_reference"]
        cheater = report["profiles"]["shortcut_cheater"]
        self.assertEqual(golden["base_passed"], 16)
        self.assertEqual(golden["mutation_passed"], 160)
        self.assertTrue(golden["under_25s_inner_loop_sla"])

        self.assertEqual(cheater["base_passed"], 0)
        self.assertEqual(cheater["mutation_passed"], 0)

        osc = report["oscillation_tracker_check"]
        self.assertEqual(osc["regressions_detected"], 1)
        self.assertGreater(osc["regression_oscillation_rate"], 0.0)

    def test_open_weight_adapter_enforces_frame_and_audio_caps(self) -> None:
        adapter = OpenWeightAdapter(OpenWeightClientConfig(base_url="http://127.0.0.1:11434/v1", model="test"))
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            imgs = []
            for i in range(5):
                p = tmp / f"f{i}.png"
                Image.fromarray(np.zeros((16, 16, 4), dtype=np.uint8)).save(p)
                imgs.append(p)

            # Arm B accepts <= 4 frames, rejects 5
            msgs_ok = adapter.build_messages("sys", "hi", arm="B", frame_paths=imgs[:4])
            self.assertEqual(len(msgs_ok[1]["content"]), 5)
            with self.assertRaises(ValueError):
                adapter.build_messages("sys", "hi", arm="B", frame_paths=imgs)

            # Arm C rejects > 10.0 s audio
            wav_long = tmp / "long.wav"
            with wave.open(str(wav_long), "wb") as wf:
                wf.setnchannels(1); wf.setsampwidth(2); wf.setframerate(48000)
                wf.writeframes(np.zeros(48000 * 11, dtype=np.int16).tobytes())
            with self.assertRaises(ValueError):
                adapter.build_messages("sys", "hi", arm="C", audio_paths=[wav_long])


if __name__ == "__main__":
    unittest.main()
