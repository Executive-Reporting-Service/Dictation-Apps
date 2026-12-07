"""Local writing assistant for the modes (email, prompt builder, story builder...).

Uses Ollama (https://ollama.com) when it is installed: it runs on the CPU and
uses a GPU by itself when there is one, so nothing here depends on hardware.
If Ollama is missing or not running, every mode still works with a rule-based
template so the app never dead-ends.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

OLLAMA_URL = "http://127.0.0.1:11434"


class LocalLLM:
    def __init__(self, model: str | None, url: str = OLLAMA_URL, timeout: float = 180):
        self.model = model
        self.url = url.rstrip("/")
        self.timeout = timeout

    def available(self) -> bool:
        if not self.model:
            return False
        try:
            with urllib.request.urlopen(self.url + "/api/tags", timeout=2) as r:
                tags = json.load(r).get("models", [])
            names = {t.get("name", "") for t in tags}
            return self.model in names or f"{self.model}:latest" in names
        except Exception:
            return False

    def generate(self, system: str, user: str, temperature: float = 0.4) -> str:
        body = json.dumps({
            "model": self.model, "stream": False,
            "options": {"temperature": temperature},
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        }).encode()
        req = urllib.request.Request(self.url + "/api/chat", data=body,
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=self.timeout) as r:
            return json.load(r)["message"]["content"].strip()
