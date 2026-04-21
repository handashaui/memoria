from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol


Message = dict[str, str]


class LLMClient(Protocol):
    def complete(self, messages: list[Message]) -> str:
        """Return the assistant message content for the given chat messages."""


@dataclass
class ScriptedLLM:
    responses: list[str]
    calls: list[list[Message]] = field(default_factory=list)

    def complete(self, messages: list[Message]) -> str:
        self.calls.append(messages)
        if not self.responses:
            raise RuntimeError("ScriptedLLM has no responses left")
        return self.responses.pop(0)


@dataclass
class OpenAICompatibleLLM:
    api_key: str
    model: str
    base_url: str = "https://api.openai.com/v1"
    temperature: float = 0.0
    timeout: int = 120

    @classmethod
    def from_env(
        cls,
        *,
        model: str | None = None,
        base_url: str | None = None,
        timeout: int | None = None,
    ) -> "OpenAICompatibleLLM":
        api_key = os.environ.get("MEMORIA_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise RuntimeError("Set MEMORIA_LLM_API_KEY or OPENAI_API_KEY before running the compiler.")
        chosen_model = model or os.environ.get("MEMORIA_LLM_MODEL")
        if not chosen_model:
            raise RuntimeError("Set MEMORIA_LLM_MODEL or pass --model before running the compiler.")
        return cls(
            api_key=api_key,
            model=chosen_model,
            base_url=base_url or os.environ.get("MEMORIA_LLM_BASE_URL", cls.base_url),
            timeout=timeout or int(os.environ.get("MEMORIA_LLM_TIMEOUT", cls.timeout)),
        )

    def complete(self, messages: list[Message]) -> str:
        url = self.base_url.rstrip("/") + "/chat/completions"
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
        }
        request = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"LLM request failed with HTTP {exc.code}: {body}") from exc
        except (TimeoutError, socket.timeout) as exc:
            raise RuntimeError(
                f"LLM request timed out after {self.timeout}s. "
                "Try a faster model, a smaller raw/json sample, lower --source-line-limit, or a larger --timeout."
            ) from exc
        return data["choices"][0]["message"]["content"]
