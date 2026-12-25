"""Model providers behind one small interface (D-10).

* ``FakeProvider``: built in, no network, no cost. Its answers are scripted and always labelled
  simulated. Used by automated tests and CI, and on a laptop with no AI key.
* ``OpenAICompatibleProvider``: any service with an OpenAI-style ``/chat/completions`` endpoint.
  Cloudflare Workers AI is the one in use (D-09); NVIDIA, Groq or Ollama would be the same class
  with another address and key.

Providers never log or store prompt text; the gateway records only model, tokens and timing.
"""

from __future__ import annotations

import json
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import httpx

Role = Literal["system", "user", "assistant"]

SIMULATED_LABEL = "[Simulated answer: no AI model was called]"


@dataclass(frozen=True, slots=True)
class Message:
    role: Role
    content: str


@dataclass(frozen=True, slots=True)
class Completion:
    text: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    # Provider-specific usage units (Cloudflare "neurons"); 0 when the provider has none.
    units: float
    latency_ms: int
    finish_reason: str | None = None
    simulated: bool = False

    def json(self) -> Any:
        """The answer parsed as JSON (for calls made with a JSON schema)."""
        return json.loads(self.text)


class ProviderError(Exception):
    """A call that failed. ``retryable`` says whether trying again later can help."""

    retryable = False

    def __init__(self, message: str, *, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status
        # Who was asked, filled in by the gateway for the usage record.
        self.provider: str | None = None
        self.model: str | None = None


class ProviderUnavailable(ProviderError):
    """Timeout, network error or a 5xx answer: worth retrying with a pause."""

    retryable = True


class ProviderLimitReached(ProviderError):
    """The provider's rate or daily allowance is used up (HTTP 429). Retry later, not at once."""

    retryable = True


class LLMProvider(Protocol):
    name: str
    # May this provider receive real client organisations' data? (D-09: never a free trial
    # that trains on prompts.) The gateway refuses client data for providers where this is False.
    allowed_for_client_data: bool

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        max_tokens: int,
        temperature: float = 0.2,
        json_schema: dict[str, Any] | None = None,
    ) -> Completion: ...


def placeholder(schema: dict[str, Any]) -> Any:
    """The simplest answer that fits a JSON schema: first enum value, the simulated label for text,
    false, 0, one item for a list of objects (such as the plan's one assignment), otherwise an empty
    list. Lets the whole flow run without a key while staying clearly labelled."""
    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type")
    if kind == "object":
        return {k: placeholder(v) for k, v in schema.get("properties", {}).items()}
    if kind == "array":
        items = schema.get("items", {})
        return [placeholder(items)] if items.get("type") == "object" else []
    if kind == "boolean":
        return False
    if kind in ("integer", "number"):
        return 0
    return SIMULATED_LABEL


@dataclass
class FakeProvider:
    """Scripted answers for tests. ``responder`` gets the messages and returns the answer text;
    without one, every answer is the simulated label (or ``{}`` when a JSON schema is asked)."""

    responder: Callable[[Sequence[Message], dict[str, Any] | None], str] | None = None
    name: str = "fake"
    allowed_for_client_data: bool = True
    calls: list[dict[str, Any]] = field(default_factory=list)
    # Usage units reported per answer (tests of credit charging); 0 = costs nothing.
    units_per_call: float = 0.0

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        max_tokens: int,
        temperature: float = 0.2,
        json_schema: dict[str, Any] | None = None,
    ) -> Completion:
        self.calls.append({"model": model, "messages": list(messages), "json_schema": json_schema})
        if self.responder is not None:
            text = self.responder(messages, json_schema)
        elif json_schema is not None:
            text = json.dumps(placeholder(json_schema))
        else:
            text = SIMULATED_LABEL
        words = sum(len(m.content.split()) for m in messages)
        return Completion(
            text=text,
            provider=self.name,
            model=model,
            input_tokens=words,
            output_tokens=len(text.split()),
            units=self.units_per_call,
            latency_ms=0,
            finish_reason="stop",
            simulated=True,
        )


class OpenAICompatibleProvider:
    """``POST {base_url}/chat/completions`` with a bearer key."""

    def __init__(
        self,
        *,
        name: str,
        base_url: str,
        api_key: str,
        allowed_for_client_data: bool,
        timeout_seconds: float = 60.0,
        transport: httpx.AsyncBaseTransport | None = None,
        extra_body: dict[str, Any] | None = None,
    ) -> None:
        self.name = name
        self.allowed_for_client_data = allowed_for_client_data
        # Provider-specific request fields, sent with every call (e.g. switching a model's thinking off).
        self._extra_body = dict(extra_body or {})
        self._client = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout_seconds,
            transport=transport,
        )

    async def aclose(self) -> None:
        await self._client.aclose()

    async def complete(
        self,
        messages: Sequence[Message],
        *,
        model: str,
        max_tokens: int,
        temperature: float = 0.2,
        json_schema: dict[str, Any] | None = None,
    ) -> Completion:
        body: dict[str, Any] = {
            "model": model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "max_tokens": max_tokens,
            "temperature": temperature,
            **self._extra_body,
        }
        if json_schema is not None:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "answer", "schema": json_schema, "strict": True},
            }
        started = time.monotonic()
        try:
            response = await self._client.post("/chat/completions", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderUnavailable(f"{self.name}: timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable(f"{self.name}: network error ({type(exc).__name__})") from exc
        latency_ms = int((time.monotonic() - started) * 1000)

        status = response.status_code
        if status == 429:
            raise ProviderLimitReached(f"{self.name}: usage limit reached", status=status)
        if status >= 500:
            raise ProviderUnavailable(f"{self.name}: server error {status}", status=status)
        if status >= 400:
            # Never echo the provider's body: it can contain parts of the prompt.
            raise ProviderError(f"{self.name}: request refused ({status})", status=status)

        try:
            data = response.json()
            choice = data["choices"][0]
            text = choice["message"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ProviderUnavailable(f"{self.name}: unreadable answer") from exc
        usage = data.get("usage") or {}
        return Completion(
            text=text,
            provider=self.name,
            model=str(data.get("model") or model),
            input_tokens=int(usage.get("prompt_tokens") or 0),
            output_tokens=int(usage.get("completion_tokens") or 0),
            units=float(usage.get("neurons") or 0.0),
            latency_ms=latency_ms,
            finish_reason=choice.get("finish_reason"),
        )
