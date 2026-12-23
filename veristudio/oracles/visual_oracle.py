"""Pre-encode lossless RGBA visual invariance, causal delta, and determinism oracles.

Crucially operates on pre-encode lossless RGBA/PNG buffers (never lossy H.264/MP4 frames)
to avoid inter-frame macroblock bleed invalidating untouched-region invariance.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import io
from pathlib import Path
from typing import Iterable, Sequence
import zipfile

import numpy as np
from PIL import Image


@dataclass
class VisualInvarianceThresholds:
    min_causal_mae_inside_lsb: float = 2.0  # Proves target edit actually occurred (anti-no-op)
    max_untouched_mae_lsb: float = 1.0      # <= 1/255 global MAE outside target mask
    max_untouched_p999_lsb: float = 2.0     # <= 2/255 at 99.9th pct (catches 30x30 local halos)
    min_untouched_ssim: float = 0.999       # Structural similarity outside target mask


def load_rgba_u8(image_or_path: np.ndarray | str | Path) -> np.ndarray:
    if isinstance(image_or_path, np.ndarray):
        arr = image_or_path
        if arr.ndim != 3 or arr.shape[2] not in (3, 4):
            raise ValueError(f"Expected HxWx3/4 array, got {arr.shape}")
        if arr.shape[2] == 3:
            alpha = np.full(arr.shape[:2] + (1,), 255, dtype=np.uint8)
            arr = np.concatenate([arr.astype(np.uint8), alpha], axis=-1)
        return arr.astype(np.uint8)
    return np.asarray(Image.open(image_or_path).convert("RGBA"), dtype=np.uint8)


def _global_ssim_masked(a: np.ndarray, b: np.ndarray, mask: np.ndarray) -> float:
    """Compute Wang-Bovik SSIM over unmasked (untouched) pixels on luminance [0, 255]."""
    lum_a = (0.299 * a[..., 0] + 0.587 * a[..., 1] + 0.114 * a[..., 2])[mask].astype(np.float64)
    lum_b = (0.299 * b[..., 0] + 0.587 * b[..., 1] + 0.114 * b[..., 2])[mask].astype(np.float64)
    if lum_a.size == 0:
        return 1.0
    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    mu_a, mu_b = lum_a.mean(), lum_b.mean()
    var_a = ((lum_a - mu_a) ** 2).mean()
    var_b = ((lum_b - mu_b) ** 2).mean()
    cov_ab = ((lum_a - mu_a) * (lum_b - mu_b)).mean()
    num = (2 * mu_a * mu_b + c1) * (2 * cov_ab + c2)
    den = (mu_a**2 + mu_b**2 + c1) * (var_a + var_b + c2)
    return float(num / den) if den > 0 else 1.0


def verify_preencode_invariance(
    baseline_rgba: np.ndarray | str | Path,
    mutated_rgba: np.ndarray | str | Path,
    target_mask: np.ndarray,
    thresholds: VisualInvarianceThresholds | None = None,
) -> dict:
    """Verify causal change inside `target_mask` AND strict invariance outside `target_mask`."""
    thresholds = thresholds or VisualInvarianceThresholds()
    base = load_rgba_u8(baseline_rgba).astype(np.float64)
    mut = load_rgba_u8(mutated_rgba).astype(np.float64)
    if base.shape != mut.shape:
        return {"passed": False, "error": f"Shape mismatch: {base.shape} vs {mut.shape}"}

    mask = np.asarray(target_mask, dtype=bool)
    if mask.shape != base.shape[:2]:
        return {"passed": False, "error": f"Mask shape {mask.shape} != image HxW {base.shape[:2]}"}

    abs_err = np.abs(base - mut)
    per_pixel_max_err = abs_err.max(axis=-1)

    inside_vals = abs_err[mask]
    outside_mask = ~mask
    outside_vals = abs_err[outside_mask]
    outside_px_max = per_pixel_max_err[outside_mask]

    causal_mae = float(inside_vals.mean()) if inside_vals.size > 0 else 0.0
    untouched_mae = float(outside_vals.mean()) if outside_vals.size > 0 else 0.0
    untouched_p999 = float(np.percentile(outside_px_max, 99.9)) if outside_px_max.size > 0 else 0.0
    untouched_max = float(outside_px_max.max()) if outside_px_max.size > 0 else 0.0
    untouched_ssim = _global_ssim_masked(base, mut, outside_mask)

    checks = {
        "causal_delta_inside": causal_mae >= thresholds.min_causal_mae_inside_lsb,
        "untouched_mae": untouched_mae <= thresholds.max_untouched_mae_lsb,
        "untouched_p999": untouched_p999 <= thresholds.max_untouched_p999_lsb,
        "untouched_ssim": untouched_ssim >= thresholds.min_untouched_ssim,
    }
    return {
        "passed": all(checks.values()),
        "checks": checks,
        "metrics": {
            "causal_mae_inside_lsb": round(causal_mae, 4),
            "untouched_mae_lsb": round(untouched_mae, 5),
            "untouched_p999_lsb": round(untouched_p999, 4),
            "untouched_max_lsb": round(untouched_max, 4),
            "untouched_ssim": round(untouched_ssim, 6),
        },
    }


def verify_static_region_mad_zero(
    frames_rgba: Sequence[np.ndarray],
    static_bbox: tuple[int, int, int, int],
) -> dict:
    """Replace vague flicker checks with exact frame-to-frame MAD == 0 on static UI/paper boxes."""
    x0, y0, x1, y1 = static_bbox
    if len(frames_rgba) < 2:
        return {"passed": True, "max_mad_lsb": 0.0}
    max_mad = 0.0
    worst_pair = None
    for i in range(len(frames_rgba) - 1):
        a = frames_rgba[i][y0:y1, x0:x1].astype(np.float64)
        b = frames_rgba[i + 1][y0:y1, x0:x1].astype(np.float64)
        mad = float(np.abs(a - b).mean())
        if mad > max_mad:
            max_mad = mad
            worst_pair = (i, i + 1)
    return {
        "passed": max_mad == 0.0,
        "max_mad_lsb": round(max_mad, 6),
        "worst_pair": worst_pair,
    }


def verify_monotonic_stage_coverage(
    stage_frames_rgba: Sequence[np.ndarray],
    paper_base_rgba: np.ndarray,
    pixel_diff_threshold: int = 8,
) -> dict:
    """Verify monotonic ink/pigment coverage across procedural painting stages."""
    base = load_rgba_u8(paper_base_rgba).astype(np.int16)
    coverages: list[float] = []
    for frame in stage_frames_rgba:
        arr = load_rgba_u8(frame).astype(np.int16)
        changed = np.any(np.abs(arr[..., :3] - base[..., :3]) > pixel_diff_threshold, axis=-1)
        coverages.append(float(changed.mean()))
    regressions = [
        (i, round(coverages[i], 5), round(coverages[i + 1], 5))
        for i in range(len(coverages) - 1)
        if coverages[i + 1] + 1e-4 < coverages[i]
    ]
    return {
        "passed": len(regressions) == 0 and (len(coverages) == 0 or coverages[-1] > coverages[0]),
        "coverages": [round(c, 5) for c in coverages],
        "regressions": regressions,
    }


def deterministic_zip_bytes(entries: Iterable[tuple[str, bytes, int]]) -> tuple[bytes, str]:
    """Package entries with fixed mtime and sorted names for bit-reproducible ZIP SHA-256."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, payload, compress_type in sorted(entries, key=lambda x: (x[0] != "mimetype", x[0])):
            zinfo = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = compress_type
            zinfo.external_attr = 0o644 << 16
            z.writestr(zinfo, payload)
    raw = buf.getvalue()
    return raw, hashlib.sha256(raw).hexdigest()


def build_bitexact_ffmpeg_cmd(
    ffmpeg_bin: str,
    input_pattern: str,
    output_path: str,
    fps: int = 30,
) -> list[str]:
    """Build a deterministic single-threaded bitexact FFmpeg command."""
    return [
        ffmpeg_bin,
        "-y",
        "-framerate", str(fps),
        "-i", input_pattern,
        "-c:v", "ffv1",
        "-pix_fmt", "rgb24",
        "-threads", "1",
        "-bitexact",
        "-map_metadata", "-1",
        output_path,
    ]
