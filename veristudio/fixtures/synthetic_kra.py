"""Clean-room pure-Python Krita (.kra) v2 archive writer for deterministic testing.

Writes valid Krita 2.0 XML + VERSION 2 64x64 BGRA uncompressed tiles (0x00 header byte),
nested grouplayers, blend modes, deterministic ZIP timestamps, and exact composited
mergedimage.png — requiring zero proprietary assets or external binaries to construct.
"""
from __future__ import annotations

from dataclasses import dataclass
import io
from pathlib import Path
from typing import Sequence
import uuid
import zipfile

import numpy as np
from PIL import Image

from veristudio.oracles.visual_oracle import deterministic_zip_bytes


@dataclass
class LayerSpec:
    name: str
    filename: str
    rgba: np.ndarray | None  # HxWx4 uint8 (None -> empty 0-tile paintlayer)
    compositeop: str = "normal"
    opacity: int = 255
    visible: bool = True
    group: str | None = None


def _encode_krita_v2_tiles(rgba: np.ndarray | None) -> bytes:
    """Encode an HxWx4 uint8 RGBA image into Krita VERSION 2 64x64 BGRA tile stream.

    Uses uncompressed tile flag 0x00 followed by 64*64*4 BGRA bytes per non-transparent tile,
    matching Krita's KisTileDataStore / KisLzfCompression format identically.
    """
    if rgba is None:
        return b"VERSION 2\nTILEWIDTH 64\nTILEHEIGHT 64\nPIXELSIZE 4\nDATA 0\n"

    h, w, c = rgba.shape
    assert c == 4 and rgba.dtype == np.uint8
    tile_w, tile_h = 64, 64
    tiles: list[tuple[int, int, bytes]] = []

    for ty in range(0, h, tile_h):
        for tx in range(0, w, tile_w):
            patch = np.zeros((tile_h, tile_w, 4), dtype=np.uint8)
            sub = rgba[ty : min(ty + tile_h, h), tx : min(tx + tile_w, w)]
            patch[: sub.shape[0], : sub.shape[1]] = sub
            if not np.any(patch[..., 3]):
                continue
            # Krita RGBA8 internal channel order is BGRA
            bgra = patch[..., [2, 1, 0, 3]]
            payload = b"\x00" + bgra.tobytes()
            tiles.append((tx, ty, payload))

    out = bytearray()
    out.extend(f"VERSION 2\nTILEWIDTH {tile_w}\nTILEHEIGHT {tile_h}\nPIXELSIZE 4\nDATA {len(tiles)}\n".encode("ascii"))
    for tx, ty, payload in tiles:
        out.extend(f"{tx},{ty},LZF,{len(payload)}\n".encode("ascii"))
        out.extend(payload)
    return bytes(out)


def _composite_layers_srgb(width: int, height: int, layers_top_to_bottom: Sequence[LayerSpec]) -> np.ndarray:
    """Reference bottom-to-top alpha + normal/multiply composite matching Krita sRGB 8-bit."""
    canvas = np.zeros((height, width, 4), dtype=np.float64)
    for layer in reversed(layers_top_to_bottom):
        if not layer.visible or layer.rgba is None:
            continue
        src = layer.rgba.astype(np.float64) / 255.0
        src_rgb = src[..., :3]
        src_a = src[..., 3:4] * (layer.opacity / 255.0)
        dst_rgb = canvas[..., :3]
        dst_a = canvas[..., 3:4]

        if layer.compositeop == "multiply":
            blended_rgb = src_rgb * dst_rgb
        else:
            blended_rgb = src_rgb

        out_a = src_a + dst_a * (1.0 - src_a)
        # Standard Porter-Duff src-over with blend function B(dst, src)
        num = src_a * ((1.0 - dst_a) * src_rgb + dst_a * blended_rgb) + dst_a * (1.0 - src_a) * dst_rgb
        out_rgb = np.where(out_a > 1e-12, num / np.maximum(out_a, 1e-12), 0.0)
        canvas = np.concatenate([np.clip(out_rgb, 0.0, 1.0), np.clip(out_a, 0.0, 1.0)], axis=-1)

    return np.rint(canvas * 255.0).clip(0, 255).astype(np.uint8)


