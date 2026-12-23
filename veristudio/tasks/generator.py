"""Parameterized Phase-0 benchmark task generator (16 base specs x K=10 held-out edits = 160 checks).

Enforces strict experimental hygiene:
- Archetype-clustered hierarchy: 4 clean-room archetypes x 4 parameterized base specs = 16 base specs.
- Each base spec pairs with K=10 held-out post-completion director mutations (never exposed during initial build).
- Arm A receives only static initial tickets + deterministic coarse-bucket status flags on retry
  (zero human/LLM-as-a-judge, zero scalar pixel/ms oracle leakage).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


ARCHETYPES = (
    "kra_layered_asset",
    "procedural_painting_timelapse",
    "programmatic_ui_motion",
    "multishot_conform_mastering",
)

MUTATION_TEMPLATES: dict[str, list[dict[str, Any]]] = {
    "kra_layered_asset": [
        {"id": "M01", "op": "toggle_layer_visibility", "target": "accent_layer", "visible": False},
        {"id": "M02", "op": "recolor_layer_tint", "target": "accent_layer", "hue_shift_deg": 45},
        {"id": "M03", "op": "shift_layer_offset", "target": "subject_layer", "dx_px": 24, "dy_px": -16},
        {"id": "M04", "op": "adjust_layer_opacity", "target": "paper_grain", "opacity": 140},
        {"id": "M05", "op": "toggle_group_visibility", "target": "SubjectGroup", "visible": False},
        {"id": "M06", "op": "change_blend_mode", "target": "paper_grain", "compositeop": "multiply"},
        {"id": "M07", "op": "recolor_background", "target": "paper_base", "rgb": [232, 238, 244]},
        {"id": "M08", "op": "toggle_layer_visibility", "target": "draft_layer", "visible": False},
        {"id": "M09", "op": "adjust_layer_opacity", "target": "accent_layer", "opacity": 180},
        {"id": "M10", "op": "repeat_deterministic_build", "verify_bitexact_sha256": True},
    ],
    "procedural_painting_timelapse": [
        {"id": "M01", "op": "reseed_paper_heightmap", "seed_delta": 17},
        {"id": "M02", "op": "shift_stage_boundary_ms", "stage": 3, "delta_ms": 500},
        {"id": "M03", "op": "swap_pigment_palette", "palette_id": "cool_slate"},
        {"id": "M04", "op": "rebalance_brush_foley_stem", "gain_db": -3.0},
        {"id": "M05", "op": "shift_stage_boundary_ms", "stage": 6, "delta_ms": -400},
        {"id": "M06", "op": "adjust_stroke_velocity_scale", "scale": 1.15},
        {"id": "M07", "op": "mute_ambience_stem", "stem": "room_tone"},
        {"id": "M08", "op": "toggle_final_highlight_pass", "enabled": False},
        {"id": "M09", "op": "shift_proxy_slice_window", "start_s": 2.0, "dur_s": 5.0},
        {"id": "M10", "op": "repeat_deterministic_build", "verify_bitexact_sha256": True},
    ],
    "programmatic_ui_motion": [
        {"id": "M01", "op": "swap_numeric_constant", "param": "a", "new_value": 7},
        {"id": "M02", "op": "shift_typing_beat_ms", "cue_index": 2, "delta_ms": 500},
        {"id": "M03", "op": "rebalance_keystroke_stem", "gain_db": -4.0},
        {"id": "M04", "op": "swap_soundfont_program", "sf2_program": 4},
        {"id": "M05", "op": "shift_typing_beat_ms", "cue_index": 4, "delta_ms": -350},
        {"id": "M06", "op": "update_ui_label_text", "field": "header_title", "text": "Verification Pass B"},
        {"id": "M07", "op": "toggle_dark_theme", "dark_mode": True},
        {"id": "M08", "op": "swap_numeric_constant", "param": "b", "new_value": 13},
        {"id": "M09", "op": "mute_bgm_stem", "stem": "music_sf2"},
        {"id": "M10", "op": "repeat_deterministic_build", "verify_bitexact_sha256": True},
    ],
    "multishot_conform_mastering": [
        {"id": "M01", "op": "shift_shot_cut_ms", "shot_index": 2, "delta_ms": 500},
        {"id": "M02", "op": "rebalance_dialogue_stem", "gain_db": 1.5},
        {"id": "M03", "op": "shift_occlusion_cutoff_hz", "cutoff_hz": 650},
        {"id": "M04", "op": "edit_ass_subtitle_line", "line_index": 1, "text": "Hold the door open."},
        {"id": "M05", "op": "shift_shot_cut_ms", "shot_index": 3, "delta_ms": -400},
        {"id": "M06", "op": "adjust_grade_exposure_ev", "shot_index": 1, "delta_ev": 0.15},
        {"id": "M07", "op": "rebalance_music_stem", "gain_db": -3.5},
        {"id": "M08", "op": "shift_door_chime_cue_ms", "delta_ms": 300},
        {"id": "M09", "op": "retarget_subtitle_margin_v", "margin_v": 64},
        {"id": "M10", "op": "repeat_deterministic_build", "verify_bitexact_sha256": True},
    ],
}

COARSE_STATUS_BUCKETS: dict[str, str] = {
    "structure_fail": "Project container structure or layer hierarchy does not match the production brief.",
    "visual_invariance_fail": "Unintended visual bleed or compositing artifact noticed outside the edited region.",
    "av_sync_fail": "Audio events feel noticeably out of sync with on-screen motion or transitions.",
    "audio_stem_fail": "Untouched audio stem changed unexpectedly or contains audible artifacts.",
    "loudness_fail": "Master mix loudness or peak level is outside broadcast delivery tolerance.",
    "domain_logic_fail": "On-screen numeric/stage logic does not match the specification.",
    "all_pass": "No obvious director issues remain.",
}


def build_arm_a_coarse_ticket(failing_buckets: list[str]) -> str:
    """Generate deterministic coarse director notes with ZERO scalar oracle leakage."""
    if not failing_buckets:
        return COARSE_STATUS_BUCKETS["all_pass"]
    notes = [COARSE_STATUS_BUCKETS[b] for b in sorted(set(failing_buckets)) if b in COARSE_STATUS_BUCKETS]
    return "Director review notes: " + " ".join(notes)


def generate_phase0_suite(specs_per_archetype: int = 4, seed: int = 20261223) -> dict[str, Any]:
    """Generate 16 deterministic parameterized base specs x K=10 held-out mutations (160 checks)."""
    base_specs: list[dict[str, Any]] = []
    total_mutation_checks = 0

    for arch_idx, archetype in enumerate(ARCHETYPES):
        mutations = MUTATION_TEMPLATES[archetype]
        for variant_idx in range(1, specs_per_archetype + 1):
            spec_id = f"{archetype}_v{variant_idx:02d}"
            spec_seed = int(hashlib.sha256(f"{seed}:{spec_id}".encode()).hexdigest()[:8], 16)
            resolution = [1920, 1080] if archetype != "kra_layered_asset" else [
                [2400, 3200], [3072, 4096], [2048, 2048], [2560, 1440]
            ][(variant_idx - 1) % 4]

            base_specs.append({
                "spec_id": spec_id,
                "archetype": archetype,
                "seed": spec_seed,
                "resolution": resolution,
                "dpi": 300 if archetype == "kra_layered_asset" else None,
                "fps": 30 if archetype != "kra_layered_asset" else None,
                "proxy_mode": {
                    "resolution": [960, 540] if archetype != "kra_layered_asset" else resolution,
                    "slice_duration_s": 5.0 if archetype != "kra_layered_asset" else None,
                    "max_turn_budget_s_on_8vcpu": 25,
                },
                "per_turn_media_cap": {"max_frames": 4, "max_audio_s": 10.0},
                "held_out_mutations": [
                    {"check_id": f"{spec_id}_{m['id']}", **m} for m in mutations
                ],
            })
            total_mutation_checks += len(mutations)

    return {
        "schema_version": "0.1.0",
        "seed": seed,
        "reporting_unit": "archetype_clustered",
        "archetype_count": len(ARCHETYPES),
        "base_spec_count": len(base_specs),
        "mutations_per_spec": 10,
        "total_graded_edit_checks": total_mutation_checks,
        "base_specs": base_specs,
    }


def write_phase0_manifest(out_path: str | Path, specs_per_archetype: int = 4) -> dict[str, Any]:
    suite = generate_phase0_suite(specs_per_archetype=specs_per_archetype)
    p = Path(out_path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(suite, indent=2), encoding="utf-8")
    return suite
