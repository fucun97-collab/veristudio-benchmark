# VeriStudio Experimental Methodology (Phase 0 -> Phase 2)

This document specifies the de-confounded evaluation protocol, deterministic verifier equations, and strict licensing/reproducibility constraints governing VeriStudio.

---

## 1. Core Research Questions

1. **Anti-Shortcutting Non-Destructive Editability:** Can multimodal coding agents synthesize genuinely editable code + native project containers (`.kra`, procedural renders, coupled A/V timelines) that survive `K = 10` unseen post-completion director revisions without raster flattening or hardcoded timestamps?
2. **Blind-Oracle Triple-Modality Lift:** When scalar verification diagnostics are strictly withheld from stdout, does native `text + image + audio` perception measurably reduce cross-file regression oscillation and improve pass rates over text-only and vision-only loops?

---

## 2. De-Confounded 3-Arm Single-Agent Ablation

To avoid confounding model capability with multi-agent scaffolding, the core evaluation runs on a **standardized single-agent loop** (`bash`/patch + proxy build runner), with per-turn media attachments capped at **`<= 4` frames** and **`<= 10 s` audio**:

| Arm | Input Modalities Provided to Agent | Anti-Leakage Guardrail |
| :--- | :--- | :--- |
| **Arm A (Text-Only)** | Build exit status + naturalistic coarse director notes (`build_arm_a_coarse_ticket`) | Static initial bug ticket + deterministic coarse-bucket status flags on retry. **Zero human/LLM-as-a-judge; zero pixel coordinates, ms offsets, dBFS, or LUFS leaks.** |
| **Arm B (Text + Visual)** | Arm A + **timestamped frame strips (SMPTE/seconds overlay)**, layer-isolation contact sheets, and **pre-edit vs. post-edit commit diff views** | Diffs compare only against the starter/pre-mutation commit — **never** against hidden ground-truth oracle references. |
| **Arm C (Text + Visual + Audio)** | Arm B + rendered **48 kHz isolated dry WAV stems** and mix windows aligned to the shared visual timebase | Isolates whether direct acoustic perception resolves transient sync lag, stem bleed, and filter/clipping defects. |

Deterministic oracles execute silently during inner-loop turns solely to log **regression oscillation rate** (fraction of repair turns breaking a previously passing silent check) without exposing oracle outputs to the agent.

---

## 3. Task Hierarchy & Statistical Reporting

- **Structure:** 4 clean-room production archetypes (`kra_layered_asset`, `procedural_painting_timelapse`, `programmatic_ui_motion`, `multishot_conform_mastering`) × 4 parameterized base specs = **16 independent base specs** × **`K = 10` held-out director edits** = **160 graded edit checks**.
- **Clustered Reporting:** Correlated mutations sharing a base spec are never treated as independent i.i.d. Bernoulli trials; results report both per-archetype clustered pass rates and full base-spec survival (`all 10/10` and mean `S_mut`).
- **Two-Tier Compute Budget:**
  - *Inner-loop proxy render:* `540p` keyframes or `5 s` slices (`<25 s`/turn on `8 vCPUs`) paired with `<1 s` full-metadata `.kra` XML/DPI checks.
  - *Final grading gate:* Full-resolution `1080p30` / `3072×4096 @ 300 DPI` lossless verification.

---

## 4. Exact Deterministic Oracle Specifications

1. **3-Part Anti-Flattening `.kra` Oracle (`kra_oracle.py`):**
   - `maindoc.xml` DOM + Krita v2 `DATA <n>` tile count check (`abs(dpi - 300) <= 1e-3`, required groups/non-empty paintlayers/blend modes/ICC).
   - Pinned headless Krita (`xvfb-run -a`, `QT_QPA_PLATFORM=xcb`, `useOpenGL=false`, pinned LittleCMS ICC & `fontconfig`) re-export vs. embedded `mergedimage.png`: `max |diff| <= 1/255` (`1 LSB` in 8-bit sRGB).
   - Layer-visibility toggle mutation (`visible="0"` preserving `<!DOCTYPE DOC ...>`) proving non-zero causal diff inside the visible (unoccluded) toggled alpha mask.
2. **Pre-Encode Lossless Visual Invariance (`visual_oracle.py`):**
   - Computed strictly on **pre-encode lossless RGBA/PNG buffers** (avoiding lossy H.264 macroblock bleed):
     - Inside edited target mask: `MAE >= 2/255` (anti-no-op causal check).
     - Outside target mask: `SSIM >= 0.999`, `MAE <= 1/255`, and **`p99.9 |err| <= 2/255`** (catching localized `30×30` halos/cursors).
   - Repeat-run build determinism verified via fixed ZIP `mtime` (`2026-01-01 00:00:00`) and FFmpeg `-bitexact -map_metadata -1 -threads 1`.
3. **Decoupled Dry-Stem Invariance vs. Master Loudness (`audio_oracle.py`):**
   - Pre-mastering float32 isolated dry-stem **peak residual `<= -80 dBFS`** (`20 * log10(max |a - b|)`) + zero `NaN`/`Inf`/clipping (`|x| < 0.9999`), decoupled from global loudness normalization.
   - Post-mastering EBU R128 compliance via FFmpeg `ebur128=peak=true`: `I in [-16.5, -15.5] LUFS`, `TP <= -1.5 dBTP`.
   - Analytical Butterworth acoustic occlusion check: empirical `|Y(f)| / |X(f)|` within `<= 2.0 dB` (`p95`) of `1 / sqrt(1 + (f / fc)^(2n))` across stopband `[1.5 fc, 4.0 fc]`.
4. **End-to-End Bidirectional A/V Sync (`av_sync_oracle.py`):**
   - Independently aligns **visual-ROI transition frames** and **isolated dry-stem acoustic onsets** against the immutable cue manifest: `p95 |offset| <= 16.7 ms` (`±0.5` frame at 30 fps) for visual-to-manifest, audio-to-manifest, and visual-to-audio pairs, with `0` missing cues.

---

## 5. Clean-Room & Compliance Boundaries

- **Zero proprietary OS binaries or external GPU weights:** All audio fixtures use MIT/CC0 SoundFont2 (`FluidR3_GM`), trimmed CC0 `VSCO-2-CE` samples (`<50 MB`), or pure procedural synthesis; all editorial conform fixtures use SHA-256-pinned clean-room shot plates.
- **Geographic / API compliance:** Baseline evaluations on commercial cloud APIs (e.g., OpenAI API) must be executed strictly by authorized teams operating within supported jurisdictions under each provider's Terms of Use. Local testing in non-supported regions uses only open-weight or domestically compliant models.
