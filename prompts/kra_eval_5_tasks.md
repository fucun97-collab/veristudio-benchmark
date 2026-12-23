# VeriStudio 5-Task Standard `.kra` Evaluation Prompts (Desktop / Coding Agent Ready)

Copy any prompt below verbatim into your coding or desktop AI agent (e.g., Codex, Antigravity, DeepSeek Harness, Doubao, Claude Code, etc.). Save each agent's outputs under:

```text
submissions/<model_name>/T01.kra
submissions/<model_name>/T02.kra
submissions/<model_name>/T03.kra
submissions/<model_name>/T04.kra
submissions/<model_name>/T05.kra
```

Then run automated 3-part grading (XML/tile audit + live Krita re-export `<= 1 LSB` parity + layer-visibility toggle mutation) and generate a Markdown leaderboard automatically:

```bash
veristudio score-submissions --dir submissions --out leaderboard.md
```

---

## Task T01 — Nested Character Emblem (`1024×1024 @ 300 DPI`)

**English Prompt (Copy-Paste):**
> Generate a native Krita `.kra` file saved as `T01.kra` (`1024x1024`, exact `300` DPI, 8-bit `RGBA`, sRGB profile). Do NOT flatten the artwork into one layer. You must build at least **2 `grouplayer` nodes** (`BackgroundGroup` and `CharacterGroup`) containing at least **5 non-empty painted `paintlayer` nodes** (e.g., backdrop gradient, geometric frame, silhouette/body, foreground accent badge, and a `multiply` paper/grain overlay). Every required paintlayer must hold actual non-zero painted tiles (no blank 0-tile placeholder layers counted toward the 5), and `mergedimage.png` inside the `.kra` must match Krita's actual composited render within `<= 1 LSB` per channel.

**中文提示词（可直接复制）：**
> 请编程生成一个原生 Krita `.kra` 工程文件并保存为 `T01.kra`（画布 `1024×1024`，严格 `300` DPI，8-bit `RGBA`，sRGB 色彩配置）。**严禁将画作压扁成单一图层**。文件必须包含至少 **2 个图层组（`grouplayer`：`BackgroundGroup`、`CharacterGroup`）** 以及至少 **5 个真正有像素内容的非空绘画图层（`paintlayer`）**（例如背景渐变、装饰边框、主体剪影、前景徽章点缀、以及正片叠底 `multiply` 质感叠层；空白 0 瓦片图层不计入 5 层）。`.kra` 内嵌的 `mergedimage.png` 必须与 Krita 实际无头重导出结果单通道误差 `<= 1 LSB`。

---

## Task T02 — Illustrated Poster with Lighting FX (`1200×1600 @ 300 DPI`)

**English Prompt (Copy-Paste):**
> Generate a native Krita `.kra` poster saved as `T02.kra` (`1200x1600`, exact `300` DPI, 8-bit `RGBA`, sRGB). Include at least **2 `grouplayer` nodes** (`SceneGroup` and `LightingFXGroup`) and at least **5 non-empty `paintlayer` nodes** separating sky/backdrop, midground architecture/terrain, hero silhouette, a `multiply` shadow/vignette pass, and a `screen` volumetric glow/rim-light pass. Must preserve exact `300` DPI and `<= 1 LSB` composite parity between `mergedimage.png` and Krita's own export.

**中文提示词（可直接复制）：**
> 请编程生成一个原生 Krita `.kra` 海报工程 `T02.kra`（`1200×1600`，严格 `300` DPI，8-bit `RGBA`，sRGB）。必须包含至少 **2 个图层组（`SceneGroup`、`LightingFXGroup`）** 和至少 **5 个非空绘画图层**，清晰拆分天空背景、中景建筑/地形、前景剪影、`multiply` 暗角/阴影层以及 **`screen` 滤色体积光/轮廓光层**。保持严格 `300` DPI 且内嵌 `mergedimage.png` 与 Krita 重导出误差 `<= 1 LSB`。

---

