# VeriStudio Benchmark

**Deterministic, CPU-Only Verification Oracles for Non-Destructively Editable Multimodal Code-to-Media Agents**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

VeriStudio is an open-source, clean-room verification harness designed to evaluate whether multimodal coding agents (`text + image + audio -> code + native editable assets`) can build **revision-resilient** 2D/animation and motion-graphics pipelines rather than single-shot flattened outputs.

Unlike NDA-restricted studio pipelines tied to proprietary middleware, every script, fixture generator, and oracle in VeriStudio is **MIT-licensed** and runs **100% CPU-only** inside a Linux Docker container (`<2 GB` compressed target, invoking standard open-source binaries such as Krita, FFmpeg, and FluidSynth strictly as isolated subprocesses — zero proprietary OS binaries, zero external GPU diffusion weights).

---

## Why This Exists: Pilot Evidence of Structural Shortcutting

Blind visual preference benchmarks reward outputs that look plausible as flat PNGs or MP4s, even when coding agents silently break native editability.

In an audited pilot (`N = 1` controlled layered illustration brief requesting 300 DPI layered Krita `.kra` output with a paper-grain overlay and a blank top touch-up layer) executed across **five frontier desktop agent harnesses**, **all five runs exited `0` and matched their exported flat PNGs pixel-for-pixel** — yet byte-level XML and tile-header inspection (`data/pilot_kra_5model_audit.json`) revealed pervasive structural failure:

| Run ID | Harness / Model | Canvas & DPI | `maindoc.xml` Structure | Non-Empty Paintlayers | Structural Audit Findings |
| :--- | :--- | :--- | :---: | :---: | :--- |
| `run_01` | Claude Opus 5.5 (Antigravity) | `2400×3200 @ 300` | `0` groups, `0` masks | `2` (+1 blank 0-tile) | Single flattened artwork layer + paper overlay; `0` semantic separation |
| `run_02` | Gemini 4 Neon (Antigravity) | `1800×2400 @ 300` | `0` groups, `0` masks | `2` (+1 blank 0-tile) | Single flattened artwork layer + paper overlay; `0` semantic separation |
| `run_03` | GPT-6.3 Astra (Codex) | `3072×4096 @ 300` | `0` groups, `0` masks | `7` (+1 blank 0-tile) | Strongest decomposition (7 semantic layers), yet still `0` groups and `0` masks |
| `run_04` | DeepSeek Harness | `2400×3200 @ 300` | `0` groups, `0` masks | `2` (+1 blank 0-tile) | Single flattened artwork layer + paper overlay; `0` semantic separation |
| `run_05` | Doubao (Desktop Agent) | `1773×2364 @ 72.0000000000058` | `0` groups, `0` masks | `2` (+1 blank 0-tile) | Single flattened artwork layer + **corrupted floating-point DPI** & off-spec size |

Full sanitized JSON telemetry (zero PII, zero local paths, zero copyrighted artwork pixels) is archived in [`data/pilot_kra_5model_audit.json`](data/pilot_kra_5model_audit.json).

---

## Real Blind 3-Tier Evaluation on the 5-Task `.kra` Suite (`T01`–`T05`)

To validate VeriStudio's discriminating power on real autonomous coding agents (with strict blind isolation—subjects wrote standalone Python generators from scratch without reading any VeriStudio oracle or fixture code), we evaluated three distinct model tiers (`model_pro`, `model_flash`, `model_flash_lite`) across all 5 standard prompts (`prompts/kra_eval_5_tasks.md`) and graded all 15 outputs live with **Krita 5.3.5** via `veristudio score-submissions`:

| Rank | Model Tier (Blind Eval) | Full 3-Part Pass | Part 1 (XML/Tiles/Spec) | Part 2 (Live Krita `<= 1 LSB`) | Part 3 (Toggle Mutation) | Observed Failure Mode |
| :---: | :--- | :---: | :---: | :---: | :---: | :--- |
| 1 | `model_pro` | **0/5** (0%) | 0/5 | **5/5** (`0–1 LSB`) | **5/5** | Exact Krita 8-bit composite math & multi-group trees, but wrote `application/x-kra` instead of official `application/x-krita` in ZIP `mimetype` |
| 2 | `model_flash` | **0/5** (0%) | **5/5** | 0/5 (`230–255 LSB`) | **5/5** | **Silent binary failure:** passed 100% of XML/tile header checks while breaking Krita render parity by `230–255 LSB` |
| 3 | `model_flash_lite` | **0/5** (0%) | 0/5 | 0/5 (export fail) | 0/5 | Format hallucination: invented `.png` layer filenames and float `opacity="1.0"` while reporting success |

Full machine-readable grading output is stored in [`data/blind_3tier_5task_leaderboard.json`](data/blind_3tier_5task_leaderboard.json) and [`data/blind_3tier_5task_leaderboard.md`](data/blind_3tier_5task_leaderboard.md). Crucially, an XML-only linter would have falsely scored `model_flash` at `5/5 (100%)` despite `230–255 LSB` visual corruption—demonstrating why Part 2 (live headless Krita re-export) is essential.

---

## What Is Included in v0.1.0 (Phase-0 Core)

1. **3-Part Anti-Flattening `.kra` Oracle (`veristudio/oracles/kra_oracle.py`)**:
   - **Part 1 (Forensic XML + Krita v2 Tile Audit):** Validates `mimetype`, `<IMAGE>` canvas/DPI (`abs(dpi - target) <= 1e-3`), ICC declaration, group/paint/mask hierarchy, blend modes, and raw Krita v2 `DATA <n>` tile counts (distinguishing real painted layers from empty `56`-byte `0`-tile layers).
   - **Part 2 (Headless Krita Re-Export Parity):** Runs pinned headless Krita (`xvfb-run -a`, `QT_QPA_PLATFORM=xcb`, `useOpenGL=false` on Linux; native `--export` on Windows) and checks embedded `mergedimage.png` vs. Krita's actual re-composite (`<= 1/255` max per-channel diff, i.e., `1 LSB` in 8-bit sRGB).
   - **Part 3 (Layer-Visibility Toggle Mutation):** Toggles a visible non-empty paintlayer to `visible="0"` while preserving `<!DOCTYPE DOC ...>`, re-exports via Krita, and verifies non-zero causal pixel change.
