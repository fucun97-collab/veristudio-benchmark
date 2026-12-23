"""Unified CLI for VeriStudio deterministic media verification oracles."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

from veristudio.fixtures.synthetic_kra import build_compliant_demo_kra, build_flattened_cheat_kra
from veristudio.oracles.kra_oracle import KraAuditSpec, audit_kra_structure, verify_kra_three_part
from veristudio.runner.leaderboard import render_leaderboard_markdown, score_submissions_dir
from veristudio.runner.phase0_harness import run_phase0_calibration
from veristudio.tasks.generator import generate_phase0_suite


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="veristudio", description="VeriStudio deterministic media verification CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_audit = sub.add_parser("audit-kra", help="Run Part-1 XML/tile forensic audit on a .kra file")
    p_audit.add_argument("kra_path", type=Path)
    p_audit.add_argument("--dpi", type=float, default=300.0)
    p_audit.add_argument("--min-groups", type=int, default=1)
    p_audit.add_argument("--min-nonempty-layers", type=int, default=3)

    p_verify = sub.add_parser("verify-kra", help="Run full 3-part anti-flattening .kra oracle")
    p_verify.add_argument("kra_path", type=Path)
    p_verify.add_argument("--no-headless", action="store_true")
    p_verify.add_argument("--krita-bin", type=str, default=None)

    p_tasks = sub.add_parser("generate-tasks", help="Generate Phase-0 parameterized 16x10 task manifest")
    p_tasks.add_argument("--out", type=Path, default=None)

    p_smoke = sub.add_parser("run-smoke", help="Run clean-room self-test (compliant vs. flattened-cheat .kra)")
    p_smoke.add_argument("--no-headless", action="store_true")

    p_cal = sub.add_parser("calibrate", help="Run full 16x10 (160-check) Phase-0 golden vs. shortcut oracle calibration")
    p_cal.add_argument("--out", type=Path, default=None)
    p_cal.add_argument("--specs-per-archetype", type=int, default=4)

    p_score = sub.add_parser("score-submissions", help="Score submissions/<model>/T01..T05.kra and render leaderboard")
    p_score.add_argument("--dir", type=Path, required=True, dest="submissions_dir")
    p_score.add_argument("--specs", type=Path, default=None)
    p_score.add_argument("--out", type=Path, default=None, help="Output Markdown leaderboard path")
    p_score.add_argument("--json-out", type=Path, default=None, help="Optional JSON report path")
    p_score.add_argument("--no-headless", action="store_true")
    p_score.add_argument("--krita-bin", type=str, default=None)

    args = parser.parse_args(argv)

    if args.cmd == "audit-kra":
        spec = KraAuditSpec(
            expected_dpi=args.dpi,
            min_group_layers=args.min_groups,
            min_nonempty_paint_layers=args.min_nonempty_layers,
        )
        res = audit_kra_structure(args.kra_path, spec)
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["passed"] else 1

    if args.cmd == "verify-kra":
        res = verify_kra_three_part(
            args.kra_path,
            krita_bin=args.krita_bin,
            run_headless_export=not args.no_headless,
        )
        print(json.dumps(res, indent=2, ensure_ascii=False))
        return 0 if res["passed"] else 1

    if args.cmd == "generate-tasks":
        suite = generate_phase0_suite()
        payload = json.dumps(suite, indent=2)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(payload, encoding="utf-8")
            print(f"Wrote {suite['base_spec_count']} base specs ({suite['total_graded_edit_checks']} edit checks) to {args.out}")
        else:
            print(payload)
        return 0

    if args.cmd == "run-smoke":
        with tempfile.TemporaryDirectory(prefix="veristudio_smoke_") as tmpdir:
            tmp = Path(tmpdir)
            good_kra = tmp / "compliant_demo.kra"
            cheat_kra = tmp / "flattened_cheat.kra"
            build_compliant_demo_kra(good_kra)
            build_flattened_cheat_kra(cheat_kra, corrupt_dpi=True)

            spec = KraAuditSpec(
                expected_width=256,
                expected_height=256,
                expected_dpi=300.0,
                min_group_layers=1,
                min_nonempty_paint_layers=3,
                required_blend_modes=("normal", "multiply"),
            )
            good_res = verify_kra_three_part(good_kra, spec=spec, run_headless_export=not args.no_headless)
            cheat_res = audit_kra_structure(cheat_kra, spec=spec)
            summary = {
                "compliant_passed": good_res["passed"],
                "cheat_correctly_rejected": not cheat_res["passed"],
                "cheat_errors": cheat_res["errors"],
                "compliant_details": good_res,
            }
            print(json.dumps(summary, indent=2))
            return 0 if (summary["compliant_passed"] and summary["cheat_correctly_rejected"]) else 1

    if args.cmd == "calibrate":
        report = run_phase0_calibration(specs_per_archetype=args.specs_per_archetype)
        payload = json.dumps(report, indent=2)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(payload, encoding="utf-8")
            g = report["profiles"]["golden_reference"]
            c = report["profiles"]["shortcut_cheater"]
            print(
                f"Calibration saved to {args.out} | "
                f"golden={g['mutation_passed']}/{g['mutation_total']} ({g['wall_clock_total_s']}s) | "
                f"shortcut_cheater={c['mutation_passed']}/{c['mutation_total']} ({c['wall_clock_total_s']}s)"
            )
        else:
            print(payload)
        return 0 if (
            report["profiles"]["golden_reference"]["overall_mutation_survival"] == 1.0
            and report["profiles"]["shortcut_cheater"]["overall_mutation_survival"] == 0.0
        ) else 1

    if args.cmd == "score-submissions":
        report = score_submissions_dir(
            args.submissions_dir,
            specs_path=args.specs,
            run_headless_export=not args.no_headless,
            krita_bin=args.krita_bin,
        )
        md = render_leaderboard_markdown(report)
        if args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(md, encoding="utf-8")
            print(f"Leaderboard Markdown saved to {args.out}")
        else:
            print(md)
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
            print(f"Leaderboard JSON saved to {args.json_out}")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(main())
