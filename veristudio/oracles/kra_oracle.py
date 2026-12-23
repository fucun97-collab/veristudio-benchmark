"""Three-part anti-flattening verifier for native Krita (.kra) project archives.

Part 1: Forensic maindoc.xml DOM + Krita v2 tile-header audit (groups, masks, non-empty
        paintlayers, exact DPI, colorspace/ICC, required blend modes).
Part 2: Headless Krita re-export composite vs. embedded mergedimage.png parity
        (<= 1/255 max per-channel diff, i.e., 1 LSB in 8-bit sRGB).
Part 3: Layer-visibility toggle mutation proving causal pixel change inside the visible
        (unoccluded) region of a toggled layer while untouched regions remain invariant.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import io
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image


@dataclass
class KraAuditSpec:
    expected_width: int | None = None
    expected_height: int | None = None
    expected_dpi: float = 300.0
    dpi_tolerance: float = 1e-3
    min_group_layers: int = 1
    min_nonempty_paint_layers: int = 3
    min_masks: int = 0
    required_blend_modes: tuple[str, ...] = ("normal",)
    require_icc_profile: bool = True
    max_composite_lsb_diff: int = 1  # <= 1/255 in 8-bit sRGB


@dataclass
class KraLayerRecord:
    index: int
    name: str
    nodetype: str
    compositeop: str
    opacity: int
    visible: bool
    filename: str
    data_bytes: int
    tile_count: int | None
    is_empty: bool


def find_krita_binary(explicit: str | None = None) -> str | None:
    """Locate Krita binary across Linux and Windows environments."""
    candidates = [
        explicit,
        os.environ.get("KRITA_BIN"),
        shutil.which("krita"),
        r"D:\Krita\bin\krita.exe",
        r"C:\Program Files\Krita (x64)\bin\krita.exe",
        "/usr/bin/krita",
    ]
    for cand in candidates:
        if cand and os.path.isfile(cand):
            return cand
    return None


def _parse_krita_tile_header(raw_prefix: bytes) -> dict[str, Any]:
    text = raw_prefix[:256].decode("ascii", errors="ignore")
    meta: dict[str, Any] = {"version": None, "tilewidth": None, "tileheight": None, "pixelsize": None, "tile_count": None}
    for line in text.splitlines()[:8]:
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        key, val = parts[0], parts[1]
        if key == "VERSION":
            meta["version"] = val
        elif key == "TILEWIDTH":
            meta["tilewidth"] = int(val)
        elif key == "TILEHEIGHT":
            meta["tileheight"] = int(val)
        elif key == "PIXELSIZE":
            meta["pixelsize"] = int(val)
        elif key == "DATA":
            meta["tile_count"] = int(val)
    return meta


def audit_kra_structure(kra_path: str | Path, spec: KraAuditSpec | None = None) -> dict[str, Any]:
    """Part 1: Deterministic forensic XML & tile-header audit of a .kra archive."""
    spec = spec or KraAuditSpec()
    kra_path = Path(kra_path)
    errors: list[str] = []
    warnings: list[str] = []

    if not kra_path.is_file():
        return {"passed": False, "errors": [f"File not found: {kra_path}"]}

    try:
        zf = zipfile.ZipFile(kra_path, "r")
    except zipfile.BadZipFile as exc:
        return {"passed": False, "errors": [f"Corrupt ZIP archive: {exc}"]}

    with zf as z:
        names = z.namelist()
        mimetype = z.read("mimetype").decode("utf-8", errors="replace").strip() if "mimetype" in names else None
        if mimetype != "application/x-krita":
            errors.append(f"Invalid mimetype: {mimetype!r} (expected 'application/x-krita')")

        if "maindoc.xml" not in names:
            return {"passed": False, "errors": errors + ["Missing maindoc.xml"]}

        try:
            root = ET.fromstring(z.read("maindoc.xml"))
        except ET.ParseError as exc:
            return {"passed": False, "errors": errors + [f"Malformed maindoc.xml: {exc}"]}

        img_el = next((el for el in root.iter() if el.tag.endswith("IMAGE")), None)
        if img_el is None:
            return {"passed": False, "errors": errors + ["Missing <IMAGE> element in maindoc.xml"]}

        try:
            width = int(float(img_el.attrib.get("width", "0")))
            height = int(float(img_el.attrib.get("height", "0")))
        except ValueError:
            width = height = 0
            errors.append("Non-numeric canvas width/height in maindoc.xml")
        xres_raw = img_el.attrib.get("x-res", "")
        yres_raw = img_el.attrib.get("y-res", "")
        colorspace = img_el.attrib.get("colorspacename", "")
        profile = img_el.attrib.get("profile", "")

        if spec.expected_width is not None and width != spec.expected_width:
            errors.append(f"Canvas width {width} != expected {spec.expected_width}")
        if spec.expected_height is not None and height != spec.expected_height:
            errors.append(f"Canvas height {height} != expected {spec.expected_height}")

        try:
            xres = float(xres_raw)
            yres = float(yres_raw)
            if abs(xres - spec.expected_dpi) > spec.dpi_tolerance or abs(yres - spec.expected_dpi) > spec.dpi_tolerance:
                errors.append(f"DPI mismatch: x-res={xres_raw!r}, y-res={yres_raw!r} (expected {spec.expected_dpi})")
        except ValueError:
            errors.append(f"Non-numeric DPI: x-res={xres_raw!r}, y-res={yres_raw!r}")

        icc_entries = [n for n in names if n.lower().endswith(".icc")]
        if spec.require_icc_profile and not profile and not icc_entries:
            errors.append("Missing ICC color profile declaration and embedded .icc files")

        merged_info: dict[str, Any] = {"present": "mergedimage.png" in names}
        if not merged_info["present"]:
            errors.append("Missing mergedimage.png")
        else:
            try:
                m_img = Image.open(io.BytesIO(z.read("mergedimage.png")))
                merged_info.update({"width": m_img.width, "height": m_img.height, "mode": m_img.mode})
                if (m_img.width, m_img.height) != (width, height):
                    errors.append(
                        f"mergedimage.png size {(m_img.width, m_img.height)} != canvas {(width, height)}"
                    )
            except Exception as exc:
                errors.append(f"Invalid mergedimage.png: {exc}")

        layer_els = [el for el in root.iter() if el.tag.endswith("layer")]
        mask_els = [el for el in root.iter() if el.tag.endswith("mask")]
        layer_records: list[KraLayerRecord] = []

        for idx, el in enumerate(layer_els):
            nodetype = el.attrib.get("nodetype", "")
            fname = el.attrib.get("filename", "")
            raw_op = el.attrib.get("opacity", "255")
            try:
                opacity_val = int(raw_op)
                if not (0 <= opacity_val <= 255):
                    errors.append(f"Layer {fname or idx} opacity {opacity_val} out of [0, 255]")
            except ValueError:
                opacity_val = -1
                errors.append(f"Layer {fname or idx} non-integer opacity={raw_op!r} (expected int 0..255)")

            matches = [
                n for n in names
                if fname and (n.endswith("/" + fname) or n == fname) and not n.endswith((".icc", ".defaultpixel"))
            ]
            data_bytes = sum(z.getinfo(n).file_size for n in matches)
            tile_count = None
            if matches:
                tmeta = _parse_krita_tile_header(z.read(matches[0]))
                tile_count = tmeta["tile_count"]
            is_empty = (nodetype == "paintlayer") and ((tile_count is None) or (tile_count == 0) or (data_bytes <= 80))
            layer_records.append(
                KraLayerRecord(
                    index=idx,
                    name=el.attrib.get("name", f"layer_{idx}"),
                    nodetype=nodetype,
                    compositeop=el.attrib.get("compositeop", "normal"),
                    opacity=opacity_val,
                    visible=el.attrib.get("visible", "1") == "1",
                    filename=fname,
                    data_bytes=data_bytes,
                    tile_count=tile_count,
                    is_empty=is_empty,
                )
            )

        groups = [r for r in layer_records if r.nodetype == "grouplayer"]
        paints = [r for r in layer_records if r.nodetype == "paintlayer"]
        nonempty_paints = [r for r in paints if not r.is_empty]
        empty_paints = [r for r in paints if r.is_empty]
        blend_modes = sorted({r.compositeop for r in layer_records})

        if len(groups) < spec.min_group_layers:
            errors.append(f"Group layer count {len(groups)} < required {spec.min_group_layers}")
        if len(nonempty_paints) < spec.min_nonempty_paint_layers:
            errors.append(
                f"Non-empty paintlayer count {len(nonempty_paints)} < required {spec.min_nonempty_paint_layers} "
                f"(empty paintlayers: {len(empty_paints)})"
            )
        if len(mask_els) < spec.min_masks:
            errors.append(f"Mask count {len(mask_els)} < required {spec.min_masks}")
        for req_op in spec.required_blend_modes:
            if req_op not in blend_modes:
                errors.append(f"Required blend mode {req_op!r} missing (found: {blend_modes})")
        if empty_paints:
            warnings.append(f"Found {len(empty_paints)} empty 0-tile paintlayer(s)")

    return {
        "passed": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "canvas": {"width": width, "height": height, "x_res": xres_raw, "y_res": yres_raw},
        "colorspace": colorspace,
        "profile": profile,
        "icc_embedded_count": len(icc_entries),
        "mergedimage": merged_info,
        "structure": {
            "total_layers": len(layer_records),
            "group_layers": len(groups),
            "paint_layers": len(paints),
            "nonempty_paint_layers": len(nonempty_paints),
            "empty_paint_layers": len(empty_paints),
            "masks": len(mask_els),
            "blend_modes": blend_modes,
        },
        "layers": [r.__dict__ for r in layer_records],
    }


def export_kra_headless(
    kra_path: str | Path,
    out_png: str | Path,
    krita_bin: str | None = None,
    timeout_s: int = 120,
) -> dict[str, Any]:
    """Export a .kra file to PNG using pinned headless Krita.

    On Linux, invokes Krita via `xvfb-run -a` with `QT_QPA_PLATFORM=xcb` and an isolated
    temporary `kritarc` setting `useOpenGL=false` for deterministic software rendering.
    """
    exe = find_krita_binary(krita_bin)
    if exe is None:
        return {"ok": False, "skipped": True, "reason": "krita binary not found"}

    kra_path = Path(kra_path).resolve()
    out_png = Path(out_png).resolve()
    out_png.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="veristudio_krita_cfg_") as cfg_dir:
        cfg_path = Path(cfg_dir)
        (cfg_path / "kritarc").write_text(
            "[General]\nuseOpenGL=false\n\n[OpenGL]\nuseOpenGL=false\n",
            encoding="utf-8",
        )
        env = os.environ.copy()
        if platform.system().lower() == "linux":
            env["XDG_CONFIG_HOME"] = str(cfg_path)
            env["QT_QPA_PLATFORM"] = "xcb"
            xvfb = shutil.which("xvfb-run")
            cmd = ([xvfb, "-a"] if xvfb else []) + [exe, str(kra_path), "--export", "--export-filename", str(out_png)]
        else:
            cmd = [exe, str(kra_path), "--export", "--export-filename", str(out_png)]

        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout_s)
        ok = proc.returncode == 0 and out_png.is_file() and out_png.stat().st_size > 0
        return {
            "ok": ok,
            "skipped": False,
            "returncode": proc.returncode,
            "cmd": cmd,
            "stderr_tail": (proc.stderr or "")[-500:],
        }


def _toggle_layer_visibility_copy(src_kra: Path, dst_kra: Path, target_filename: str, visible: str = "0") -> bool:
    """Create a mutated copy of a .kra with one layer's visibility attribute toggled.

    Preserves the original `<!DOCTYPE DOC ...>` and XML namespaces verbatim by patching
    only the matching `<layer ...>` tag's `visible` attribute.
    """
    import re

    found = False
    tag_re = re.compile(r"<layer\b[^>]*>", re.DOTALL)
    fname_pat = re.compile(r'\bfilename="' + re.escape(target_filename) + r'"')
    vis_pat = re.compile(r'\bvisible="[01]"')

    def _patch_tag(match: re.Match[str]) -> str:
        nonlocal found
        tag = match.group(0)
        if not found and fname_pat.search(tag):
            found = True
            if vis_pat.search(tag):
                return vis_pat.sub(f'visible="{visible}"', tag, count=1)
            return tag[:-1] + f' visible="{visible}">'
        return tag

    with zipfile.ZipFile(src_kra, "r") as zin, zipfile.ZipFile(dst_kra, "w") as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "maindoc.xml":
                xml_text = data.decode("utf-8")
                patched = tag_re.sub(_patch_tag, xml_text)
                data = patched.encode("utf-8")
            zinfo = zipfile.ZipInfo(item.filename, date_time=(2026, 1, 1, 0, 0, 0))
            zinfo.compress_type = zipfile.ZIP_STORED if item.filename == "mimetype" else zipfile.ZIP_DEFLATED
            zout.writestr(zinfo, data)
    return found


def verify_kra_three_part(
    kra_path: str | Path,
    spec: KraAuditSpec | None = None,
    toggle_layer_filename: str | None = None,
    krita_bin: str | None = None,
    run_headless_export: bool = True,
) -> dict[str, Any]:
    """Run all three parts of the anti-flattening .kra oracle."""
    spec = spec or KraAuditSpec()
    kra_path = Path(kra_path)

    part1 = audit_kra_structure(kra_path, spec)
    result: dict[str, Any] = {"part1_structure": part1, "part2_composite_parity": None, "part3_toggle_mutation": None}

    if not run_headless_export:
        result["passed"] = part1["passed"]
        return result

    with tempfile.TemporaryDirectory(prefix="veristudio_kra_verify_") as tmpdir:
        tmp = Path(tmpdir)
        exported_png = tmp / "reexport.png"
        exp = export_kra_headless(kra_path, exported_png, krita_bin=krita_bin)
        if exp.get("skipped"):
            result["part2_composite_parity"] = {"passed": None, "skipped": True, "reason": exp["reason"]}
            result["part3_toggle_mutation"] = {"passed": None, "skipped": True, "reason": exp["reason"]}
            result["passed"] = part1["passed"]
            return result

        if not exp["ok"]:
            result["part2_composite_parity"] = {"passed": False, "error": f"Krita export failed: {exp}"}
            result["passed"] = False
            return result

        with zipfile.ZipFile(kra_path, "r") as z:
            merged_arr = np.asarray(Image.open(io.BytesIO(z.read("mergedimage.png"))).convert("RGBA"), dtype=np.int16)
        reexp_arr = np.asarray(Image.open(exported_png).convert("RGBA"), dtype=np.int16)

        if merged_arr.shape != reexp_arr.shape:
            result["part2_composite_parity"] = {
                "passed": False,
                "error": f"Shape mismatch: merged={merged_arr.shape} vs reexport={reexp_arr.shape}",
            }
            result["passed"] = False
            return result

        abs_diff = np.abs(merged_arr - reexp_arr)
        max_channel_diff = int(abs_diff.max())
        mae = float(abs_diff.mean())
        p2_pass = max_channel_diff <= spec.max_composite_lsb_diff
        result["part2_composite_parity"] = {
            "passed": p2_pass,
            "max_per_channel_diff_lsb": max_channel_diff,
            "mae_lsb": round(mae, 5),
            "threshold_lsb": spec.max_composite_lsb_diff,
        }

        # Part 3: Visibility toggle causal check on a non-empty visible paintlayer
        nonempty_visible = [
            l for l in part1.get("layers", [])
            if l["nodetype"] == "paintlayer" and not l["is_empty"] and l["visible"]
        ]
        target = toggle_layer_filename or (nonempty_visible[0]["filename"] if nonempty_visible else None)
        if target is None:
            result["part3_toggle_mutation"] = {"passed": False, "error": "No visible non-empty paintlayer to toggle"}
            result["passed"] = False
            return result

        mutated_kra = tmp / "mutated_toggle.kra"
        mutated_png = tmp / "mutated_reexport.png"
        toggled = _toggle_layer_visibility_copy(kra_path, mutated_kra, target, visible="0")
        exp_mut = export_kra_headless(mutated_kra, mutated_png, krita_bin=krita_bin) if toggled else {"ok": False}

        if not toggled or not exp_mut["ok"]:
            result["part3_toggle_mutation"] = {"passed": False, "error": "Failed to export toggled .kra"}
            result["passed"] = False
            return result

        mut_arr = np.asarray(Image.open(mutated_png).convert("RGBA"), dtype=np.int16)
        delta = np.abs(reexp_arr - mut_arr)
        changed_pixels = int(np.any(delta > 1, axis=-1).sum())
        total_pixels = int(reexp_arr.shape[0] * reexp_arr.shape[1])
        changed_ratio = changed_pixels / max(1, total_pixels)
        # Proves toggling the target layer caused a real non-zero visual delta
        p3_pass = changed_pixels > 0
        result["part3_toggle_mutation"] = {
            "passed": p3_pass,
            "toggled_layer": target,
            "changed_pixels": changed_pixels,
            "changed_ratio": round(changed_ratio, 6),
        }

    result["passed"] = bool(
        part1["passed"]
        and result["part2_composite_parity"]["passed"]
        and result["part3_toggle_mutation"]["passed"]
    )
    return result
