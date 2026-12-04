from __future__ import annotations

import json
import urllib.request
from typing import Any, Dict


class LocalOllamaAnalyst:
    """
    Offline-first local LLM client for scenario translation and post-simulation impact summary.
    Never mutates simulation state directly; outputs structured JSON or qualitative reports.
    """

    def __init__(self, base_url: str = "http://localhost:11434", model: str = "qwen3:30b-a3b") -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model

    def generate(self, prompt: str, system: str = "", timeout: int = 60) -> str:
        payload: Dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        if system:
            payload["system"] = system
        req = urllib.request.Request(
            f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = json.loads(resp.read().decode("utf-8"))
            return str(body.get("response", ""))
