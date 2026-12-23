"""Zero-dependency OpenAI-compatible HTTP adapter for compliant open-weight model servers.

Works with Ollama, vLLM, LM Studio, or domestically compliant open-weight APIs (e.g., Qwen,
DeepSeek) via standard environment variables without bundling proprietary SDKs.
Enforces VeriStudio's per-turn attachment caps (<= 4 frames, <= 10 s audio).
"""
from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Any, Sequence
import urllib.request
import wave


MAX_FRAMES_PER_TURN = 4
MAX_AUDIO_SECONDS_PER_TURN = 10.0


@dataclass
class OpenWeightClientConfig:
    base_url: str
    model: str
    api_key: str = ""
    timeout_s: int = 120
    temperature: float = 0.0
    max_tokens: int = 2048

    @classmethod
    def from_env(cls) -> "OpenWeightClientConfig":
        base_url = os.environ.get("VERISTUDIO_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")
        model = os.environ.get("VERISTUDIO_MODEL", "qwen2.5-coder:14b")
        api_key = os.environ.get("VERISTUDIO_API_KEY", "")
        return cls(base_url=base_url, model=model, api_key=api_key)


def _wav_duration_seconds(wav_path: Path) -> float:
    with wave.open(str(wav_path), "rb") as wf:
        return wf.getnframes() / max(1, wf.getframerate())


class OpenWeightAdapter:
    """Standardized single-agent multimodal request builder for Arms A, B, and C."""

    def __init__(self, config: OpenWeightClientConfig) -> None:
        self.config = config

    def build_messages(
        self,
        system_prompt: str,
        user_text: str,
        arm: str = "A",
        frame_paths: Sequence[Path] = (),
        audio_paths: Sequence[Path] = (),
    ) -> list[dict[str, Any]]:
        arm_u = arm.upper()
        if arm_u not in ("A", "B", "C"):
            raise ValueError(f"Unsupported arm: {arm!r} (expected A, B, or C)")

        content: list[dict[str, Any]] = [{"type": "text", "text": user_text}]

        if arm_u in ("B", "C") and frame_paths:
            if len(frame_paths) > MAX_FRAMES_PER_TURN:
                raise ValueError(f"Arm {arm_u} exceeded cap: {len(frame_paths)} > {MAX_FRAMES_PER_TURN} frames/turn")
            for fp in frame_paths:
                b64 = base64.b64encode(Path(fp).read_bytes()).decode("ascii")
                content.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/png;base64,{b64}"},
                })

        if arm_u == "C" and audio_paths:
            total_s = sum(_wav_duration_seconds(Path(ap)) for ap in audio_paths)
            if total_s > MAX_AUDIO_SECONDS_PER_TURN + 1e-3:
                raise ValueError(
                    f"Arm C exceeded audio cap: {total_s:.2f}s > {MAX_AUDIO_SECONDS_PER_TURN:.1f}s/turn"
                )
            for ap in audio_paths:
                b64 = base64.b64encode(Path(ap).read_bytes()).decode("ascii")
                content.append({
                    "type": "input_audio",
                    "input_audio": {"data": b64, "format": "wav"},
                })

        return [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": content if len(content) > 1 else user_text},
        ]

    def complete(
        self,
        system_prompt: str,
        user_text: str,
        arm: str = "A",
        frame_paths: Sequence[Path] = (),
        audio_paths: Sequence[Path] = (),
    ) -> dict[str, Any]:
        messages = self.build_messages(system_prompt, user_text, arm=arm, frame_paths=frame_paths, audio_paths=audio_paths)
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        headers = {"Content-Type": "application/json"}
        if self.config.api_key:
            headers["Authorization"] = f"Bearer {self.config.api_key}"

        req = urllib.request.Request(
            f"{self.config.base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.config.timeout_s) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        text = body["choices"][0]["message"]["content"]
        return {"text": text, "usage": body.get("usage", {}), "model": body.get("model", self.config.model)}