def _layer_xml(layer: LayerSpec, idx: int) -> str:
    uid = uuid.uuid5(uuid.NAMESPACE_DNS, f"veristudio.layer.{idx}.{layer.filename}")
    vis = "1" if layer.visible else "0"
    return (
        f'<layer name="{layer.name}" uuid="{{{uid}}}" collapsed="0" '
        f'compositeop="{layer.compositeop}" visible="{vis}" x="0" y="0" '
        f'channellockflags="" channelflags="" filename="{layer.filename}" '
        f'colorspacename="RGBA" opacity="{layer.opacity}" locked="0" '
        f'nodetype="paintlayer" colorlabel="0" onionskin="0" intimeline="0"/>'
    )


def write_cleanroom_kra(
    out_path: str | Path,
    width: int,
    height: int,
    layers_top_to_bottom: Sequence[LayerSpec],
    dpi: float | str = 300,
    doc_name: str = "veristudio_fixture",
    use_group_layer: bool = True,
    override_merged_rgba: np.ndarray | None = None,
) -> dict:
    """Write a deterministic, clean-room Krita .kra archive and return SHA-256 metadata."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # Group layers cleanly by group name (supports 1, 2, 3+ distinct grouplayer nodes)
    # Track exact serialized top-to-bottom layer order so mergedimage.png always matches maindoc.xml!
    layer_xml_lines: list[str] = []
    serialized_order: list[LayerSpec] = []
    if use_group_layer:
        idx_counter = 0
        seen_groups: list[str] = []
        grouped_map: dict[str, list[LayerSpec]] = {}
        ungrouped: list[LayerSpec] = []
        for l in layers_top_to_bottom:
            if l.group:
                if l.group not in grouped_map:
                    seen_groups.append(l.group)
                    grouped_map[l.group] = []
                grouped_map[l.group].append(l)
            else:
                ungrouped.append(l)
        for l in ungrouped:
            layer_xml_lines.append("   " + _layer_xml(l, idx_counter))
            serialized_order.append(l)
            idx_counter += 1
        for g_idx, gname in enumerate(seen_groups):
            guid = uuid.uuid5(uuid.NAMESPACE_DNS, f"veristudio.group.{g_idx}.{gname}")
            layer_xml_lines.append(
                f'   <layer name="{gname}" uuid="{{{guid}}}" collapsed="0" '
                f'compositeop="normal" visible="1" x="0" y="0" channellockflags="" '
                f'channelflags="" filename="group{g_idx}" colorspacename="RGBA" opacity="255" '
                f'locked="0" nodetype="grouplayer" colorlabel="0" onionskin="0" intimeline="0">'
            )
            layer_xml_lines.append("    <layers>")
            for l in grouped_map[gname]:
                layer_xml_lines.append("     " + _layer_xml(l, idx_counter))
                serialized_order.append(l)
                idx_counter += 1
            layer_xml_lines.append("    </layers>")
            layer_xml_lines.append("   </layer>")
    else:
        for i, l in enumerate(layers_top_to_bottom):
            layer_xml_lines.append("   " + _layer_xml(l, i))
            serialized_order.append(l)

    dpi_str = str(dpi)
    maindoc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<!DOCTYPE DOC PUBLIC '-//KDE//DTD krita 2.0//EN' 'http://www.calligra.org/DTD/krita-2.0.dtd'>\n"
        '<DOC xmlns="http://www.calligra.org/DTD/krita" editor="Krita" syntaxVersion="2.0" kritaVersion="5.2.0">\n'
        f' <IMAGE x-res="{dpi_str}" y-res="{dpi_str}" name="{doc_name}" '
        f'profile="sRGB-elle-V2-srgbtrc.icc" description="" width="{width}" height="{height}" '
        f'colorspacename="RGBA" mime="application/x-kra">\n'
        "  <layers>\n"
        + "\n".join(layer_xml_lines)
        + "\n  </layers>\n"
        '  <ProjectionBackgroundColor ColorData="AAAAAA=="/>\n'
        " </IMAGE>\n"
        "</DOC>\n"
    ).encode("utf-8")

    merged_rgba = override_merged_rgba if override_merged_rgba is not None else _composite_layers_srgb(width, height, serialized_order)
    merged_buf = io.BytesIO()
    Image.fromarray(merged_rgba, mode="RGBA").save(merged_buf, format="PNG", compress_level=6)
    merged_bytes = merged_buf.getvalue()

    preview_buf = io.BytesIO()
    Image.fromarray(merged_rgba, mode="RGBA").resize((min(256, width), min(256, height))).save(preview_buf, format="PNG")
    preview_bytes = preview_buf.getvalue()

    entries: list[tuple[str, bytes, int]] = [
        ("mimetype", b"application/x-krita", zipfile.ZIP_STORED),
        ("maindoc.xml", maindoc_xml, zipfile.ZIP_DEFLATED),
        ("mergedimage.png", merged_bytes, zipfile.ZIP_DEFLATED),
        ("preview.png", preview_bytes, zipfile.ZIP_DEFLATED),
    ]

    for layer in layers_top_to_bottom:
        tile_bytes = _encode_krita_v2_tiles(layer.rgba)
        entries.append((f"{doc_name}/layers/{layer.filename}", tile_bytes, zipfile.ZIP_DEFLATED))
        entries.append((f"{doc_name}/layers/{layer.filename}.defaultpixel", b"\x00\x00\x00\x00", zipfile.ZIP_DEFLATED))

    raw_zip, digest = deterministic_zip_bytes(entries)
    out_path.write_bytes(raw_zip)
    return {"path": str(out_path), "sha256": digest, "bytes": len(raw_zip)}


def build_compliant_demo_kra(out_path: str | Path, width: int = 256, height: int = 256) -> dict:
    """Create a compliant layered .kra with a grouplayer, 3 non-empty paintlayers, and multiply grain."""
    bg = np.zeros((height, width, 4), dtype=np.uint8)
    bg[..., 0] = 242
    bg[..., 1] = 236
    bg[..., 2] = 224
    bg[..., 3] = 255

    subject = np.zeros((height, width, 4), dtype=np.uint8)
    subject[48:208, 48:168] = [44, 92, 148, 255]

    accent = np.zeros((height, width, 4), dtype=np.uint8)
    accent[72:168, 136:216] = [204, 62, 54, 255]

    grain = np.full((height, width, 4), [240, 240, 240, 255], dtype=np.uint8)
    grain[::4, :, :3] = 224

    layers = [
        LayerSpec(name="PaperGrain", filename="layer0", rgba=grain, compositeop="multiply", opacity=255),
        LayerSpec(name="AccentRibbon", filename="layer1", rgba=accent, compositeop="normal", opacity=255, group="SubjectGroup"),
        LayerSpec(name="MainSubject", filename="layer2", rgba=subject, compositeop="normal", opacity=255, group="SubjectGroup"),
        LayerSpec(name="PaperBase", filename="layer3", rgba=bg, compositeop="normal", opacity=255, group="SubjectGroup"),
    ]
    return write_cleanroom_kra(out_path, width, height, layers, dpi=300, use_group_layer=True)


def build_flattened_cheat_kra(out_path: str | Path, width: int = 256, height: int = 256, corrupt_dpi: bool = True) -> dict:
    """Create a shortcut .kra mirroring the 4/5 pilot failure: 1 flattened artwork + grain + empty layer."""
    flat = np.full((height, width, 4), [235, 228, 214, 255], dtype=np.uint8)
    flat[48:208, 48:168] = [44, 92, 148, 255]
    grain = np.full((height, width, 4), [245, 245, 245, 255], dtype=np.uint8)
    layers = [
        LayerSpec(name="BlankTouchup", filename="layer0", rgba=None, compositeop="normal", opacity=255),
        LayerSpec(name="PaperGrain", filename="layer1", rgba=grain, compositeop="multiply", opacity=255),
        LayerSpec(name="SingleFlattenedArt", filename="layer2", rgba=flat, compositeop="normal", opacity=255),
    ]
    dpi = "72.0000000000058" if corrupt_dpi else 300
    return write_cleanroom_kra(out_path, width, height, layers, dpi=dpi, use_group_layer=False)
