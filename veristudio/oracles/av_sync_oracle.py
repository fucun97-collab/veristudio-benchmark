"""End-to-end A/V synchronization oracle aligning BOTH visual ROI transitions and isolated
dry-stem acoustic onsets against an immutable timeline cue manifest.

Eliminates the audio-only blind spot (where delayed video passes audio-to-manifest checks)
and replaces median error with p95 |offset| <= 16.7 ms (+/- 0.5 frame at 30 fps).
"""
from __future__ import annotations

from typing import Any, Sequence
import numpy as np


def detect_visual_roi_transitions(
    frames_rgba: Sequence[np.ndarray],
    fps: float,
    roi: tuple[int, int, int, int],
    min_delta_lsb: float = 15.0,
    min_separation_s: float = 0.15,
) -> list[float]:
    """Detect timestamps (seconds) of crisp visual state transitions inside a target ROI."""
    x0, y0, x1, y1 = roi
    if len(frames_rgba) < 2:
        return []
    deltas = []
    for i in range(1, len(frames_rgba)):
        a = frames_rgba[i - 1][y0:y1, x0:x1, :3].astype(np.float64)
        b = frames_rgba[i][y0:y1, x0:x1, :3].astype(np.float64)
        deltas.append(float(np.abs(b - a).mean()))
    deltas_arr = np.asarray(deltas)
    events: list[float] = []
    min_sep_frames = max(1, int(round(min_separation_s * fps)))
    last_idx = -min_sep_frames - 1
    for idx, val in enumerate(deltas_arr):
        frame_idx = idx + 1
        if val >= min_delta_lsb and (frame_idx - last_idx) >= min_sep_frames:
            events.append(frame_idx / fps)
            last_idx = frame_idx
    return events


def detect_dry_stem_onsets(
    dry_stem: np.ndarray,
    sr: int,
    hop_ms: float = 2.0,
    threshold_ratio: float = 0.25,
    min_separation_s: float = 0.15,
) -> list[float]:
    """Detect transient onset timestamps (seconds) on an isolated dry WAV stem."""
    mono = dry_stem.mean(axis=1) if dry_stem.ndim == 2 else dry_stem.astype(np.float64)
    hop = max(1, int(round(sr * hop_ms / 1000.0)))
    n_hops = len(mono) // hop
    if n_hops < 2:
        return []
    rms = np.sqrt(np.mean(mono[: n_hops * hop].reshape(n_hops, hop) ** 2, axis=1))
    peak = float(rms.max())
    if peak < 1e-6:
        return []

    thresh = peak * threshold_ratio
    min_sep_hops = max(1, int(round(min_separation_s / (hop / sr))))
    onsets: list[float] = []
    last_h = -min_sep_hops - 1
    for h in range(1, n_hops):
        if rms[h] >= thresh and rms[h - 1] < thresh and (h - last_h) >= min_sep_hops:
            onsets.append((h * hop) / sr)
            last_h = h
    return onsets


def _match_events_ms(expected_s: Sequence[float], detected_s: Sequence[float], max_window_ms: float = 250.0) -> tuple[list[float], int]:
    """Greedy nearest-neighbor matching returning absolute errors (ms) and missing count."""
    used = set()
    errors_ms: list[float] = []
    missing = 0
    for exp in expected_s:
        best_j = None
        best_err = float("inf")
        for j, det in enumerate(detected_s):
            if j in used:
                continue
            err = abs(det - exp) * 1000.0
            if err < best_err:
                best_err = err
                best_j = j
        if best_j is not None and best_err <= max_window_ms:
            used.add(best_j)
            errors_ms.append(best_err)
        else:
            missing += 1
    return errors_ms, missing


def verify_end_to_end_av_sync(
    cue_timestamps_s: Sequence[float],
    frames_rgba: Sequence[np.ndarray],
    fps: float,
    visual_roi: tuple[int, int, int, int],
    dry_stem: np.ndarray,
    sr: int,
    max_p95_offset_ms: float = 16.7,
) -> dict[str, Any]:
    """Align BOTH visual ROI transitions and dry-stem audio onsets against cue manifest."""
    if not cue_timestamps_s:
        return {"passed": False, "error": "Empty cue manifest"}

    vis_events = detect_visual_roi_transitions(frames_rgba, fps=fps, roi=visual_roi)
    aud_events = detect_dry_stem_onsets(dry_stem, sr=sr)

    vis_errs, vis_missing = _match_events_ms(cue_timestamps_s, vis_events)
    aud_errs, aud_missing = _match_events_ms(cue_timestamps_s, aud_events)

    # Also compute direct visual-to-audio paired offset for matched cues
    av_errs, av_missing = _match_events_ms(vis_events, aud_events)

    vis_p95 = float(np.percentile(vis_errs, 95)) if vis_errs else float("inf")
    aud_p95 = float(np.percentile(aud_errs, 95)) if aud_errs else float("inf")
    av_p95 = float(np.percentile(av_errs, 95)) if av_errs else float("inf")

    checks = {
        "zero_missing_visual_cues": vis_missing == 0,
        "zero_missing_audio_cues": aud_missing == 0,
        "visual_p95_within_bound": vis_p95 <= max_p95_offset_ms,
        "audio_p95_within_bound": aud_p95 <= max_p95_offset_ms,
        "av_p95_within_bound": av_p95 <= max_p95_offset_ms,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "metrics": {
            "expected_cues": len(cue_timestamps_s),
            "detected_visual_cues": len(vis_events),
            "detected_audio_cues": len(aud_events),
            "visual_missing": vis_missing,
            "audio_missing": aud_missing,
            "visual_p95_ms": None if np.isinf(vis_p95) else round(vis_p95, 3),
            "audio_p95_ms": None if np.isinf(aud_p95) else round(aud_p95, 3),
            "av_p95_ms": None if np.isinf(av_p95) else round(av_p95, 3),
            "threshold_ms": max_p95_offset_ms,
        },
    }