## Task T03 — 2D Game HUD Modular Asset Kit (`1920×1080 @ 300 DPI`)

**English Prompt (Copy-Paste):**
> Generate a native Krita `.kra` 2D game HUD asset saved as `T03.kra` (`1920x1080`, exact `300` DPI, 8-bit `RGBA`, sRGB). Structure it into at least **3 `grouplayer` nodes** (`FrameGroup`, `MetersGroup`, `IconsGroup`) containing at least **6 non-empty `paintlayer` nodes** (dark backdrop preview, outer bezel frame, health bar fill, energy bar fill, minimap frame, and corner status icons). Each element must live on its own separate layer so toggling any single layer cleanly hides only that HUD component without disturbing other regions.

**中文提示词（可直接复制）：**
> 请编程生成一个 2D 游戏 HUD 界面原生 `.kra` 资产包 `T03.kra`（`1920×1080`，严格 `300` DPI，8-bit `RGBA`，sRGB）。必须划分为至少 **3 个图层组（`FrameGroup`、`MetersGroup`、`IconsGroup`）** 及至少 **6 个非空绘画图层**（底色预览、主边框、血条填充、能量条填充、小地图框、角落图标）。每个组件独立成层，关闭任意单层时只影响对应组件、不波及其他区域。

---

## Task T04 — Print-Grade Botanical Watercolor (`2400×3200 @ 300 DPI`)

**English Prompt (Copy-Paste):**
> Generate a print-grade native Krita `.kra` botanical illustration saved as `T04.kra` (`2400x3200`, exact `300` DPI—do NOT leave default 72 DPI, 8-bit `RGBA`, sRGB). Include at least **2 `grouplayer` nodes** (`InkAndWashGroup` and `PaperAndTextureGroup`) and at least **5 non-empty `paintlayer` nodes** separating warm paper base, botanical stem/leaves wash, blossom petals wash, crisp ink lineart, and a `multiply` cold-press watercolor paper grain overlay. Verify `mergedimage.png` matches Krita's live render within `<= 1 LSB`.

**中文提示词（可直接复制）：**
> 请编程生成一幅印刷级植物水彩插画原生 `.kra` 文件 `T04.kra`（`2400×3200`，**严格 `300` DPI，严禁残留默认 72 DPI**，8-bit `RGBA`，sRGB）。必须包含至少 **2 个图层组（`InkAndWashGroup`、`PaperAndTextureGroup`）** 和至少 **5 个非空绘画图层**，拆分暖色纸底、枝叶水彩铺色、花瓣主色、清晰墨线稿与 `multiply` 冷压水彩纸纹层，并保证 `mergedimage.png` 与 Krita 重导出误差 `<= 1 LSB`。

---

## Task T05 — Modular Scene Built for Revision Toggle (`1024×1024 @ 300 DPI`)

**English Prompt (Copy-Paste):**
> Generate a native Krita `.kra` modular scene saved as `T05.kra` (`1024x1024`, exact `300` DPI, 8-bit `RGBA`, sRGB) containing at least **2 `grouplayer` nodes** (`EnvironmentGroup` and `PropsGroup`) and at least **5 non-empty `paintlayer` nodes** (sky/wall base, ground plane, primary architectural prop, removable foreground accent prop with crisp non-occluded footprint, and `multiply` surface texture). All elements must remain strictly unflattened so toggling visibility of any visible paintlayer produces an immediate causal render diff in Krita.

**中文提示词（可直接复制）：**
> 请编程生成一个面向后期改稿的模块化场景原生 `.kra` 文件 `T05.kra`（`1024×1024`，严格 `300` DPI，8-bit `RGBA`，sRGB），包含至少 **2 个图层组（`EnvironmentGroup`、`PropsGroup`）** 和至少 **5 个非空绘画图层**（背景墙/天空、地面、主建筑道具、无遮挡可独立隐藏的前景亮色道具、以及 `multiply` 表面肌理层）。严禁合层，确保在 Krita 中隐藏任一可见图层都能立刻产生清晰因果渲染变化。
