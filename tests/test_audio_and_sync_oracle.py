"""Unit & live FFmpeg tests for dry-stem peak residual, EBU R128 loudness, Butterworth stopband, and A/V sync."""
from pathlib import Path
import tempfile
import unittest
import wave

import numpy as np

from veristudio.oracles.audio_oracle import (
    find_ffmpeg_binary,
    verify_butterworth_stopband,
    verify_dry_stem_peak_residual,
    verify_ebur128_loudness,
)
from veristudio.oracles.av_sync_oracle import verify_end_to_end_av_sync


def _write_pcm16_wav(path: Path, stereo_f32: np.ndarray, sr: int = 48000) -> None:
    clipped = np.clip(stereo_f32, -1.0, 1.0)
    pcm = np.rint(clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class TestAudioAndSyncOracle(unittest.TestCase):
    def test_dry_stem_peak_residual_catches_single_sample_pop(self) -> None:
        sr = 48000
        t = np.arange(sr * 2) / sr
        stem_a = np.stack([0.2 * np.sin(2 * np.pi * 440 * t)] * 2, axis=-1).astype(np.float32)
        self.assertTrue(verify_dry_stem_peak_residual(stem_a, stem_a.copy())["passed"])

        # Inject a single-sample pop (-40 dBFS = 0.01 linear): RMS barely changes, peak catches it!
        stem_pop = stem_a.copy()
        stem_pop[12345, 0] += 0.01
        res = verify_dry_stem_peak_residual(stem_a, stem_pop, max_peak_residual_dbfs=-80.0)
        self.assertFalse(res["passed"])
        self.assertGreater(res["peak_residual_dbfs"], -45.0)

    def test_butterworth_analytical_stopband_verification(self) -> None:
        sr = 48000
        rng = np.random.default_rng(42)
        dry = rng.standard_normal((sr * 2, 2)).astype(np.float64) * 0.2
        fc = 600.0
        order = 2
        freqs = np.fft.rfftfreq(len(dry), d=1.0 / sr)
        h_resp = 1.0 / np.sqrt(1.0 + (freqs / fc) ** (2 * order))
        filt = np.zeros_like(dry)
        for ch in range(2):
            filt[:, ch] = np.fft.irfft(np.fft.rfft(dry[:, ch]) * h_resp, n=len(dry))

        res_ok = verify_butterworth_stopband(dry, filt, sr=sr, cutoff_hz=fc, order=order)
        self.assertTrue(res_ok["passed"], f"Expected Butterworth match: {res_ok}")
        # Unfiltered dry signal must fail stopband check
        res_bad = verify_butterworth_stopband(dry, dry, sr=sr, cutoff_hz=fc, order=order)
        self.assertFalse(res_bad["passed"])

    def test_live_ffmpeg_ebur128_loudness_check(self) -> None:
        if find_ffmpeg_binary() is None:
            self.skipTest("FFmpeg not installed")
        sr = 48000
        t = np.arange(sr * 4) / sr
        # 1 kHz stereo sine calibrated near -16 LUFS (0.1585 amplitude -> ~ -16.0 LUFS / -16 dBTP)
        sig = np.stack([0.16 * np.sin(2 * np.pi * 1000.0 * t)] * 2, axis=-1).astype(np.float32)
        with tempfile.TemporaryDirectory() as tmpdir:
            wav_p = Path(tmpdir) / "master_16lufs.wav"
            _write_pcm16_wav(wav_p, sig, sr=sr)
            res = verify_ebur128_loudness(wav_p, target_lufs=-16.0, lufs_tolerance=0.8, max_true_peak_dbtp=-1.5)
            self.assertTrue(res["passed"], f"Expected EBU R128 pass: {res}")

    def test_end_to_end_av_sync_catches_video_only_lag(self) -> None:
        fps = 30.0
        sr = 48000
        dur_s = 3.0
        cues = [0.5, 1.5, 2.5]

        def make_frames(video_delay_s: float = 0.0):
            n_frames = int(dur_s * fps)
            frames = []
            state = 0
            for fi in range(n_frames):
                t = fi / fps
                for c in cues:
                    if abs(t - (c + video_delay_s)) < (0.5 / fps):
                        state = 255 - state
                arr = np.full((64, 64, 4), [state, state, state, 255], dtype=np.uint8)
                frames.append(arr)
            return frames

        # Build isolated dry audio impulses exactly on cue timestamps
        dry_audio = np.zeros((int(dur_s * sr), 2), dtype=np.float32)
        for c in cues:
            s0 = int(round(c * sr))
            dry_audio[s0 : s0 + 400, :] = 0.7

        ok_res = verify_end_to_end_av_sync(cues, make_frames(0.0), fps=fps, visual_roi=(0, 0, 64, 64), dry_stem=dry_audio, sr=sr)
        self.assertTrue(ok_res["passed"], f"Expected synced A/V pass: {ok_res}")

        # Video delayed by 150 ms while audio stays locked to manifest -> MUST FAIL!
        lag_res = verify_end_to_end_av_sync(cues, make_frames(0.15), fps=fps, visual_roi=(0, 0, 64, 64), dry_stem=dry_audio, sr=sr)
        self.assertFalse(lag_res["passed"])
        self.assertFalse(lag_res["checks"]["visual_p95_within_bound"])


if __name__ == "__main__":
    unittest.main()
