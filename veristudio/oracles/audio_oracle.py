"""Decoupled dry-stem peak residual, EBU R128 master loudness, and DSP filter oracles.

Separates pre-mastering float32 dry-stem peak residual (<= -80 dBFS, catching single-sample
pops/clicks that RMS hides) from post-mastering master-bus EBU R128 loudness (-16 LUFS / -1.5 dBTP).
"""
from __future__ import annotations

import math
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any
import wave

import numpy as np


def find_ffmpeg_binary(explicit: str | None = None) -> str | None:
    candidates = [
        explicit,
        os.environ.get("FFMPEG_BIN"),
        shutil.which("ffmpeg"),
        r"D:\ffmpeg\ffmpeg.exe",
        "/usr/bin/ffmpeg",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return cand
    return None


def load_wav_float32(wav_path: str | Path) -> tuple[np.ndarray, int]:
    """Read PCM16/PCM24/float32 WAV into normalized float32 array of shape (N, C)."""
    wav_path = Path(wav_path)
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        ch = wf.getnchannels()
        sw = wf.getsampwidth()
        n = wf.getnframes()
        raw = wf.readframes(n)
    if sw == 2:
        arr = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sw == 4:
        arr = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported WAV sample width: {sw} bytes")
    return arr.reshape(-1, ch), sr


def verify_dry_stem_peak_residual(
    baseline_stem: np.ndarray | str | Path,
    mutated_stem: np.ndarray | str | Path,
    max_peak_residual_dbfs: float = -80.0,
) -> dict[str, Any]:
    """Check pre-mastering isolated dry stem peak residual <= -80 dBFS + zero NaN/Inf/clipping."""
    a = load_wav_float32(baseline_stem)[0] if not isinstance(baseline_stem, np.ndarray) else baseline_stem.astype(np.float32)
    b = load_wav_float32(mutated_stem)[0] if not isinstance(mutated_stem, np.ndarray) else mutated_stem.astype(np.float32)

    if a.shape != b.shape:
        return {"passed": False, "error": f"Stem shape mismatch: {a.shape} vs {b.shape}"}

    finite_ok = bool(np.all(np.isfinite(b)))
    clipped_samples = int(np.sum(np.abs(b) >= 0.9999)) if finite_ok else -1
    diff = np.abs(a - b)
    peak_diff = float(diff.max()) if diff.size > 0 else 0.0
    peak_dbfs = -math.inf if peak_diff == 0.0 else float(20.0 * math.log10(peak_diff))

    passed = finite_ok and clipped_samples == 0 and peak_dbfs <= max_peak_residual_dbfs
    return {
        "passed": passed,
        "finite_ok": finite_ok,
        "clipped_samples": clipped_samples,
        "peak_residual_linear": peak_diff,
        "peak_residual_dbfs": "-inf" if math.isinf(peak_dbfs) else round(peak_dbfs, 3),
        "threshold_dbfs": max_peak_residual_dbfs,
    }


def verify_ebur128_loudness(
    audio_path: str | Path,
    target_lufs: float = -16.0,
    lufs_tolerance: float = 0.5,
    max_true_peak_dbtp: float = -1.5,
    ffmpeg_bin: str | None = None,
) -> dict[str, Any]:
    """Verify post-mastering EBU R128 integrated loudness and true peak via FFmpeg."""
    exe = find_ffmpeg_binary(ffmpeg_bin)
    if exe is None:
        return {"passed": None, "skipped": True, "reason": "ffmpeg binary not found"}

    cmd = [
        exe, "-hide_banner", "-nostats",
        "-i", str(audio_path),
        "-af", "ebur128=peak=true",
        "-f", "null", "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    stderr = proc.stderr or ""
    # Parse Summary section at end of ebur128 stderr
    summary_idx = stderr.rfind("Summary:")
    summary = stderr[summary_idx:] if summary_idx != -1 else stderr

    i_match = re.search(r"I:\s*([-\d.]+)\s*LUFS", summary)
    tp_match = re.search(r"Peak:\s*([-\d.]+)\s*dBFS", summary)
    if not i_match or not tp_match:
        return {"passed": False, "error": "Could not parse ebur128 summary", "stderr_tail": stderr[-400:]}

    integrated_lufs = float(i_match.group(1))
    true_peak_dbtp = float(tp_match.group(1))
    lufs_ok = abs(integrated_lufs - target_lufs) <= lufs_tolerance
    tp_ok = true_peak_dbtp <= max_true_peak_dbtp
    return {
        "passed": lufs_ok and tp_ok,
        "integrated_lufs": integrated_lufs,
        "true_peak_dbtp": true_peak_dbtp,
        "checks": {"lufs_ok": lufs_ok, "true_peak_ok": tp_ok},
        "targets": {
            "lufs_range": [target_lufs - lufs_tolerance, target_lufs + lufs_tolerance],
            "max_true_peak_dbtp": max_true_peak_dbtp,
        },
    }


def verify_butterworth_stopband(
    dry_signal: np.ndarray,
    filtered_signal: np.ndarray,
    sr: int,
    cutoff_hz: float,
    order: int = 2,
    max_stopband_error_db: float = 2.0,
) -> dict[str, Any]:
    """Verify empirical FFT magnitude ratio against analytical Butterworth low-pass response.

    Replaces subjective audio-quality descriptors with an exact frequency-domain check:
    H(f) = 1 / sqrt(1 + (f / cutoff_hz)^(2 * order)).
    """
    x = dry_signal.mean(axis=1) if dry_signal.ndim == 2 else dry_signal.astype(np.float64)
    y = filtered_signal.mean(axis=1) if filtered_signal.ndim == 2 else filtered_signal.astype(np.float64)
    if x.shape != y.shape:
        return {"passed": False, "error": f"Signal shape mismatch: {x.shape} vs {y.shape}"}

    freqs = np.fft.rfftfreq(len(x), d=1.0 / sr)
    mag_x = np.abs(np.fft.rfft(x))
    mag_y = np.abs(np.fft.rfft(y))

    # Evaluate across stopband bins [1.5*fc, 4.0*fc] where dry energy is non-negligible
    mask = (freqs >= cutoff_hz * 1.5) & (freqs <= min(cutoff_hz * 4.0, sr * 0.45)) & (mag_x > mag_x.max() * 1e-3)
    if not np.any(mask):
        return {"passed": False, "error": "Insufficient dry-signal excitation in stopband"}

    empirical_db = 20.0 * np.log10(np.maximum(mag_y[mask], 1e-12) / mag_x[mask])
    analytical_mag = 1.0 / np.sqrt(1.0 + (freqs[mask] / cutoff_hz) ** (2 * order))
    analytical_db = 20.0 * np.log10(np.maximum(analytical_mag, 1e-12))
    err_db = np.abs(empirical_db - analytical_db)
    median_err_db = float(np.median(err_db))
    p95_err_db = float(np.percentile(err_db, 95))

    return {
        "passed": p95_err_db <= max_stopband_error_db,
        "median_stopband_err_db": round(median_err_db, 4),
        "p95_stopband_err_db": round(p95_err_db, 4),
        "threshold_db": max_stopband_error_db,
        "bins_checked": int(mask.sum()),
    }
