"""Deterministic media verification oracles."""
from .kra_oracle import KraAuditSpec, audit_kra_structure, verify_kra_three_part
from .visual_oracle import (
    VisualInvarianceThresholds,
    verify_preencode_invariance,
    verify_static_region_mad_zero,
    verify_monotonic_stage_coverage,
    deterministic_zip_bytes,
    build_bitexact_ffmpeg_cmd,
)
from .audio_oracle import (
    verify_dry_stem_peak_residual,
    verify_ebur128_loudness,
    verify_butterworth_stopband,
)
from .av_sync_oracle import verify_end_to_end_av_sync

__all__ = [
    "KraAuditSpec",
    "audit_kra_structure",
    "verify_kra_three_part",
    "VisualInvarianceThresholds",
    "verify_preencode_invariance",
    "verify_static_region_mad_zero",
    "verify_monotonic_stage_coverage",
    "deterministic_zip_bytes",
    "build_bitexact_ffmpeg_cmd",
    "verify_dry_stem_peak_residual",
    "verify_ebur128_loudness",
    "verify_butterworth_stopband",
    "verify_end_to_end_av_sync",
]