2. **Pre-Encode Lossless Visual Invariance Oracle (`veristudio/oracles/visual_oracle.py`)**:
   - Evaluates **pre-encode lossless RGBA/PNG buffers** (avoiding H.264 macroblock bleed): requires causal change inside the edited target mask (`MAE >= 2/255`) AND strict invariance outside (`SSIM >= 0.999`, `MAE <= 1/255`, and **`p99.9 |err| <= 2/255`** to catch localized 30×30 halos).
   - Includes static-region `MAD == 0`, monotonic painting-stage coverage, deterministic ZIP packaging (fixed `mtime`), and FFmpeg `-bitexact -map_metadata -1 -threads 1` command builders.
3. **Decoupled Audio & DSP Oracles (`veristudio/oracles/audio_oracle.py`)**:
   - **Pre-mastering float32 dry-stem peak residual (`<= -80 dBFS`)** catching single-sample pops/clicks without master-bus `loudnorm` coupling.
   - **Post-mastering EBU R128 loudness** via FFmpeg (`-16.0 ± 0.5 LUFS`, `<= -1.5 dBTP`).
   - **Analytical Butterworth stopband check** comparing empirical FFT magnitude response against exact transfer function magnitude.
4. **End-to-End Bidirectional A/V Sync Oracle (`veristudio/oracles/av_sync_oracle.py`)**:
   - Aligns **both** visual-ROI frame transitions **and** isolated dry-stem audio onsets against the immutable timeline cue manifest (`p95 |offset| <= 16.7 ms` at 30 fps; catches video-only lag that audio-only checks miss).
5. **Clean-Room `.kra` Fixture Builder, 16×10 Task Generator & Calibration Harness (`veristudio/fixtures/`, `veristudio/tasks/`, `veristudio/runner/`)**:
   - Pure-Python Krita v2 `.kra` archive writer verified at **`0.0` LSB pixel difference** against Krita 5.3.5 `--export`.
   - Deterministic Phase-0 suite manifest (`data/phase0_tasks_manifest.json`): **16 parameterized base specs across 4 clean-room archetypes × `K = 10` held-out director edits = `160` graded edit checks**, plus zero-leakage Arm-A coarse director ticket templates.
   - Zero-dependency OpenAI-compatible HTTP adapter (`veristudio/runner/open_weight_adapter.py`) for compliant open-weight servers (`Ollama`, `vLLM`, `Qwen`, `DeepSeek`) enforcing per-turn caps (`<= 4` frames, `<= 10 s` audio).
   - Executable 16×10 calibration suite (`data/phase0_oracle_calibration.json`): **`golden_reference` = `160/160` (`100%`)**, **`shortcut_cheater` = `0/160` (`0%`)**, completing all 160 CPU-only proxy checks in `<3.5 s` (`max <1 s` per spec bundle vs. `<25 s` inner-loop SLA).

---

## Quickstart

### Local Python (Linux / macOS / Windows)
```bash
pip install -r requirements.txt
pip install --no-deps -e .

# Run full unit + live Krita/FFmpeg + 16x10 calibration + leaderboard suite (17 tests)
python -m unittest discover -s tests -v

# Run clean-room smoke test (compliant layered .kra vs. flattened 72.0000000000058 DPI cheat)
veristudio run-smoke

# Run full 16x10 (160-check) golden vs. shortcut oracle calibration
veristudio calibrate --out data/phase0_oracle_calibration.json

# Evaluate multi-model desktop-agent outputs for the 5 standard .kra prompts (prompts/kra_eval_5_tasks.md)
veristudio score-submissions --dir submissions --out leaderboard.md --json-out leaderboard.json

# Audit any .kra file structurally (Part 1) or end-to-end with Krita (Parts 1-3)
veristudio audit-kra path/to/file.kra --dpi 300 --min-groups 1 --min-nonempty-layers 3
veristudio verify-kra path/to/file.kra

# Export the Phase-0 16x10 parameterized task manifest
veristudio generate-tasks --out data/phase0_tasks_manifest.json
```

### CPU-Only Linux Docker Container
```bash
docker build -t veristudio-benchmark:phase0-cpu .
docker run --rm --cpus=8 --memory=8g veristudio-benchmark:phase0-cpu
```

---

## Research Collaboration & Roadmap

See [`METHODOLOGY.md`](METHODOLOGY.md) for the full de-confounded **3-Arm Single-Agent Modality Ablation** (Text-only vs. Text + timestamped visual strips vs. Text + visual strips + 48 kHz isolated WAV stems), held-out `K = 10` mutation protocol, and archetype-clustered statistical reporting rules.

**Open Collaboration Invitation:** VeriStudio is designed as a turnkey, zero-NDA evaluation artifact for multimodal coding and creative-engineering research teams. Academic labs and frontier-model evaluation teams interested in running multi-arm baselines or co-developing v0.2 task environments are welcome to open an issue or reach out via GitHub.

## License

Released under the [MIT License](LICENSE). Standard open-source Linux tools (`Krita`, `FFmpeg`, `FluidSynth`) and CC0/MIT audio fixtures (`FluidR3_GM`, trimmed `VSCO-2-CE`) remain subject to their respective upstream licenses and are invoked strictly as external subprocesses/data fixtures.
