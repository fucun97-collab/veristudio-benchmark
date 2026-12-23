"""Automated multi-model leaderboard scorer for VeriStudio 5-task .kra evaluations.

Expected folder layout:
    submissions/
      <model_name>/
        T01.kra
        T02.kra
        ...
        T05.kra

Runs the full 3-Part anti-flattening .kra oracle (Part 1 XML/tile audit, Part 2 live
headless Krita <= 1 LSB composite parity, Part 3 live visibility-toggle causal mutation)
and exports both JSON telemetry and a GitHub-ready Markdown leaderboard table.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from veristudio.oracles.kra_oracle import KraAuditSpec, verify_kra_three_part


DEFAULT_SPECS_PATH = Path(__file__).resolve().parents[2] / "prompts" / "kra_eval_5_specs.json"


def load_task_specs(specs_path: str | Path | None = None) -> list[dict[str, Any]]:
    p = Path(specs_path) if specs_path else DEFAULT_SPECS_PATH
    data = json.loads(p.read_text(encoding="utf-8"))
    return data["tasks"]


def _spec_from_dict(task: dict[str, Any]) -> KraAuditSpec:
    return KraAuditSpec(
        expected_width=task.get("expected_width"),
        expected_height=task.get("expected_height"),
        expected_dpi=float(task.get("expected_dpi", 300.0)),
        min_group_layers=int(task.get("min_group_layers", 1)),
        min_nonempty_paint_layers=int(task.get("min_nonempty_paint_layers", 3)),
        min_masks=int(task.get("min_masks", 0)),
        required_blend_modes=tuple(task.get("required_blend_modes", ("normal",))),
        max_composite_lsb_diff=int(task.get("max_composite_lsb_diff", 1)),
    )


def score_submissions_dir(
    submissions_dir: str | Path,
    specs_path: str | Path | None = None,
    run_headless_export: bool = True,
    krita_bin: str | None = None,
) -> dict[str, Any]:
    """Evaluate every model subfolder inside `submissions_dir` against the 5-task .kra specs."""
    sub_root = Path(submissions_dir)
    tasks = load_task_specs(specs_path)
    model_dirs = sorted([d for d in sub_root.iterdir() if d.is_dir()]) if sub_root.is_dir() else []

    leaderboard_rows: list[dict[str, Any]] = []
    for mdir in model_dirs:
        model_name = mdir.name
        task_results: dict[str, Any] = {}
        passed_count = 0
        part1_count = 0
        part2_count = 0
        part3_count = 0
        submitted_count = 0

        for task in tasks:
            tid = task["task_id"]
            kra_file = mdir / f"{tid}.kra"
            if not kra_file.is_file():
                # Fallback: match T01_*.kra
                matches = sorted(mdir.glob(f"{tid}_*.kra"))
                kra_file = matches[0] if matches else kra_file

            if not kra_file.is_file():
                task_results[tid] = {"submitted": False, "passed": False, "error": "missing_file"}
                continue

            submitted_count += 1
            spec = _spec_from_dict(task)
            res = verify_kra_three_part(
                kra_file,
                spec=spec,
                krita_bin=krita_bin,
                run_headless_export=run_headless_export,
            )
            p1 = bool(res["part1_structure"]["passed"])
            p2 = bool(res["part2_composite_parity"] and res["part2_composite_parity"].get("passed"))
            p3 = bool(res["part3_toggle_mutation"] and res["part3_toggle_mutation"].get("passed"))
            part1_count += int(p1)
            part2_count += int(p2)
            part3_count += int(p3)
            passed_count += int(bool(res["passed"]))

            task_results[tid] = {
                "submitted": True,
                "passed": bool(res["passed"]),
                "part1_passed": p1,
                "part2_passed": p2 if run_headless_export else None,
                "part3_passed": p3 if run_headless_export else None,
                "max_lsb_diff": (res["part2_composite_parity"] or {}).get("max_per_channel_diff_lsb"),
                "errors": res["part1_structure"].get("errors", []),
            }

        n_tasks = len(tasks)
        leaderboard_rows.append({
            "model": model_name,
            "submitted": submitted_count,
            "total_tasks": n_tasks,
            "full_pass": passed_count,
            "full_pass_rate": round(passed_count / max(1, n_tasks), 4),
            "part1_structure_pass": part1_count,
            "part2_parity_pass": part2_count if run_headless_export else None,
            "part3_toggle_pass": part3_count if run_headless_export else None,
            "tasks": task_results,
        })

    leaderboard_rows.sort(
        key=lambda r: (
            -r["full_pass"],
            -((r["part1_structure_pass"] or 0) + (r["part2_parity_pass"] or 0) + (r["part3_toggle_pass"] or 0)),
            -(r["part2_parity_pass"] or 0),
            -(r["part3_toggle_pass"] or 0),
            -(r["part1_structure_pass"] or 0),
            r["model"],
        )
    )
    return {
        "schema_version": "0.1.0",
        "headless_krita_enabled": run_headless_export,
        "task_ids": [t["task_id"] for t in tasks],
        "models": leaderboard_rows,
    }


def render_leaderboard_markdown(report: dict[str, Any]) -> str:
    """Render a clean GitHub-ready Markdown leaderboard from `score_submissions_dir` output."""
    tids = report["task_ids"]
    header = "| Rank | Model / Agent | Full Pass | Part 1 (XML/Tiles) | Part 2 (Krita Parity) | Part 3 (Toggle) | " + " | ".join(tids) + " |"
    sep = "| :---: | :--- | :---: | :---: | :---: | :---: | " + " | ".join([":---:"] * len(tids)) + " |"
    lines = ["# VeriStudio 5-Task Layered `.kra` Leaderboard", "", header, sep]

    for rank, row in enumerate(report["models"], start=1):
        tot = row["total_tasks"]
        p2_str = f"{row['part2_parity_pass']}/{tot}" if row["part2_parity_pass"] is not None else "skipped"
        p3_str = f"{row['part3_toggle_pass']}/{tot}" if row["part3_toggle_pass"] is not None else "skipped"
        per_task = []
        for tid in tids:
            tr = row["tasks"].get(tid, {})
            if not tr.get("submitted"):
                per_task.append("—")
            elif tr.get("passed"):
                per_task.append("PASS")
            else:
                per_task.append("FAIL")
        lines.append(
            f"| {rank} | `{row['model']}` | **{row['full_pass']}/{tot}** ({row['full_pass_rate']*100:.0f}%) | "
            f"{row['part1_structure_pass']}/{tot} | {p2_str} | {p3_str} | " + " | ".join(per_task) + " |"
        )
    lines.append("")
    return "\n".join(lines)
